"""Fase 7 · Losas, cielos rasos y cubiertas: cotas absolutas y aleros (P8), arcos, huecos, áreas y reimportación."""
import copy
import math
import shutil

import pytest

from bimbridge_ac import importacion, losas
from bimbridge_ac.configuracion import cargar_configuracion
from simulador_muros import SimuladorMuros
from test_paleta import ArchicadFalso

ETIQUETA = losas.ETIQUETA


# --- geometría ---------------------------------------------------------------------------------

def _rect(x0, y0, x1, y1):
    return {"points": [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]}


def test_area_con_arco_y_hueco():
    exterior = losas.Bucle([(0, 0), (12, 0), (12, 8), (0, 8)], [(2, 3, math.pi / 3)])
    hueco = losas.Bucle.del_contrato(_rect(8, 5, 9, 6))
    segmento = 72 * (math.pi / 3 - math.sin(math.pi / 3))
    assert losas.area_neta([exterior, hueco]) == pytest.approx(96 + segmento - 1)
    # El arco antihorario de (12,8) a (0,8) sale hacia +y: el punto (6, 9) queda dentro.
    assert exterior.contiene((6, 9)) and not exterior.contiene((6, 10))


def test_un_arco_que_cierra_el_bucle_acaba_en_el_punto_de_cierre():
    b = losas.Bucle([(0, 0), (4, 0), (4, 3), (0, 3)], [(3, 0, -0.5)])
    _coords, arcos = b.payload()
    assert arcos == [{"begIndex": 3, "endIndex": 4, "arcAngle": -0.5}]
    # Y al releer, el punto de cierre repetido se quita y el arco vuelve a acabar en 0.
    leido = losas.Bucle.de_archicad([*_coords, _coords[0]], arcos)
    assert leido.puntos == b.puntos and leido.arcos == [(3, 0, -0.5)]


def test_bordes_desordenados_y_al_reves_cierran():
    def linea(a, b):
        return {"type": "line", "start": {"x": a[0], "y": a[1]}, "end": {"x": b[0], "y": b[1]}}
    bucle, origen, invertidos = losas.bucle_de_curvas([linea((0, 0), (4, 0)), linea((0, 3), (4, 3)),
                                                       linea((4, 0), (4, 3)), linea((0, 3), (0, 0))])
    assert bucle.puntos == [(0, 0), (4, 0), (4, 3), (0, 3)] and origen == [0, 2, 1, 3]
    assert invertidos == [False, False, True, False]
    with pytest.raises(ValueError):
        losas.bucle_de_curvas([linea((0, 0), (4, 0)), linea((4, 0), (4, 3)), linea((0, 3), (0, 1))])


def test_el_simulador_reproduce_las_cajas_medidas_en_p8():
    sim = SimuladorMuros(lambda: [{"index": 0, "level": 0.0, "name": "0"}], lambda _g: [])
    r = sim._CreateRoofs({"roofsData": [
        {"floorIndex": 0, "level": 1.0, "structureType": "Basic", "thickness": 0.25, "eavesOverhang": 0.0,
         "polygonCoordinates": [{"x": 110, "y": 0}, {"x": 114, "y": 0}, {"x": 114, "y": 3}, {"x": 110, "y": 3}],
         "levels": [{"levelHeight": 10.0, "levelAngle": math.radians(30)}]},
        {"floorIndex": 0, "level": 1.0, "structureType": "Basic", "thickness": 0.25, "angle": math.radians(15),
         "polygonCoordinates": [{"x": 120, "y": 0}, {"x": 124, "y": 0}, {"x": 124, "y": 3}, {"x": 120, "y": 3}],
         "pivotLine": {"begCoordinate": {"x": 120, "y": 0}, "endCoordinate": {"x": 124, "y": 0}}}]})
    d, e = (sim.caja_losa_o_cubierta(x["elementId"]["guid"]) for x in r["elements"])
    assert (d["zMin"], d["zMax"]) == pytest.approx((1.072, 2.155), abs=1e-3)
    assert (e["zMin"], e["zMax"], e["yMax"]) == pytest.approx((1.017, 2.063, 3.065), abs=1e-3)


# --- contra el Archicad simulado -----------------------------------------------------------------

@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA], informe


def test_caso_patron_sin_errores_y_con_las_areas_de_revit(paquete, caso_patron):
    falso = ArchicadFalso()
    _prep, items, informe = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sum(1 for it in items if it["status"] == "created") == 6  # 1 losa, 1 cielo raso y 2 cubiertas nativas; 1 losa y 1 cubierta como Forma
    assert [d for d in informe.diferencias if d["category"] == ETIQUETA] == []
    assert len(falso.muros.losas) == 4 and len(falso.muros.cubiertas) == 2   # la zapata corrida y el descanso también

    elementos = caso_patron.model["elements"]
    guid = {it["revitUniqueId"]: it["archicadGuid"] for it in items}
    p1 = falso.muros.losas[guid[elementos["floors"][0]["uniqueId"]]]["datos"]
    # Cota absoluta de la cara superior en Planta 1, y el patinillo no duplica el hueco del boceto.
    assert p1["level"] == pytest.approx(3.2) and p1["referencePlaneLocation"] == "Top" and len(p1["holes"]) == 1
    assert p1["polygonArcs"][0]["arcAngle"] > 0
    cielo = falso.muros.losas[guid[elementos["ceilings"][0]["uniqueId"]]]["datos"]
    assert cielo["level"] == pytest.approx(2.7) and cielo["referencePlaneLocation"] == "Bottom"

    cuatro, garaje = (falso.muros.cubiertas[guid[c["uniqueId"]]]["datos"] for c in elementos["roofs"][:2])
    assert cuatro["level"] == pytest.approx(9.4) and cuatro["levels"][0]["levelAngle"] == pytest.approx(math.radians(30))
    assert cuatro["eavesOverhang"] == 0.0
    # De un agua: la línea de giro es el borde sur y la cubierta sube hacia el norte (a su izquierda).
    giro = garaje["pivotLine"]
    assert (giro["begCoordinate"], giro["endCoordinate"]) == ({"x": 13.5, "y": -0.5}, {"x": 18.5, "y": -0.5})
    assert garaje["level"] == pytest.approx(3.2)


