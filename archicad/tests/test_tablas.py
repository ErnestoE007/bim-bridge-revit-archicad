"""Tablas: cada tabla de Revit como hoja de trabajo «Tabla - <nombre>» con la tabla dibujada en 2D (textos y líneas)
y colocada en su plano donde estaba en Revit. Archicad no deja crear Listados desde fuera (Fase 16, nivel C)."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, tablas
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

PUERTAS = "schedules/Tabla de puertas.json"


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, config=cargar_configuracion(), carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] in ("Vistas", "Anotaciones", "Planos")]


def _hoja(falso, nombre):
    nav = falso.muros.navegador
    return next(i for i in nav.items.values() if i["type"] == "WorksheetDrawingItem" and i["mapa"] == "proyecto"
                and i["name"] == "Tabla - " + nombre)


def _dibujado(falso, hoja):
    return [e for e in falso.muros.navegador.dibujos.values() if e["db"] == "db:" + hoja["guid"]]


def test_la_tabla_se_dibuja_con_su_titulo_sus_celdas_y_su_reticula():
    tabla = {"uniqueId": "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-0000107a", "name": "Puertas",
             "table": {"header": [["Puertas", ""]], "body": [["Marca", "Ancho"], ["P1", "0,90"]],
                       "columnWidths": [0.02, 0.03], "headerRowHeights": [0.008], "bodyRowHeights": [0.006, 0.005]}}
    assert tablas.tamano(tabla) == pytest.approx((0.05, 0.019))
    an = tablas.anotaciones(tabla)
    textos = {a["text"]: a for a in an if a["kind"] == "text"}
    assert set(textos) == {"Puertas", "Marca", "Ancho", "P1", "0,90"}
    # Título centrado a todo lo ancho; el resto a la izquierda de su celda, a 1:100 (papel × 100).
    assert textos["Puertas"]["position"] == {"x": 2.5, "y": -0.4} and textos["Puertas"]["anchor"] == "MiddleMiddle"
    assert textos["Ancho"]["position"] == {"x": pytest.approx(2.15), "y": pytest.approx(-1.1)}
    assert textos["P1"]["height"] == pytest.approx(0.0025)
    assert textos["P1"]["textStyle"] == {"bold": False}
    # Lo que no cabe en su celda se estrecha (Revit lo partiría en líneas) y, si no basta, se achica.
    largo = tablas.anotaciones({**tabla, "table": {**tabla["table"], "body": [["Superficie de paso", "x"]]}})
    sup = next(a for a in largo if a.get("text") == "Superficie de paso")
    assert sup["textStyle"]["widthFactor"] == 0.75 and sup["height"] < 0.0025
    assert len(sup["text"]) * tablas.ANCHO_LETRA * sup["height"] * 0.75 <= 0.02 - 2 * tablas.MARGEN + 1e-5
    lineas = [a for a in an if a["kind"] == "detailCurve"]
    # 3 de contorno + 3 bajo cada fila + 1 vertical que empieza bajo el título.
    assert len(lineas) == 7
    vertical = next(a for a in lineas if a["uniqueId"].endswith("#columna-0"))
    assert vertical["curve"]["start"] == {"x": 2.0, "y": -0.8} and vertical["curve"]["end"] == {"x": 2.0, "y": -1.9}


def test_cada_tabla_llega_a_su_hoja_de_trabajo_y_a_su_plano(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    nav = falso.muros.navegador
    puertas = json.loads((paquete / PUERTAS).read_text(encoding="utf-8"))
    hoja = _hoja(falso, "Tabla de puertas")
    textos = sorted(e["datos"]["text"] for e in _dibujado(falso, hoja) if e["tipo"] == "Text")
    celdas = sorted(c.strip() for f in puertas["table"]["header"] + puertas["table"]["body"] for c in f if c.strip())
    assert textos == celdas
    # En el Mapa de Vistas, en Revit/Tablas a 1:100.
    clon = next(i for i in nav.vistas() if i["name"] == "Tabla - Tabla de puertas")
    assert nav.items[clon["parent"]]["name"] == "Tablas" and clon["settings"]["drawingScale"] == 100
    # Una sola fila por tabla en el informe.
    fila = [it for it in items if it["name"] == "Tabla - Tabla de puertas" and it["category"] == "Anotaciones"]
    assert len(fila) == 1 and "copia de Revit" in fila[0]["message"]
    # Colocada en A-601 con la esquina superior izquierda donde estaba en Revit.
    a601 = next(i for i in nav.items.values() if i["type"] == "LayoutItem" and i["uiId"] == "A-601")
    hojas = json.loads((paquete / "sheets.json").read_text(encoding="utf-8"))
    instancia = next(t for h in hojas["sheets"] for t in h.get("schedules", []) if t["scheduleUniqueId"] == puertas["uniqueId"])
    dibujo = next(e["datos"] for e in nav.dibujos.values()
                  if e["tipo"] == "Drawing" and e["db"] == "db:" + a601["db"] and e["datos"]["name"] == "Tabla - Tabla de puertas")
    assert dibujo["pos"] == pytest.approx(instancia["point"])
    # Sin título de dibujo, como en Revit (P19).
    assert dibujo["titleLibraryPartIndex"] == -1
    assert any("Dibujar 5 tablas" in linea for linea in prep.plan_anotaciones.describir())


def test_si_la_tabla_pierde_filas_se_borran_las_que_sobran(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    hoja = _hoja(falso, "Tabla de puertas")
    antes = len(_dibujado(falso, hoja))
    doc = json.loads((paquete / PUERTAS).read_text(encoding="utf-8"))
    quitada = doc["table"]["body"].pop(1)
    doc["table"].get("bodyRowHeights", []) and doc["table"]["bodyRowHeights"].pop(1)
    (paquete / PUERTAS).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    textos = [e["datos"]["text"] for e in _dibujado(falso, hoja) if e["tipo"] == "Text"]
    assert quitada[0] not in textos
    # Una fila menos: sus textos y su línea ya no están, y nada se duplica.
    assert len(_dibujado(falso, hoja)) == antes - sum(1 for c in quitada if c.strip()) - 1
    assert len([h for h in falso.muros.navegador.items.values() if h["name"] == "Tabla - Tabla de puertas"
                and h["mapa"] == "proyecto"]) == 1


def test_las_revisiones_de_cada_hoja_van_como_tabla_en_la_esquina_superior_derecha():
    hoja = {"uniqueId": "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-00000010", "number": "A-101",
            "titleBlock": {"width": 0.841, "height": 0.594},
            "revisions": [{"sequence": 3, "number": "3", "date": "16-10-2026", "description": "Huecos"},
                          {"sequence": 2, "number": "2", "date": "15-10-2026", "description": "Emisión", "issuedBy": "EE"}]}
    (t,) = tablas.de_revisiones([hoja, {"uniqueId": hoja["uniqueId"][:-1] + "1", "number": "A-201"}])
    assert t["uniqueId"] == "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-ffffffef" and t["name"] == "Revisiones A-101"
    assert t["table"]["header"][1] == ["Nº", "Fecha", "Descripción", "Emitida por"]
    assert [f[0] for f in t["table"]["body"]] == ["2", "3"]          # en el orden de Revit
    lugar = tablas.lugar_revisiones(t, hoja)
    ancho, _ = tablas.tamano(t)
    assert lugar["point"] == pytest.approx({"x": 0.841 - 0.010 - ancho, "y": 0.594 - 0.010})
    # Si el cajetín de Revit tiene su tabla de revisiones, va donde estaba.
    revit = {"point": {"x": 0.7, "y": 0.2}}
    assert tablas.lugar_revisiones(t, {**hoja, "revisionSchedule": revit})["point"] == revit["point"]
