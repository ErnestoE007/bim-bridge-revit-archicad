"""Fase 3 · atributos: plan sin duplicados y aplicación contra un Archicad simulado."""
import math
import uuid
from pathlib import Path

import pytest

import importar_atributos
from bimbridge_ac import atributos
from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.validacion_tapir import ValidadorTapir


class ArchicadFalso:
    """Atributos como en una plantilla de Archicad: guarda lo que se crea y lo devuelve al leer."""

    def __init__(self, *args, **kwargs):
        self.validador = ValidadorTapir()
        self.enviados = []
        self.attrs = {t: [] for t in atributos.TIPOS_ATRIBUTO}
        self.compuestos = {}  # guid → skins
        self.superficies = {}  # guid → datos de CreateSurfaces
        self.rellenos = {}     # guid → datos de CreateFills
        self.materiales = {}   # guid → datos de CreateBuildingMaterials
        self.biblioteca = {}   # outputPath → inputPath
        for tipo, nombres in {"Layer": ["Capa de Arquitectura"], "Line": ["Línea continua", "Discontinua"],
                              "Fill": ["Vacío", "Ladrillo", "Hormigón"], "Surface": ["Pintura - Blanca"],
                              "BuildingMaterial": ["Hormigón - Estructural", "Ladrillo"],
                              "Composite": [], "ZoneCategory": ["Zonas generales"]}.items():
            for n in nombres:
                self._nuevo(tipo, n)
        solida = self._nuevo("Fill", "Relleno Sólido")
        self.rellenos[solida["attributeId"]["guid"]] = {"subType": "Solid"}

    def _nuevo(self, tipo, nombre):
        h = {"attributeId": {"guid": str(uuid.uuid4()).upper()}, "index": len(self.attrs[tipo]) + 1,
             "name": nombre, "modificationTime": 0}
        self.attrs[tipo].append(h)
        return h

    def comprobar_requisitos(self):
        return {"archicad": {"version": 29}, "tapir": "1.7.1"}

    def tapir(self, comando, parametros=None):
        self.validador.validar_entrada(comando, parametros)
        self.enviados.append(comando)
        crear = {"CreateLayers": ("Layer", "layerDataArray"), "CreateSurfaces": ("Surface", "surfaceDataArray"),
                 "CreateBuildingMaterials": ("BuildingMaterial", "buildingMaterialDataArray"),
                 "CreateComposites": ("Composite", "compositeDataArray"), "CreateFills": ("Fill", "fillDataArray"),
                 "CreateZoneCategories": ("ZoneCategory", "zoneCategoryDataArray")}
        if comando == "GetAttributesByType":
            return {"attributes": [dict(h) for h in self.attrs[parametros["attributeType"]]]}
        if comando == "GetLayers":
            salida = []
            for item in parametros["attributeIds"]:
                h = next(h for h in self.attrs["Layer"] if h["attributeId"]["guid"] == item["attributeId"]["guid"])
                salida.append({"attributeId": h["attributeId"], "index": h["index"], "name": h["name"],
                               "isHidden": h.get("isHidden", False), "isLocked": h.get("isLocked", False),
                               "isWireframe": False, "intersectionGroupNr": 1})
            return {"layers": salida}
        if comando in crear:
            tipo, clave = crear[comando]
            ids = []
            for datos in parametros[clave]:
                guid = (datos.get("attributeId") or {}).get("guid") if parametros.get("overwriteExisting") else None
                existente = next((h for h in self.attrs[tipo] if h["attributeId"]["guid"] == guid), None) or \
                    next((h for h in self.attrs[tipo] if h["name"] == datos["name"]), None)
                if existente is not None and parametros.get("overwriteExisting") and tipo in ("Layer", "Surface",
                                                                                               "BuildingMaterial"):
                    existente.update({k: datos[k] for k in ("isHidden", "isLocked") if k in datos})
                    if tipo == "Surface":
                        # Como Archicad: la superficie que ya tiene una imagen se queda con esa.
                        antes = (self.superficies.get(existente["attributeId"]["guid"]) or {}).get("texture")
                        self.superficies[existente["attributeId"]["guid"]] = dict(datos)
                        if antes and "texture" in datos:
                            datos["texture"] = {**datos["texture"], "name": antes["name"]}
                            self.superficies[existente["attributeId"]["guid"]] = dict(datos)
                        existente["name"] = datos["name"]
                    if tipo == "BuildingMaterial":
                        self.materiales[existente["attributeId"]["guid"]] = dict(datos)
                    ids.append({"attributeId": existente["attributeId"]})
                    continue
                if any(h["name"] == datos["name"] for h in self.attrs[tipo]):
                    ids.append({"error": {"code": 1, "message": "Ya existe."}})
                    continue
                h = self._nuevo(tipo, datos["name"])
                h.update({k: datos[k] for k in ("isHidden", "isLocked") if k in datos})
                if tipo == "Composite":
                    self.compuestos[h["attributeId"]["guid"]] = datos["skins"]
                if tipo == "Surface":
                    self.superficies[h["attributeId"]["guid"]] = dict(datos)
                if tipo == "Fill":
                    self.rellenos[h["attributeId"]["guid"]] = dict(datos)
                if tipo == "BuildingMaterial":
                    self.materiales[h["attributeId"]["guid"]] = dict(datos)
                ids.append({"attributeId": h["attributeId"]})
            return {"attributeIds": ids}
        if comando in ("GetFills", "GetBuildingMaterials"):
            tipo, datos, clave = (("Fill", self.rellenos, "fills") if comando == "GetFills"
                                  else ("BuildingMaterial", self.materiales, "buildingMaterials"))
            salida = []
            for item in parametros["attributeIds"]:
                guid = item["attributeId"]["guid"]
                h = next(h for h in self.attrs[tipo] if h["attributeId"]["guid"] == guid)
                d = {k: v for k, v in datos.get(guid, {}).items() if k not in ("name", "attributeId")}
                if tipo == "Fill":
                    d.setdefault("subType", "Vector")
                    if "fields" in parametros:
                        d = {k: v for k, v in d.items() if k in parametros["fields"]}
                salida.append({"attributeId": h["attributeId"], "index": h["index"], "name": h["name"], **d})
            return {clave: salida}
        if comando == "AddFilesToEmbeddedLibrary":
            for f in parametros["files"]:
                assert Path(f["inputPath"]).is_file(), f["inputPath"]
                self.biblioteca[f["outputPath"]] = f["inputPath"]
            return {"executionResults": [{"success": True} for _ in parametros["files"]]}
        if comando == "ReloadLibraries":
            return {"success": True}
        if comando == "GetSurfaces":
            salida = []
            for item in parametros["attributeIds"]:
                guid = item["attributeId"]["guid"]
                h = next(h for h in self.attrs["Surface"] if h["attributeId"]["guid"] == guid)
                d = {"ambientReflection": 70, "diffuseReflection": 70, "specularReflection": 0,
                     **{k: v for k, v in self.superficies.get(guid, {}).items() if k not in ("name", "attributeId")}}
                salida.append({"attributeId": h["attributeId"], "index": h["index"], "name": h["name"],
                               "materialType": "General", **d})
            return {"surfaces": salida}
        if comando == "GetComposites":
            salida = []
            for item in parametros["attributeIds"]:
                guid = item["attributeId"]["guid"]
                h = next(h for h in self.attrs["Composite"] if h["attributeId"]["guid"] == guid)
                salida.append({"attributeId": h["attributeId"], "index": h["index"], "name": h["name"],
                               "skins": self.compuestos.get(guid, [])})
            return {"composites": salida}
        raise AssertionError(f"comando no simulado: {comando}")


