"""Vistas: plantas clonadas del piso, secciones y alzados con CreateSections mirando hacia donde mira Revit (P16c),
vistas de dibujo y leyendas como hojas de trabajo, todo en Revit/<tipo> del Mapa de Vistas con su nombre y escala."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, vistas
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = vistas.ETIQUETA


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, config=cargar_configuracion(), carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA]


def _vistas_json(paquete):
    return json.loads((paquete / "views.json").read_text(encoding="utf-8"))


def _guardar_vistas(paquete, doc):
    (paquete / "views.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _clones(falso):
    nav = falso.muros.navegador
    salida = {}
    for i in nav.vistas():
        carpeta = nav.items[i["parent"]]["name"]
        salida[i["name"]] = (carpeta, i["type"], i["settings"]["drawingScale"] if i["settings"] else None)
    return salida


def test_cada_vista_llega_al_mapa_de_vistas_con_nombre_y_escala(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sorted(it["name"] for it in items if it["status"] == "created") == [
        "Alzado Sur", "Detalle encuentro muro-losa", "Detalle tipo de carpintería", "Leyenda de muros", "Planta 1",
        "Planta baja", "Sección A-A", "Sección B-B",
        # Las tablas y las revisiones de cada hoja llegan como hojas de trabajo (tablas.py).
        "Tabla - Revisiones A-101", "Tabla - Revisiones A-201", "Tabla - Tabla de habitaciones", "Tabla - Tabla de muros", "Tabla - Tabla de puertas"]
    (tres_d,) = [it for it in items if it["status"] == "skipped"]
    assert tres_d["name"] == "{3D}" and "3D" in tres_d["message"]
    assert _clones(falso) == {
        "Planta baja": ("Plantas", "StoryItem", 100), "Planta 1": ("Plantas", "StoryItem", 100),
        "Sección A-A": ("Secciones", "SectionItem", 50), "Sección B-B": ("Secciones", "SectionItem", 50),
        "Alzado Sur": ("Alzados", "SectionItem", 100), "Detalle encuentro muro-losa": ("Detalles", "SectionItem", 5),
        "Detalle tipo de carpintería": ("Hojas de trabajo", "WorksheetDrawingItem", 10),
        "Leyenda de muros": ("Hojas de trabajo", "WorksheetDrawingItem", 50),
        "Tabla - Tabla de habitaciones": ("Tablas", "WorksheetDrawingItem", 100),
        "Tabla - Tabla de muros": ("Tablas", "WorksheetDrawingItem", 100),
        "Tabla - Tabla de puertas": ("Tablas", "WorksheetDrawingItem", 100),
        "Tabla - Revisiones A-101": ("Tablas", "WorksheetDrawingItem", 100),
        "Tabla - Revisiones A-201": ("Tablas", "WorksheetDrawingItem", 100)}
    nav = falso.muros.navegador
    revit = [i["name"] for i in nav.items.values() if i["name"].startswith("Revit") and i["mapa"] == "vistas"]
    assert revit == ["Revit"]
    # El piso del Mapa del Proyecto conserva su nombre.
    assert {i["name"] for i in nav.items.values() if i["type"] == "StoryItem" and i["mapa"] == "proyecto"} >= {"Planta baja"}
    assert prep.plan_vistas.describir() == [
        "Crear en el Mapa de Vistas: 2 plantas, 2 secciones, 1 alzados, 1 detalles, 2 hojas de trabajo, 5 tablas"]
    assert any("Los alzados de Revit llegan como secciones" in a for a in prep.plan_vistas.avisos)
    # Al acabar, la ventana activa vuelve a ser una planta.
    assert nav.ventana == "StoryItem"


def test_la_seccion_mira_hacia_donde_mira_revit(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    secciones = {s["datos"]["name"]: s["datos"] for s in falso.muros.navegador.secciones.values()}
    a = secciones["Sección A-A"]
    # Origen (6, 4), mira hacia −y (dirección hacia el observador +y), recorte de −8 a 8 a la derecha (−x).
    assert (a["startCoordinate"], a["endCoordinate"]) == ({"x": 14.0, "y": 4.0}, {"x": -2.0, "y": 4.0})
    assert a["depth"] == 10.0
    inicio, fin = a["startCoordinate"], a["endCoordinate"]
    izquierda = (-(fin["y"] - inicio["y"]), fin["x"] - inicio["x"])
    assert izquierda[1] < 0  # Archicad mira a la izquierda de inicio → fin: hacia −y, como Revit
    b = secciones["Sección B-B"]
    assert b["depth"] == 12.0
    # El detalle no recorta en profundidad: se ve todo, no el fondo de su caja.
    assert secciones["Detalle encuentro muro-losa"]["depth"] == vistas.PROFUNDIDAD_POR_DEFECTO


def test_linea_de_corte_en_diagonal():
    v = {"origin": {"x": 0, "y": 0, "z": 0}, "viewDirection": {"x": -0.7071067811865476, "y": -0.7071067811865476, "z": 0},
         "upDirection": {"x": 0, "y": 0, "z": 1}, "cropBox": {"min": {"x": -1, "y": 0, "z": 0}, "max": {"x": 1, "y": 3, "z": 0},
                                                             "active": True}}
    inicio, fin = vistas.linea_de_corte(v)
    # Mira hacia (+0,707, +0,707): la izquierda de inicio → fin tiene que ser esa.
    izq = (-(fin["y"] - inicio["y"]), fin["x"] - inicio["x"])
    assert izq[0] > 0 and izq[1] > 0
    assert vistas.profundidad_de(v) == vistas.PROFUNDIDAD_POR_DEFECTO


def test_reimportar_no_duplica(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = _clones(falso)
    prep, items = _importar(falso, paquete)
    assert _clones(falso) == antes
    assert len(falso.muros.navegador.secciones) == 4
    assert prep.plan_vistas.describir() == ["13 vistas ya coinciden"]
    assert {it["status"] for it in items} == {"unchanged", "skipped"}


def test_si_cambia_la_seccion_se_rehace_y_la_hoja_se_reutiliza(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    nav = falso.muros.navegador
    vieja = next(g for g, s in nav.secciones.items() if s["datos"]["name"] == "Sección A-A")
    doc = _vistas_json(paquete)
    for v in doc["views"]:
        if v["name"] == "Sección A-A":
            v["farClipOffset"] = 6.0
        if v["name"] == "Leyenda de muros":
            v["name"] = "Leyenda de muros y losas"
        if v["name"] == "Planta 1":
            v["scale"] = 50
    _guardar_vistas(paquete, doc)
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sorted(it["name"] for it in items if it["status"] == "updated") == [
        "Leyenda de muros y losas", "Planta 1", "Sección A-A"]
    assert vieja not in nav.secciones and len(nav.secciones) == 4
    nueva = next(s for s in nav.secciones.values() if s["datos"]["name"] == "Sección A-A")
    assert nueva["datos"]["depth"] == 6.0
    clones = _clones(falso)
    assert clones["Planta 1"] == ("Plantas", "StoryItem", 50)
    assert "Leyenda de muros" not in clones and clones["Leyenda de muros y losas"][0] == "Hojas de trabajo"
    hojas = [i for i in nav.items.values() if i["type"] == "WorksheetDrawingItem" and i["mapa"] == "proyecto"]
    assert len(hojas) == 2 + 5 and "Leyenda de muros y losas" in {h["name"] for h in hojas}   # + 3 tablas y 2 de revisiones
    assert len([i for i in nav.vistas()]) == 8 + 5


def test_el_estado_recuerda_de_donde_sale_cada_vista(paquete):
    falso = ArchicadFalso()
    prep, _items = _importar(falso, paquete)
    entradas = {e["category"]: e for e in prep.estado.entradas.values() if e["kind"] == "navigator"}
    assert set(entradas) == {"FloorPlan", "Section", "Elevation", "Detail", "DraftingView", "Legend", "Schedule"}
    assert entradas["Section"]["sourceGuid"].upper() in falso.muros.navegador.secciones
    assert "sourceGuid" not in entradas["FloorPlan"]


def test_con_una_seccion_delante_se_vuelve_a_la_planta(paquete):
    falso = ArchicadFalso()
    falso.muros.navegador.ventana = "SectionItem"
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []


def test_la_planta_sin_nivel_y_el_detalle_en_planta_se_omiten(caso_patron):
    modelo = caso_patron.model
    lista = [
        {"uniqueId": "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01-00031002", "name": "Sin nivel", "viewType": "FloorPlan",
         "route": "N", "scale": 100, "levelUniqueId": "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01-00099999"},
        {"uniqueId": "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01-00031003", "name": "Llamada", "viewType": "Detail", "route": "N",
         "scale": 20, "origin": {"x": 0, "y": 0, "z": 0}, "viewDirection": {"x": 0, "y": 0, "z": 1},
         "upDirection": {"x": 0, "y": 1, "z": 0},
         "cropBox": {"min": {"x": -1, "y": -1, "z": 0}, "max": {"x": 1, "y": 1, "z": 1}, "active": True}},
        {"uniqueId": "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01-00031004", "name": "Techo PB", "viewType": "CeilingPlan",
         "route": "N", "scale": 100, "levelUniqueId": modelo["levels"][1]["uniqueId"], "templateName": "Techos"},
    ]
    plan = vistas.planificar(lista, modelo)
    assert [o[1] for o in plan.omitidos] == ["Sin nivel", "Llamada"]
    (techo,) = plan.vistas
    assert techo.forma == "planta"
    assert any("techo reflejado" in a for a in techo.avisos) and any("«Techos»" in a for a in techo.avisos)



def _corte(z, ymin, ymax, **extra):
    return {"uniqueId": "u", "name": "Alzado", "viewType": "Elevation", "scale": 100, "origin": {"x": 0, "y": 0, "z": z},
            "viewDirection": {"x": 0, "y": -1, "z": 0}, "upDirection": {"x": 0, "y": 0, "z": 1},
            "cropBox": {"min": {"x": -5, "y": ymin, "z": -3.048}, "max": {"x": 5, "y": ymax, "z": 0}, "active": True}, **extra}


def test_el_alzado_sin_plano_lejano_ve_todo_y_su_marca_va_en_el_piso_de_cota_0():
    from bimbridge_ac.muros import Piso
    assert vistas.profundidad_de(_corte(0, -6, 23)) == vistas.PROFUNDIDAD_POR_DEFECTO
    assert vistas.profundidad_de(_corte(0, -6, 23, farClipOffset=7.5)) == 7.5
    pisos = [Piso(-1, "Sótano", -3.0), Piso(0, "Planta baja", 0.0), Piso(1, "Planta 1", 3.0)]
    plan = lambda v: vistas.VistaPlan(v, "crear")  # noqa: E731
    # Abarca de −6 a 23: caen los tres pisos y gana el de cota 0, no el de debajo de todo.
    assert vistas._piso_de_corte(plan(_corte(0, -6, 23)), pisos) == 0
    # Sección que solo ve la planta 1.
    assert vistas._piso_de_corte(plan(_corte(2.5, 0, 3)), pisos) == 1
    # Por encima de todo: el piso de debajo.
    assert vistas._piso_de_corte(plan(_corte(10, 0, 2)), pisos) == 1


def test_la_planta_de_techo_no_se_llama_igual_que_la_de_suelo():
    base = {"uniqueId": "u", "name": "Planta baja", "scale": 100, "levelUniqueId": "n"}
    assert vistas.VistaPlan({**base, "viewType": "FloorPlan"}, "crear").nombre_archicad == "Planta baja"
    assert vistas.VistaPlan({**base, "viewType": "CeilingPlan"}, "crear").nombre_archicad == "Planta baja (plano de techo)"


def test_si_se_borra_la_carpeta_revit_se_rehace_sin_repetir_secciones(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    nav = falso.muros.navegador
    revit = next(i for i in nav.items.values() if i["name"] == "Revit" and i["mapa"] == "vistas")
    nav._DeleteNavigatorItems({"navigatorItemIds": [{"navigatorItemId": {"guid": revit["guid"]}}]})
    assert nav.vistas() == []
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert len(nav.secciones) == 4 and len(nav.vistas()) == 8 + 5
    assert [i["name"] for i in nav.items.values() if i["mapa"] == "vistas" and i["name"].startswith("Revit")] == ["Revit"]


def test_las_vistas_3d_y_con_cotas_llegan_como_pdf_o_dwg_para_colocar_a_mano(paquete):
    doc = _vistas_json(paquete)
    tres_d = next(v for v in doc["views"] if v["viewType"] == "ThreeD")
    planta = next(v for v in doc["views"] if v["viewType"] == "FloorPlan")
    tres_d["externalFile"], planta["externalFile"] = "external/_3D_.pdf", "external/Planta baja.dwg"
    _guardar_vistas(paquete, doc)
    (paquete / "external").mkdir()
    (paquete / "external" / "_3D_.pdf").write_bytes(b"%PDF")
    (paquete / "external" / "Planta baja.dwg").write_bytes(b"AC1032")
    _prep, items = _importar(ArchicadFalso(), paquete)
    externos = [it for it in items if it["status"] == "skipped" and it.get("route") == "H"]
    assert {it["name"] for it in externos} == {tres_d["name"], planta["name"]}
    dwg = next(it for it in externos if it["name"] == planta["name"])
    assert "DWG" in dwg["message"] and "Colocar Dibujo Externo" in dwg["hint"] and "Planta baja.dwg" in dwg["hint"]