def test_la_comprobacion_detecta_una_cubierta_a_otra_altura(paquete):
    falso = ArchicadFalso()
    original = falso.muros._CreateRoofs

    def mas_alta(p):
        p = copy.deepcopy(p)
        for d in p["roofsData"]:
            d["level"] += 0.3
        return original(p)

    falso.muros._CreateRoofs = mas_alta
    _prep, items, _ = _importar(falso, paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert any("La base quedó" in e for e in errores) and any("cumbrera" in e for e in errores)


def test_la_comprobacion_detecta_un_area_distinta(paquete):
    falso = ArchicadFalso()
    original = falso.muros._CreateSlabs

    def sin_huecos(p):
        p = copy.deepcopy(p)
        for d in p["slabsData"]:
            d.pop("holes", None)
        return original(p)

    falso.muros._CreateSlabs = sin_huecos
    _prep, items, informe = _importar(falso, paquete)
    assert any("El área es" in it["message"] for it in items if it["status"] == "error")
    assert any(d["category"] == ETIQUETA and d["quantity"] == "area" for d in informe.diferencias)


def test_reimportar_no_duplica_y_un_cambio_recrea(paquete, caso_patron):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = (set(falso.muros.losas), set(falso.muros.cubiertas))
    _prep, items, _ = _importar(falso, paquete)
    assert (set(falso.muros.losas), set(falso.muros.cubiertas)) == antes
    assert {it["status"] for it in items} == {"unchanged"}

    modelo = paquete / "model.json"
    import json
    doc = json.loads(modelo.read_text(encoding="utf-8"))
    doc["elements"]["ceilings"][0]["offset"] = 2.6
    modelo.write_text(json.dumps(doc), encoding="utf-8")
    _prep, items, _ = _importar(falso, paquete)
    assert sum(1 for it in items if it["status"] == "updated") == 1
    assert len(falso.muros.losas) == 4
    assert sorted(x["datos"]["level"] for x in falso.muros.losas.values()) == pytest.approx([-0.2, 1.6, 2.6, 3.2])


def test_un_patinillo_abre_las_losas_que_atraviesa(caso_patron):
    modelo = copy.deepcopy(caso_patron.model)
    losa = modelo["elements"]["floors"][0]
    losa["outline"] = losa["outline"][:1]          # sin el hueco del boceto
    plan = losas.planificar(modelo, cargar_configuracion(), {})
    p1 = next(p for p in plan.losas if p.elemento["uniqueId"] == losa["uniqueId"])
    assert len(p1.contorno) == 2 and [h["category"] for h in p1.huecos_añadidos] == ["OST_ShaftOpening"]
    # El cielo raso de Planta baja está fuera del patinillo: no se toca.
    assert all(len(p.contorno) == 1 for p in plan.losas if p.categoria == "OST_Ceilings")


def test_cubierta_de_un_agua_dibujada_en_sentido_horario(caso_patron):
    modelo = copy.deepcopy(caso_patron.model)
    garaje = modelo["elements"]["roofs"][1]
    for b in garaje["edges"]:
        b["curve"]["start"], b["curve"]["end"] = b["curve"]["end"], b["curve"]["start"]
    garaje["edges"].reverse()
    plan = losas.planificar(modelo, cargar_configuracion(), {})
    c = next(p for p in plan.cubiertas if p.elemento["uniqueId"] == garaje["uniqueId"])
    assert c.giro == ((13.5, -0.5), (18.5, -0.5))


def test_la_preparacion_lo_describe(paquete):
    prep = importacion.preparar(ArchicadFalso(), paquete)
    seccion = next(s for s in prep.secciones if s.titulo == ETIQUETA)
    assert seccion.lineas[:3] == ["Crear 1 losa", "Crear 1 cielo raso", "Crear 2 cubiertas"]
    assert "2 losas" in prep.resumen_manifiesto["Contenido"] and "3 cubiertas" in prep.resumen_manifiesto["Contenido"]


def test_una_losa_con_partes_sueltas_son_varias_losas():
    """Casa Larrea: un acabado de piso de dos rectángulos separados y un cielo raso de cuatro partes llegaban como
    una losa con «huecos» fuera de ella, y Archicad no la creaba."""
    from bimbridge_ac.losas import Bucle, separar_islas

    def caja(x0, y0, x1, y1):
        return Bucle([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [])

    grande, hueco, suelta = caja(0, 0, 10, 10), caja(2, 2, 4, 4), caja(20, 0, 23, 3)
    islas = separar_islas([suelta, grande, hueco])
    assert islas == [[grande, hueco], [suelta]]
    assert separar_islas([grande, hueco]) == [[grande, hueco]]