def _plan(caso_patron, falso):
    cab = atributos.leer_cabeceras(falso)
    existentes = atributos.Existentes.desde_cabeceras(cab)
    nombres = [t["name"] for t in caso_patron.model["types"]]
    existentes.capas_compuesto = atributos.leer_capas_compuestos(falso, cab, nombres)
    plan = atributos.planificar(caso_patron.model, caso_patron.manifest, cargar_configuracion(), existentes)
    atributos.filtrar_completar(falso, plan)
    return plan


def test_plan_del_caso_patron(caso_patron):
    plan = _plan(caso_patron, ArchicadFalso())
    assert {"Muros - Exteriores", "Muros - Interiores", "Losas", "Zonas"} <= set(plan.capas)
    # Hormigón armado y Ladrillo macizo tienen regla hacia materiales que ya existen: no se crean.
    nuevos = {m.nombre for m in plan.materiales}
    assert nuevos == {"RVT - Yeso", "RVT - Lana mineral"}
    assert plan.material_de["3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-00001006"] == "Ladrillo"
    ladrillo25 = next(c for c in plan.compuestos if c.nombre == "Ladrillo 25")
    assert [c.tipo for c in ladrillo25.capas] == ["Finish", "Core", "Other", "Finish"]
    assert ladrillo25.espesor == pytest.approx(0.25)
    assert {c.nombre for c in plan.compuestos} == {"Ladrillo 25", "Tabique 10", "Hormigón 30", "Losa HA 20"}
    assert next(c for c in plan.compuestos if c.nombre == "Losa HA 20").uso == "Slab"
    assert [z["name"] for z in plan.categorias_zona] == ["Social", "Servicio", "Privado"]
    assert any("apilado" in a for a in plan.avisos)


