"""Anotaciones: textos, etiquetas, líneas de detalle y regiones de cada vista, en su planta, su sección o su hoja de
trabajo (P17), sin duplicarse al reimportar."""
import json
import math
import shutil

import pytest

from bimbridge_ac import anotaciones, importacion
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = anotaciones.ETIQUETA
DOC = "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-"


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


def _dibujos(falso):
    """Lo dibujado por las anotaciones (los dibujos colocados en los Planos y las tablas van aparte: test_tablas)."""
    nav = falso.muros.navegador
    tablas = {"db:" + i["guid"] for i in nav.items.values() if i["type"] == "WorksheetDrawingItem" and i["name"].startswith("Tabla - ")}
    return {g: e for g, e in nav.dibujos.items() if e["tipo"] != "Drawing" and e["db"] not in tablas}


def _por_texto(falso):
    return {e["datos"].get("text"): e for e in _dibujos(falso).values() if e["datos"].get("text")}


def test_cada_anotacion_va_a_su_planta_seccion_u_hoja(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    creados = {it["revitUniqueId"] for it in items if it["status"] == "created" and not it["name"].startswith("Tabla - ")}
    assert creados == {DOC + n for n in ("00001064", "00001065", "0000106f", "00001070", "00001072", "00001073",
                                         "00001074", "00001076", "00001077")}
    omitidos = {it["revitUniqueId"]: it["message"] for it in items if it["status"] == "skipped"}
    assert "sello" in omitidos[DOC + "00001066"]                      # etiqueta de habitación
    assert "cotas" in omitidos[DOC + "00001067"].lower() and DOC + "00001068" in omitidos
    assert "notas clave" in omitidos[DOC + "00001069"]
    textos = _por_texto(falso)
    titulo = textos["VIVIENDA CASO PATRÓN"]
    assert titulo["db"] == "piso:0" and titulo["datos"]["height"] == 3.5 and titulo["datos"]["floorIndex"] == 0
    etiqueta = textos["P1"]
    assert etiqueta["tipo"] == "Label" and etiqueta["db"] == "piso:0"
    assert etiqueta["datos"]["parentElementId"]["guid"] == prep.estado.guid_de(DOC + "00001031")
    assert etiqueta["datos"]["leaderLine"] == {"hasLeaderLine": False}
    nav = falso.muros.navegador
    detalle = next(g for g, s in nav.secciones.items() if s["datos"]["name"] == "Detalle encuentro muro-losa")
    del_detalle = [e for e in _dibujos(falso).values() if e["db"] == "db:" + detalle]
    assert sorted(e["tipo"] for e in del_detalle) == ["Hatch", "Line"]
    trama = next(e for e in del_detalle if e["tipo"] == "Hatch")
    assert "fillId" in trama["datos"] and "floorInd" not in trama["datos"]
    hoja = next(i for i in nav.items.values() if i["type"] == "WorksheetDrawingItem" and i["mapa"] == "proyecto"
                and i["name"] == "Detalle tipo de carpintería")
    assert textos["Hoja de 90 cm"]["db"] == "db:" + hoja["guid"]
    arco = next(e for e in _dibujos(falso).values() if e["tipo"] == "Arc")
    assert arco["db"] == "db:" + hoja["guid"]
    assert arco["datos"]["begAngle"] == 0 and math.isclose(arco["datos"]["endAngle"], math.pi / 2, abs_tol=1e-6)
    # Al acabar, una planta delante.
    assert nav.ventana == "StoryItem"
    assert any("9 anotaciones" in linea for linea in prep.plan_anotaciones.describir())
    assert {e["place"] for u, e in prep.estado.entradas.items() if e["kind"] == "annotation" and "#" not in u} == {
        "piso:0", "db:" + detalle, "db:" + hoja["guid"],
        "db:" + next(i["guid"] for i in nav.items.values() if i["name"] == "Leyenda de muros" and i["mapa"] == "proyecto")}


def test_reimportar_no_duplica(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = dict(_dibujos(falso))
    prep, items = _importar(falso, paquete)
    assert _dibujos(falso) == antes
    assert not prep.plan_anotaciones.hay_cambios
    assert {it["status"] for it in items} == {"unchanged", "skipped"}


def test_si_cambia_un_texto_se_rehace_en_su_sitio(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    doc = json.loads((paquete / "views.json").read_text(encoding="utf-8"))
    for v in doc["views"]:
        for a in v.get("annotations", []):
            if a.get("text") == "VIVIENDA CASO PATRÓN":
                a["text"] = "VIVIENDA UNIFAMILIAR"
                a["position"] = {"x": 1.5, "y": 9.5}
        if v["name"] == "Detalle encuentro muro-losa":
            v["farClipOffset"] = 2.0          # la sección se rehace: lo dibujado dentro vuelve a crearse
    (paquete / "views.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sorted(it["revitUniqueId"][-8:] for it in items if it["status"] == "updated") == ["00001064", "0000106f", "00001070"]
    textos = _por_texto(falso)
    assert "VIVIENDA CASO PATRÓN" not in textos
    assert textos["VIVIENDA UNIFAMILIAR"]["datos"]["coordinate"]["x"] == 1.5
    assert len(_dibujos(falso)) == 9


def test_un_arco_horario_empieza_por_su_final():
    curva = {"type": "arc", "start": {"x": 0.9, "y": 0}, "end": {"x": 0, "y": -0.9}, "center": {"x": 0, "y": 0},
             "radius": 0.9, "arcAngle": -math.pi / 2}
    d = anotaciones._arco(curva)
    assert math.isclose(d["begAngle"], -math.pi / 2) and math.isclose(d["endAngle"], 0, abs_tol=1e-9)


def test_etiqueta_de_un_elemento_que_no_se_importo_queda_suelta(paquete):
    falso = ArchicadFalso()
    doc = json.loads((paquete / "views.json").read_text(encoding="utf-8"))
    planta = next(v for v in doc["views"] if v["name"] == "Planta baja")
    planta["annotations"].append({"uniqueId": DOC + "000010aa", "kind": "tag", "position": {"x": 0, "y": 0},
                                  "taggedUniqueId": DOC + "000099aa", "text": "X1", "hasLeader": True})
    (paquete / "views.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    _prep, items = _importar(falso, paquete)
    suelta = next(it for it in items if it["revitUniqueId"] == DOC + "000010aa")
    assert suelta["status"] == "created" and "sin asociar" in suelta["hint"]
    assert "parentElementId" not in _por_texto(falso)["X1"]["datos"]


def test_la_nube_de_revision_es_una_polilinea_cerrada_con_festones_hacia_fuera():
    cuadro = [((0, 0), (2, 0)), ((2, 0), (2, 1)), ((2, 1), (0, 1)), ((0, 1), (0, 0))]   # antihorario
    nube = {"uniqueId": "x", "kind": "revisionCloud", "arcLength": 0.005,
            "curves": [{"type": "line", "start": {"x": a[0], "y": a[1]}, "end": {"x": b[0], "y": b[1]}} for a, b in cuadro]}
    coords, arcos = anotaciones.festones(nube, 100)          # festón de 0,5 m a 1:100
    assert len(coords) == 4 + 2 + 4 + 2 + 1 and coords[0] == coords[-1]
    assert all(a["arcAngle"] > 0 for a in arcos) and arcos[-1]["endIndex"] == len(coords) - 1
    horario = {**nube, "curves": [{"type": "line", "start": c["end"], "end": c["start"]} for c in reversed(nube["curves"])]}
    assert all(a["arcAngle"] < 0 for a in anotaciones.festones(horario, 100)[1])
