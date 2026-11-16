"""Fase 13 · Parámetros de Revit como propiedades de Archicad (grupo «Revit») y código de montaje como clasificación,
con las reglas medidas en P15: valor por defecto obligatorio, disponibilidad, números con punto al escribir."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, propiedades
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = propiedades.ETIQUETA


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _editar(paquete, cambio):
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    cambio(modelo)
    (paquete / "model.json").write_text(json.dumps(modelo, ensure_ascii=False), encoding="utf-8")
    return modelo


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, config=cargar_configuracion(), carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA]


def _valores(falso, nombre):
    pid = next(g for g, p in falso.muros.props.items() if p["nombre"] == nombre)
    return {g: t for (g, q), t in falso.muros.valores_prop.items() if q == pid}


def test_los_parametros_llegan_como_propiedades_del_grupo_revit(paquete):
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    con = [e for lista in modelo["elements"].values() for e in lista
           if any(v is not None for v in (e.get("parameters") or {}).values())]
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    hechos = [it for it in items if it["status"] == "updated"]
    assert len(hechos) + sum(1 for it in items if it["status"] == "skipped") == len(con)
    assert len(hechos) >= 20
    assert list(falso.muros.grupos_prop.values()) == ["Revit"]
    assert {p["nombre"] for p in falso.muros.props.values()} >= {"Marca", "Función", "Resistencia al fuego"}
    assert "Exterior" in _valores(falso, "Función").values()
    assert prep.plan_propiedades.describir()[0].startswith("Escribir ")


def test_reimportar_reutiliza_las_propiedades(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = dict(falso.muros.props)
    _prep, items = _importar(falso, paquete)
    assert falso.muros.props.keys() == antes.keys()
    assert [it["message"] for it in items if it["status"] == "error"] == []
    # Nada cambió: no se reescribe nada (Fase 18).
    assert {it["status"] for it in items if it["status"] != "skipped"} == {"unchanged"}


def test_cambiar_un_parametro_no_rehace_el_elemento(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    muros = set(falso.muros.muros)

    def cambio(m):
        m["elements"]["walls"][0]["parameters"]["Resistencia al fuego"] = "EI 240"
    _editar(paquete, cambio)
    _prep, items = _importar(falso, paquete)
    assert set(falso.muros.muros) == muros
    assert len([it for it in items if it["status"] == "updated"]) == 1
    assert "EI 240" in _valores(falso, "Resistencia al fuego").values()


def test_numeros_si_no_y_codigo_de_montaje(paquete):
    def cambio(m):
        w = m["elements"]["walls"][0]
        w["parameters"].update({"Área": 14.88, "Estructural": True, "Código de montaje": "B2010",
                                "Descripción de montaje": "Muros exteriores"})
        m["parameterDefinitions"] += [
            {"name": "Estructural", "dataType": "autodesk.spec:spec.bool-1.0.0", "storageType": "Integer", "unit": "", "isInstance": True},
            {"name": "Código de montaje", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": False},
            {"name": "Descripción de montaje", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": False}]
    modelo = _editar(paquete, cambio)
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    tipos = {p.nombre: p.tipo for p in prep.plan_propiedades.propiedades}
    assert tipos["Área"] == "area" and tipos["Estructural"] == "string"
    guid = prep.estado.guid_de(modelo["elements"]["walls"][0]["uniqueId"])
    assert _valores(falso, "Área")[guid] == "14,88"
    assert _valores(falso, "Estructural")[guid] == "Sí"
    sistema = next(g for g, s in falso.muros.sistemas.items() if s["name"] == propiedades.SISTEMA)
    item = falso.muros.clasificaciones[(guid, sistema)]
    assert next(i for i in falso.muros.items_planos(sistema) if i["guid"] == item)["id"] == "B2010"
    muro = next(it for it in items if it["archicadGuid"] == guid)
    assert "clasificado como B2010" in muro["message"]


def test_detecta_un_valor_que_archicad_no_guardo(paquete):
    falso = ArchicadFalso()
    original = falso.muros._SetPropertyValuesOfElements

    def pierde(p):
        r = original(p)
        for x in p["elementPropertyValues"]:
            falso.muros.valores_prop.pop((x["elementId"]["guid"], x["propertyId"]["guid"]), None)
        return r
    falso.muros._SetPropertyValuesOfElements = pierde
    _prep, items = _importar(falso, paquete)
    assert any(it["status"] == "error" and "en Revit" in it["message"] for it in items)


@pytest.mark.parametrize("leido, valor, tipo, esperado", [
    ("2,75", 2.75, "length", True), ("2,76", 2.755, "length", True), ("2,70", 2.75, "length", False),
    ("12.500", 12.5, "number", True), ("1.200,50", 1200.5, "area", True), ("7", 7, "integer", True),
    ("Sí", True, "string", True), ("Exterior", "Exterior", "string", True),
])
def test_coincide(leido, valor, tipo, esperado):
    assert propiedades.coincide(valor, leido, tipo) is esperado


def test_texto_con_punto_decimal():
    assert propiedades.texto(12.5, "number") == "12.5"
    assert propiedades.texto(3.0, "area") == "3"
    assert propiedades.texto(False, "string") == "No"


def test_capas_ocultas_por_la_combinacion_se_abren_y_luego_quedan_como_estaban(paquete):
    """Con una combinación de capas que oculta las de BIM Bridge, Archicad no deja escribir propiedades."""
    falso = ArchicadFalso()
    _importar(falso, paquete)
    for h in falso.attrs["Layer"]:
        h["isHidden"] = True
        h["isLocked"] = h["name"] != "Capa de Arquitectura"
    antes = {h["name"]: (h["isHidden"], h["isLocked"]) for h in falso.attrs["Layer"]}
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert {h["name"]: (h["isHidden"], h["isLocked"]) for h in falso.attrs["Layer"]} == antes


def test_las_fases_de_revit_van_como_propiedad_y_el_informe_explica_el_estado_de_reforma(paquete):
    def fases(modelo):
        modelo["phases"] = [{"name": "Existente", "sequence": 0}, {"name": "Nueva construcción", "sequence": 1}]
        muros = modelo["elements"]["walls"]
        for i, m in enumerate(muros):
            estado = "Derribo" if i == 0 else "Nuevo" if i == 1 else "Existente"
            m.setdefault("parameters", {}).update({"Fase de creación": "Existente", "Estado de reforma": estado})
            if estado == "Derribo":
                m["parameters"]["Fase de derribo"] = "Nueva construcción"
    _editar(paquete, fases)
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert prep.plan_propiedades.reforma["Derribo"] == 1 and prep.plan_propiedades.reforma["Nuevo"] == 1
    assert {"Derribo", "Nuevo"} <= set(_valores(falso, "Estado de reforma").values())
    fase = next(it for it in items if it.get("name") == "Fases de Revit")
    assert fase["status"] == "skipped" and "1 derribo, 1 nuevo" in fase["message"]
    assert "Buscar y seleccionar" in fase["hint"]
    assert any("Fases de Revit" in a for a in prep.plan_propiedades.avisos)


def test_si_todo_es_existente_no_hay_pasos_de_reforma():
    plan = propiedades.PlanPropiedades(reforma={"Existente": 4})
    assert propiedades.pasos_reforma(plan) == []


def test_nombres_que_solo_cambian_en_mayusculas_no_chocan():
    """Casa Larrea: «Area» de Revit y «area» de una familia de puerta. Archicad no distingue mayúsculas."""
    modelo = {"parameterDefinitions": [], "elements": {"doors": [
        {"uniqueId": "p1", "category": "OST_Doors", "parameters": {"Area": 1.5, "area": 2.0}},
        {"uniqueId": "p2", "category": "OST_Doors", "parameters": {"area": 3.0}}]}}
    plan = propiedades.planificar(modelo)
    assert sorted(p.nombre for p in plan.propiedades) == ["Area", "area (2)"]
    assert plan.elementos[0].valores == {"Area": 1.5, "area (2)": 2.0}
    assert plan.elementos[1].valores == {"area (2)": 3.0}
    assert any("area (2)" in a for a in plan.avisos)