def _material(caso_patron, nombre):
    return next(m for m in caso_patron.model["materials"] if m["name"] == nombre)


def test_relleno_inexistente_sin_geometria_avisa_y_no_inventa(caso_patron):
    del _material(caso_patron, "Lana mineral")["cutPattern"]
    plan = _plan(caso_patron, ArchicadFalso())
    lana = next(m for m in plan.materiales if m.nombre == "RVT - Lana mineral")
    assert lana.relleno is None
    assert any("\"Aislante\"" in a for a in plan.avisos)


def test_patron_de_revit_se_crea_como_trama_igual(caso_patron):
    falso = ArchicadFalso()
    plan = _plan(caso_patron, falso)
    lana = next(m for m in plan.materiales if m.nombre == "RVT - Lana mineral")
    assert lana.relleno == "RVT - Aislante"
    assert [r["name"] for r in plan.rellenos] == ["RVT - Aislante"]
    aislante = plan.rellenos[0]
    # Patrón de dibujo: medidas del papel (2 mm) → unidades de 1 mm con separación 0,001, no escala con el plano.
    assert aislante["scaleWithPlan"] is False and aislante["horizontalSpacing"] == 0.001
    assert aislante["lineItems"] == [{"direction": pytest.approx(0.785398163), "frequency": 2.0, "offsetLine": 0.0,
                                      "offset": {"x": 0.0, "y": 0.0}}]
    assert atributos.aplicar(falso, plan, caso_patron_carpeta()) == []
    trama = next(h for h in falso.attrs["Fill"] if h["name"] == "RVT - Aislante")
    material = next(h for h in falso.attrs["BuildingMaterial"] if h["name"] == "RVT - Lana mineral")
    assert falso.materiales[material["attributeId"]["guid"]]["cutFillIndex"] == trama["index"]
    assert not _plan(caso_patron, falso).rellenos


def test_patron_de_modelo_lleva_medidas_reales_y_trazos(caso_patron):
    ladrillo = _material(caso_patron, "Ladrillo macizo")["cutPattern"]
    datos = atributos.datos_relleno("RVT - Ladrillo", ladrillo)
    assert datos["scaleWithPlan"] is True and datos["horizontalSpacing"] == 1.0
    tendel, llaga = datos["lineItems"]
    assert tendel["frequency"] == 0.075 and "lineLengths" not in tendel
    assert llaga["direction"] == pytest.approx(math.pi / 2)
    assert (llaga["frequency"], llaga["offsetLine"], llaga["lineLengths"]) == (0.12, 0.075, [0.075, 0.075])
    # Trazos impares (trazo, hueco, trazo): Archicad pide pares.
    ladrillo["grids"][1]["segments"] = [0.1, 0.05, 0.1]
    assert atributos.datos_relleno("x", ladrillo)["lineItems"][1]["lineLengths"] == [0.1, 0.05, 0.1, 0.0]


def test_patron_solido_usa_la_trama_solida_de_archicad(caso_patron):
    _material(caso_patron, "Lana mineral")["cutPattern"] = {"name": "<Relleno sólido>", "target": "drafting",
                                                           "solid": True, "grids": []}
    falso = ArchicadFalso()
    plan = _plan(caso_patron, falso)
    assert not plan.rellenos
    assert atributos.aplicar(falso, plan, caso_patron_carpeta()) == []
    solida = next(h for h in falso.attrs["Fill"] if h["name"] == "Relleno Sólido")
    material = next(h for h in falso.attrs["BuildingMaterial"] if h["name"] == "RVT - Lana mineral")
    assert falso.materiales[material["attributeId"]["guid"]]["cutFillIndex"] == solida["index"]


