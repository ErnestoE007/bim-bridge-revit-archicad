"""Fase 3 · atributos: plan sin duplicados y aplicación contra un Archicad simulado."""
import uuid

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
        for tipo, nombres in {"Layer": ["Capa de Arquitectura"], "Line": ["Línea continua", "Discontinua"],
                              "Fill": ["Vacío", "Ladrillo", "Hormigón"], "Surface": ["Pintura - Blanca"],
                              "BuildingMaterial": ["Hormigón - Estructural", "Ladrillo"],
                              "Composite": [], "ZoneCategory": ["Zonas generales"]}.items():
            for n in nombres:
                self._nuevo(tipo, n)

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
                 "CreateComposites": ("Composite", "compositeDataArray"),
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
                existente = next((h for h in self.attrs[tipo] if h["name"] == datos["name"]), None)
                if existente is not None and parametros.get("overwriteExisting") and tipo in ("Layer", "Surface"):
                    existente.update({k: datos[k] for k in ("isHidden", "isLocked") if k in datos})
                    if tipo == "Surface":
                        self.superficies[existente["attributeId"]["guid"]] = dict(datos)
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
                ids.append({"attributeId": h["attributeId"]})
            return {"attributeIds": ids}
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
    return atributos.planificar(caso_patron.model, caso_patron.manifest, cargar_configuracion(), existentes)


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


def test_relleno_inexistente_avisa_y_no_inventa(caso_patron):
    plan = _plan(caso_patron, ArchicadFalso())
    lana = next(m for m in plan.materiales if m.nombre == "RVT - Lana mineral")
    assert lana.relleno is None
    assert any("\"Aislante\"" in a for a in plan.avisos)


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
    assert atributos.aplicar(falso, plan) == []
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
