"""Planos: cada hoja de Revit como Plano de Archicad en el subconjunto «Revit», con su tamaño en mm, su Plano Maestro y
sus vistas colocadas con el recorte en el Plano y el origen de la vista donde estaba en Revit (P18)."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, planos
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = planos.ETIQUETA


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


def _planos(falso):
    nav = falso.muros.navegador
    return {i["uiId"]: i for i in nav.items.values() if i["type"] == "LayoutItem"}


def _dibujos(falso, plano):
    return [e for e in falso.muros.navegador.dibujos.values() if e["tipo"] == "Drawing" and e["db"] == "db:" + plano["db"]]


def test_cada_hoja_es_un_plano_con_sus_vistas_en_su_sitio(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    hechos = _planos(falso)
    assert sorted(hechos) == ["A-101", "A-201", "A-501", "A-601"]
    a101 = hechos["A-101"]
    assert a101["name"] == "Plantas"
    # Tamaño en milímetros (P18) y el Plano Maestro de su tamaño ISO.
    assert (a101["ajustes"]["horizontalSize"], a101["ajustes"]["verticalSize"]) == (841.0, 594.0)
    nav = falso.muros.navegador
    assert nav.items[a101["maestro"]]["name"] == "A1 Horizontal"
    assert nav.items[hechos["A-501"]["maestro"]]["name"] == "A3 Horizontal"
    # Dentro de Revit/Arquitectura/Plantas.
    padre = nav.items[a101["parent"]]
    assert padre["name"] == "Plantas" and nav.items[padre["parent"]]["name"] == "Arquitectura"
    assert nav.items[nav.items[padre["parent"]]["parent"]]["name"] == planos.SUBCONJUNTO
    # Datos del cajetín: solo los campos que se llaman igual que un parámetro de la hoja.
    assert [c["customSchemeName"] for c in a101["datos_cajetin"].values()] == ["Aprobado por"]
    dibujos = _dibujos(falso, a101)
    assert len(dibujos) == 3            # sus 2 vistas y su tabla de revisiones
    hoja = prep.paquete.archivos["sheets.json"]["sheets"][0]
    vp = hoja["viewports"][0]
    d = next(e["datos"] for e in dibujos if e["datos"]["name"] == vp["title"])
    o = vp["outline"]
    assert d["clipPolygon"][0] == {"x": o["min"]["x"], "y": o["min"]["y"]}
    assert d["pos"] == pytest.approx(vp["viewOrigin"])            # el origen de la vista cae donde en Revit
    assert d["drawingScale"] == 100
    creados = [it for it in items if it["status"] == "created"]
    assert len(creados) == 4 + 8 + 3 + 2      # planos, vistas colocadas, las 3 tablas de A-601 y 2 de revisiones
    assert [it for it in items if it["status"] == "skipped"] == []
    # La leyenda sin origen va sin recorte y con aviso.
    leyenda = next(e["datos"] for e in _dibujos(falso, hechos["A-601"]) if not e["datos"]["name"].startswith("Tabla - "))
    assert "clipPolygon" not in leyenda
    assert any("sin recorte" in (it.get("hint") or "") for it in items)


def test_reimportar_no_duplica_ni_toca_lo_que_no_cambio(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = {k: len(_dibujos(falso, p)) for k, p in _planos(falso).items()}
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert {it["status"] for it in items} == {"unchanged"}
    assert {k: len(_dibujos(falso, p)) for k, p in _planos(falso).items()} == antes
    assert len(_planos(falso)) == 4
    subconjuntos = [i for i in falso.muros.navegador.items.values() if i["type"] == "SubSetItem" and i["name"] == "Revit"]
    assert len(subconjuntos) == 1


def test_si_se_mueve_una_vista_se_recoloca_y_si_cambia_el_nombre_se_ajusta(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    doc = json.loads((paquete / "sheets.json").read_text(encoding="utf-8"))
    hoja = doc["sheets"][0]
    hoja["name"] = "Plantas generales"
    vp = hoja["viewports"][0]
    for p in (vp["center"], vp["outline"]["min"], vp["outline"]["max"], vp["viewOrigin"]):
        p["x"] = round(p["x"] + 0.05, 6)
    (paquete / "sheets.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    actualizados = sorted(it["revitUniqueId"] for it in items if it["status"] == "updated")
    assert actualizados == sorted([hoja["uniqueId"], vp["uniqueId"]])
    a101 = _planos(falso)["A-101"]
    assert a101["name"] == "Plantas generales"
    dibujos = _dibujos(falso, a101)
    assert len(dibujos) == 3            # sus 2 vistas y su tabla de revisiones
    movido = next(e["datos"] for e in dibujos if e["datos"]["name"] == vp["title"])
    assert movido["pos"] == pytest.approx(vp["viewOrigin"])


def test_si_se_borra_el_plano_en_archicad_se_vuelve_a_crear(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    nav = falso.muros.navegador
    a101 = _planos(falso)["A-101"]
    nav.items.pop(a101["guid"])
    nav.planos.pop(a101["db"])
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert "A-101" in _planos(falso)
    assert len(_dibujos(falso, _planos(falso)["A-101"])) == 3


def test_el_maestro_se_elige_por_tamano_y_orientacion():
    maestros = [{"name": n} for n in ("A1 Horizontal", "A2 Horizontal", "A3 Horizontal", "A4 Vertical")]
    assert planos.elegir_maestro(maestros, 841, 594) == (maestros[0], None)
    assert planos.elegir_maestro(maestros, 210, 297) == (maestros[3], None)
    m, aviso = planos.elegir_maestro(maestros, 297, 210)
    assert m is maestros[3] and "A4 horizontal" in aviso
    m, aviso = planos.elegir_maestro(maestros, 900, 600)
    assert m is maestros[0] and "900 × 600" in aviso
    assert planos.elegir_maestro([], 841, 594)[0] is None


def test_el_dibujo_lleva_el_recorte_en_el_plano_y_la_posicion_del_origen():
    d = planos.DibujoPlan({"uniqueId": "x", "viewUniqueId": "v", "outline": {"min": {"x": 0.1, "y": 0.1}, "max": {"x": 0.26, "y": 0.23}},
                           "viewOrigin": {"x": 0.11, "y": 0.11}, "title": "Planta baja"}, {"scale": 100, "name": "Planta baja"})
    datos = d.datos("AAAAAAAA-0000-0000-0000-000000000000", "BBBBBBBB-0000-0000-0000-000000000000")
    # P18c: el origen de la vista cae en position − mín(recorte).
    assert datos["position"] == {"x": 0.21, "y": 0.21}
    assert datos["clipPolygon"][2] == {"x": 0.26, "y": 0.23}
    assert d.esperado == {"x": 0.11, "y": 0.11}


def test_si_un_dibujo_no_queda_en_su_sitio_se_rehace_sin_duplicarlo(paquete, monkeypatch):
    falso = ArchicadFalso()
    # La primera vez Archicad no lo mueve (como si SetDetailsOfElements no tocara pos).
    atiende = falso.muros.atiende

    def sin_mover(comando, parametros=None):
        if comando == "SetDetailsOfElements":
            parametros = {"elementsWithDetails": [
                {**e, "details": {**e["details"], "typeSpecificDetails": {
                    k: v for k, v in e["details"].get("typeSpecificDetails", {}).items() if k != "pos"}}}
                for e in parametros["elementsWithDetails"]]}
        return atiende(comando, parametros)

    monkeypatch.setattr(falso.muros, "atiende", sin_mover)
    _prep, items = _importar(falso, paquete)
    assert any("Quedó con el origen" in it["message"] for it in items if it["status"] == "error")
    monkeypatch.setattr(falso.muros, "atiende", atiende)
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert len(_dibujos(falso, _planos(falso)["A-101"])) == 3