def caso_patron_carpeta():
    return Path(__file__).resolve().parents[2] / "caso_patron" / "paquete"


def test_imagen_de_la_apariencia_va_a_la_biblioteca_y_a_la_superficie(caso_patron):
    falso = ArchicadFalso()
    plan = _plan(caso_patron, falso)
    assert [t.archivo for t in plan.texturas] == ["textures/Yeso_fino.png"]
    assert atributos.aplicar(falso, plan, caso_patron_carpeta()) == []
    assert list(falso.biblioteca) == ["BIM Bridge/Texturas/RVT_Yeso_fino.png"]
    yeso = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Yeso")
    assert falso.superficies[yeso["attributeId"]["guid"]]["texture"] == {
        "name": "RVT_Yeso_fino", "xSize": 0.6, "ySize": 0.6, "rotationAngle": 0.0}
    assert "ReloadLibraries" in falso.enviados


def test_imagen_que_falta_en_el_paquete_deja_solo_el_color(caso_patron, tmp_path):
    falso = ArchicadFalso()
    plan = _plan(caso_patron, falso)
    errores = atributos.aplicar(falso, plan, tmp_path)
    assert len(errores) == 1 and "Yeso_fino.png" in errores[0]
    yeso = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Yeso")
    assert "texture" not in falso.superficies[yeso["attributeId"]["guid"]]
    assert "AddFilesToEmbeddedLibrary" not in falso.enviados


def test_imagen_no_encontrada_en_revit_se_avisa(caso_patron):
    yeso = _material(caso_patron, "Yeso")
    del yeso["texture"]
    plan = _plan(caso_patron, ArchicadFalso())
    assert not plan.texturas
    assert any("Yeso fino.png" in a and "solo el color" in a for a in plan.avisos)


def test_dibujo_generado_por_revit_se_avisa(caso_patron):
    plan = _plan(caso_patron, ArchicadFalso())
    assert any("Lana mineral" in a and "ruido" in a and "solo el color" in a for a in plan.avisos)


def test_cambiar_solo_el_giro_o_la_imagen_actualiza_la_superficie(caso_patron):
    falso = ArchicadFalso()
    atributos.aplicar(falso, _plan(caso_patron, falso), caso_patron_carpeta())
    yeso = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Yeso")["attributeId"]["guid"]
    textura = _material(caso_patron, "Yeso")["texture"]

    textura["rotation"] = 2 * math.pi       # una vuelta entera es el mismo giro
    plan = _plan(caso_patron, falso)
    atributos.filtrar_completar(falso, plan)
    assert not plan.completar

    textura["rotation"] = math.pi / 2
    plan = _plan(caso_patron, falso)
    atributos.filtrar_completar(falso, plan)
    assert [a.material for a in plan.completar] == ["RVT - Yeso"]
    actualizados, errores = atributos.completar_apariencia(falso, plan, caso_patron_carpeta())
    assert actualizados == ["RVT - Yeso"] and errores == []
    assert falso.superficies[yeso]["texture"]["rotationAngle"] == 90          # Archicad: grados


def test_cambiar_la_imagen_crea_otra_superficie_y_conserva_la_vieja(caso_patron, tmp_path):
    """Archicad 29 con Tapir 1.7.1 no cambia la imagen de una superficie que ya tiene otra (Casa Larrea, 23-dic-2026)."""
    falso = ArchicadFalso()
    atributos.aplicar(falso, _plan(caso_patron, falso), caso_patron_carpeta())
    vieja = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Yeso")
    textura = _material(caso_patron, "Yeso")["texture"]
    (tmp_path / "textures").mkdir()
    (tmp_path / "textures/Yeso_fino_1a2b3c4d.png").write_bytes((caso_patron_carpeta() / textura["file"]).read_bytes())
    textura["file"] = "textures/Yeso_fino_1a2b3c4d.png"

    plan = _plan(caso_patron, falso)
    assert [a.material for a in plan.completar] == ["RVT - Yeso"]
    actualizados, errores = atributos.completar_apariencia(falso, plan, tmp_path)
    assert actualizados == ["RVT - Yeso"] and errores == []
    assert vieja["name"] == "RVT - Yeso (imagen anterior)" and plan.apartadas == [vieja["name"]]
    assert falso.superficies[vieja["attributeId"]["guid"]]["texture"]["name"] == "RVT_Yeso_fino"
    nueva = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Yeso")
    assert falso.superficies[nueva["attributeId"]["guid"]]["texture"]["name"] == "RVT_Yeso_fino_1a2b3c4d"
    material = next(h for h in falso.attrs["BuildingMaterial"] if h["name"] == "RVT - Yeso")
    assert falso.materiales[material["attributeId"]["guid"]]["cutSurfaceIndex"] == nueva["index"]
    assert not _plan(caso_patron, falso).completar          # la siguiente importación no toca nada


def test_materiales_de_antes_reciben_trama_e_imagen_sin_perder_lo_demas(caso_patron):
    falso = ArchicadFalso()
    # Importación anterior sin tramas ni imágenes.
    antiguo = _material(caso_patron, "Lana mineral")["cutPattern"], _material(caso_patron, "Yeso")["texture"]
    del _material(caso_patron, "Lana mineral")["cutPattern"], _material(caso_patron, "Yeso")["texture"]
    plan = _plan(caso_patron, falso)
    atributos.aplicar(falso, plan, caso_patron_carpeta())
    yeso = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Yeso")["attributeId"]["guid"]
    color = falso.superficies[yeso]["surfaceColor"]

    _material(caso_patron, "Lana mineral")["cutPattern"], _material(caso_patron, "Yeso")["texture"] = antiguo
    plan = _plan(caso_patron, falso)
    atributos.filtrar_completar(falso, plan)
    assert {a.material for a in plan.completar} == {"RVT - Lana mineral", "RVT - Yeso"}
    assert plan.hay_cambios
    assert atributos.aplicar(falso, plan, caso_patron_carpeta()) == []
    actualizados, errores = atributos.completar_apariencia(falso, plan, caso_patron_carpeta())
    assert errores == [] and set(actualizados) == {"RVT - Lana mineral", "RVT - Yeso"}
    assert falso.superficies[yeso]["texture"]["name"] == "RVT_Yeso_fino"
    assert falso.superficies[yeso]["surfaceColor"] == color and falso.superficies[yeso]["diffuseReflection"] == 80
    lana = next(h for h in falso.attrs["BuildingMaterial"] if h["name"] == "RVT - Lana mineral")["attributeId"]["guid"]
    trama = next(h for h in falso.attrs["Fill"] if h["name"] == "RVT - Aislante")
    assert falso.materiales[lana]["cutFillIndex"] == trama["index"]
    assert "cutSurfaceIndex" in falso.materiales[lana]

    # Tercera vez: ya está todo, no hay nada que completar.
    plan = _plan(caso_patron, falso)
    atributos.filtrar_completar(falso, plan)
    assert not plan.completar and not plan.hay_cambios


def test_mismo_nombre_en_muro_y_losa_se_distingue(caso_patron):
    losa = next(t for t in caso_patron.model["types"] if t["name"] == "Losa HA 20")
    losa["name"] = "Hormigón 30"
    plan = _plan(caso_patron, ArchicadFalso())
    nombres = {c.nombre for c in plan.compuestos}
    assert {"Hormigón 30 (Muro)", "Hormigón 30 (Losa)"} <= nombres


def test_membrana_de_espesor_cero_se_omite(caso_patron):
    muro = next(t for t in caso_patron.model["types"] if t["name"] == "Ladrillo 25")
    muro["layers"].insert(1, {"function": "Membrane", "materialUniqueId": None, "thickness": 0.0, "isCore": False})
    plan = _plan(caso_patron, ArchicadFalso())
    assert len(next(c for c in plan.compuestos if c.nombre == "Ladrillo 25").capas) == 4
    assert any("membrana" in a for a in plan.avisos)


def test_aplicar_y_comprobar_y_repetir_no_crea_nada(caso_patron):
    falso = ArchicadFalso()
    plan = _plan(caso_patron, falso)
    assert atributos.aplicar(falso, plan, caso_patron_carpeta()) == []
    capas, _ = atributos.capas_del_modelo(caso_patron.model, caso_patron.manifest, cargar_configuracion())
    assert atributos.comprobar(falso, plan, capas) == []
    # Las capas de cada compuesto usan el material real de Archicad, por su identificador.
    ladrillo = next(h for h in falso.attrs["BuildingMaterial"] if h["name"] == "Ladrillo")["attributeId"]["guid"]
    compuesto = next(h for h in falso.attrs["Composite"] if h["name"] == "Tabique 10")["attributeId"]["guid"]
    assert falso.compuestos[compuesto][0]["buildingMaterialId"]["attributeId"]["guid"] == ladrillo

    segundo = _plan(caso_patron, falso)
    assert not segundo.hay_cambios
    assert set(segundo.reutilizados) == {"Ladrillo 25", "Tabique 10", "Hormigón 30", "Losa HA 20"}


def test_compuesto_del_usuario_con_otras_capas_no_se_toca(caso_patron):
    falso = ArchicadFalso()
    h = falso._nuevo("Composite", "Tabique 10")
    falso.compuestos[h["attributeId"]["guid"]] = []
    plan = _plan(caso_patron, falso)
    assert "RVT - Tabique 10" in {c.nombre for c in plan.compuestos}
    assert plan.compuesto_de["3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-0000100f"] == "RVT - Tabique 10"


def test_comprobar_detecta_espesor_distinto(caso_patron):
    plan = _plan(caso_patron, ArchicadFalso())
    leidos = {atributos._clave(c.nombre): [(cap.material, cap.espesor, cap.tipo) for cap in c.capas]
              for c in plan.compuestos_esperados}
    leidos["tabique 10"] = [("Ladrillo", 0.12, "Core")]
    fallos = atributos.comprobar_compuestos(plan, leidos)
    assert len(fallos) == 2 and "120.0 mm" in fallos[0]


@pytest.fixture
def archicad(monkeypatch):
    falso = ArchicadFalso()
    monkeypatch.setattr(importar_atributos, "ClienteArchicad", lambda *a, **k: falso)
    return falso


def test_guion_de_punta_a_punta(archicad, raiz, monkeypatch, tmp_path, capsys):
    import shutil
    paquete = tmp_path / "caso.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", paquete)
    monkeypatch.setattr("builtins.input", lambda _p: "s")
    assert importar_atributos.main([str(paquete)]) == 0
    assert "Atributos listos" in capsys.readouterr().out
    assert (tmp_path / "report.html").exists()
    # Segunda vez: nada que crear, no pregunta y sigue correcto.
    monkeypatch.setattr("builtins.input", lambda _p: pytest.fail("no debería preguntar"))
    enviados = len(archicad.enviados)
    assert importar_atributos.main([str(paquete)]) == 0
    assert not any(c.startswith("Create") for c in archicad.enviados[enviados:])


def test_las_superficies_no_salen_negras_y_se_reparan_las_de_antes():
    """Casa Larrea: CreateSurfaces sin reflexión deja la superficie negra en 3D aunque tenga color."""
    falso = ArchicadFalso()
    falso.tapir("CreateSurfaces", {"surfaceDataArray": [
        {"name": "RVT - Viejo", "materialType": "General", "surfaceColor": {"red": 0.7, "green": 0.7, "blue": 0.7},
         "ambientReflection": 0, "diffuseReflection": 0, "specularReflection": 0}]})
    assert atributos.reparar_superficies(falso, "RVT - ") == ["RVT - Viejo"]
    guid = next(h for h in falso.attrs["Surface"] if h["name"] == "RVT - Viejo")["attributeId"]["guid"]
    assert falso.superficies[guid]["diffuseReflection"] > 0
    assert falso.superficies[guid]["surfaceColor"] == {"red": 0.7, "green": 0.7, "blue": 0.7}
    assert atributos.reparar_superficies(falso, "RVT - ") == []          # ya no hay que repetirlo
    nueva = atributos._superficie("RVT - X", {"color": {"red": 1, "green": 0, "blue": 0}})
    assert nueva["ambientReflection"] and nueva["diffuseReflection"]
