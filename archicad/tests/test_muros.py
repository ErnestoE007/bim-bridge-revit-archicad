"""Fase 5 · Muros: cara exterior, pisos, estructura, comprobación y reimportación."""
import math
import shutil

import pytest

from bimbridge_ac import importacion, muros
from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.estado_mapeo import EstadoMapeo
from test_paleta import ArchicadFalso

LADRILLO = {"layers": [
    {"function": "Finish1", "thickness": 0.015, "isCore": False},
    {"function": "Structure", "thickness": 0.15, "isCore": True},
    {"function": "Insulation", "thickness": 0.07, "isCore": False},
    {"function": "Membrane", "thickness": 0.0, "isCore": False},
    {"function": "Finish2", "thickness": 0.015, "isCore": False},
]}


def _muro(linea, ancho=0.25):
    return {"locationLine": linea, "width": ancho}


@pytest.mark.parametrize("linea, esperado", [
    ("WallCenterline", 0.125), ("FinishFaceExterior", 0.0), ("FinishFaceInterior", 0.25),
    ("CoreFaceExterior", 0.015), ("CoreFaceInterior", 0.165), ("CoreCenterline", 0.09),
])
def test_las_seis_lineas_de_ubicacion(linea, esperado):
    desfase, aviso = muros.desfase_exterior(_muro(linea), LADRILLO)
    assert desfase == pytest.approx(esperado) and aviso is None


def test_linea_de_nucleo_sin_capas_avisa():
    desfase, aviso = muros.desfase_exterior(_muro("CoreFaceInterior"), None)
    assert desfase == pytest.approx(0.25) and "núcleo" in aviso


def _l(a, b):
    return {"type": "line", "start": {"x": a[0], "y": a[1]}, "end": {"x": b[0], "y": b[1]}}


def test_recta_con_el_exterior_a_la_derecha():
    # Exterior al sur: recorrida de oeste a este, la derecha es el sur.
    l = muros.linea_exterior(_l((0, 0), (12, 0)), 0.125, {"x": 0, "y": -1})
    assert l.beg == pytest.approx((0, -0.125)) and l.end == pytest.approx((12, -0.125)) and not l.es_arco
    # El mismo muro con el exterior al norte se recorre al revés.
    l = muros.linea_exterior(_l((0, 0), (12, 0)), 0.125, {"x": 0, "y": 1})
    assert l.beg == pytest.approx((12, 0.125)) and l.end == pytest.approx((0, 0.125))
    assert l.distancia_hacia_dentro((5, 0.0)) == pytest.approx(0.125)


def _arco(a0, a1, c=(6, 8), r=3.0):
    return {"type": "arc", "start": {"x": c[0] + r * math.cos(a0), "y": c[1] + r * math.sin(a0)},
            "end": {"x": c[0] + r * math.cos(a1), "y": c[1] + r * math.sin(a1)},
            "center": {"x": c[0], "y": c[1]}, "radius": r, "arcAngle": a1 - a0}


def test_curvo_antihorario_con_el_exterior_hacia_fuera():
    l = muros.linea_exterior(_arco(0, math.pi / 2), 0.125, {"x": 0, "y": 1})
    assert l.radio == pytest.approx(3.125) and l.angulo == pytest.approx(math.pi / 2)
    assert l.beg == pytest.approx((9.125, 8)) and l.end == pytest.approx((6, 11.125))


def test_curvo_horario_se_recorre_antihorario_si_el_exterior_mira_fuera():
    l = muros.linea_exterior(_arco(math.pi, math.pi / 2), 0.125, {"x": 0, "y": 1})
    assert l.angulo == pytest.approx(math.pi / 2) and l.beg == pytest.approx((6, 11.125)) and l.end == pytest.approx((2.875, 8))


def test_curvo_con_el_exterior_hacia_el_centro():
    l = muros.linea_exterior(_arco(0, math.pi / 2), 0.125, {"x": 0, "y": -1})
    assert l.radio == pytest.approx(2.875) and l.angulo == pytest.approx(-math.pi / 2)
    assert l.beg == pytest.approx((6, 10.875)) and l.distancia_hacia_dentro((6, 11.0)) == pytest.approx(0.125)


@pytest.mark.parametrize("angulo", [math.pi / 2, -math.pi / 2, 4.0, -4.0])
def test_centro_y_radio_desde_archicad(angulo):
    c, r = (6.0, 8.0), 3.0
    beg = (c[0] + r, c[1])
    end = (c[0] + r * math.cos(angulo), c[1] + r * math.sin(angulo))
    l = muros.linea_desde_archicad(beg, end, angulo)
    assert l.centro == pytest.approx(c) and l.radio == pytest.approx(r)


def test_piso_por_nombre_y_nivel_que_no_es_planta():
    pisos = [muros.Piso(-1, "Sótano", -3.0), muros.Piso(0, "Planta baja", 0.0), muros.Piso(1, "Planta 1", 3.2)]
    piso, desfase = muros.piso_para({"name": "planta 1", "elevation": 3.2, "isBuildingStory": True}, 0.3, pisos)
    assert piso.indice == 1 and desfase == pytest.approx(0.3)
    piso, desfase = muros.piso_para({"name": "Referencia", "elevation": 1.5, "isBuildingStory": False}, 0.0, pisos)
    assert piso.indice == 0 and desfase == pytest.approx(1.5)


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == "Muros"], informe


def test_caso_patron_entero(paquete):
    falso = ArchicadFalso()
    prep, items, informe = _importar(falso, paquete)
    assert [it for it in items if it["status"] == "error"] == []
    assert sum(1 for it in items if it["status"] == "created") == 12
    # Formas: muro cortina, losa con pendiente, cubierta por extrusión, barandilla, 5 muebles y la jardinera in situ.
    assert len(falso.muros.muros) == 11 and len(falso.muros.formas) == 15
    assert "El apilado «Zócalo hormigón + ladrillo · 0000102d» se parte en 2 muros, uno por miembro" in prep.plan_muros.describir()
    # Los de Planta baja con restricción superior quedan enlazados a Planta 1; el unido a cubierta, con altura fija.
    enlazados = [m for m in falso.muros.muros.values() if m["arriba"] == 1]
    assert len(enlazados) == 8
    unido = next(it for it in items if "2.85" in it["message"])
    assert "altura fija" in unido["hint"]
    assert informe.diferencias == []


def test_segunda_importacion_no_duplica_y_un_cambio_actualiza(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    _prep, items, _ = _importar(falso, paquete)
    assert {it["status"] for it in items} == {"unchanged"} and len(falso.muros.muros) == 11

    # En Revit se alarga el muro sur: la tercera importación lo modifica, sin crear otro.
    import json
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    sur = modelo["elements"]["walls"][0]
    sur["locationCurve"]["end"]["x"] = 13.0
    (paquete / "model.json").write_text(json.dumps(modelo, ensure_ascii=False), encoding="utf-8")
    manifiesto = json.loads((paquete / "manifest.json").read_text(encoding="utf-8"))
    import hashlib
    for entrada in manifiesto.get("contents", []):
        if entrada["path"] == "model.json":
            entrada["sha256"] = hashlib.sha256((paquete / "model.json").read_bytes()).hexdigest()
    (paquete / "manifest.json").write_text(json.dumps(manifiesto, ensure_ascii=False), encoding="utf-8")
    _prep, items, _ = _importar(falso, paquete)
    actualizados = [it for it in items if it["status"] == "updated"]
    assert len(actualizados) == 1 and len(falso.muros.muros) == 11
    assert "ModifyWalls" in falso.enviados


def test_muro_borrado_a_mano_en_archicad_se_vuelve_a_crear(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    falso.muros.muros.pop(next(iter(falso.muros.muros)))
    _prep, items, _ = _importar(falso, paquete)
    assert sum(1 for it in items if it["status"] == "created") == 1 and len(falso.muros.muros) == 11


def test_lado_exterior_invertido_es_un_error(paquete):
    falso = ArchicadFalso()
    falso.muros.invertir_lado = True
    _prep, items, _ = _importar(falso, paquete)
    errores = [it for it in items if it["status"] == "error"]
    assert errores and all("invertido" in it["message"] for it in errores)


def test_capas_al_reves_es_un_error():
    linea = muros.Linea((0, 0), (10, 0))
    capas = [0.015, 0.15, 0.07, 0.015]

    def franja(a, b):
        return {"coordinates": [{"x": 0, "y": a}, {"x": 10, "y": a}, {"x": 10, "y": b}, {"x": 0, "y": b}]}

    bien, hecho = [], 0.0
    for g in capas:
        bien.append(franja(hecho, hecho + g))
        hecho += g
    assert muros.revisar_lado(linea, 0.25, bien, capas) == []
    al_reves, hecho = [], 0.0
    for g in reversed(capas):
        al_reves.append(franja(hecho, hecho + g))
        hecho += g
    assert "al revés" in muros.revisar_lado(linea, 0.25, al_reves, capas)[0]


def test_favorito_mapeado_se_usa_si_existe(caso_patron):
    config = cargar_configuracion()
    modelo = caso_patron.model
    plan = muros.planificar(modelo, config, ["Muro ladrillo 25"], {})
    ladrillo = [m for m in plan.muros if m.elemento["typeName"] == "Ladrillo 25"]
    assert ladrillo and all(m.estructura.tipo == "favorito" for m in ladrillo)
    plan = muros.planificar(modelo, config, [], {modelo["types"][0]["uniqueId"]: "Ladrillo 25"})
    assert any("«Muro ladrillo 25» no existe en Archicad" in a for a in plan.avisos)


def test_favorito_con_otro_espesor_se_avisa(paquete):
    falso = ArchicadFalso()
    falso.muros.favoritos = {"Muro ladrillo 25": 0.30, "Tabique 10": 0.10}
    _prep, items, _ = _importar(falso, paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert any("300 mm (el favorito)" in e for e in errores)
    resultado = [m for m in falso.muros.muros.values() if m["capas"] == [0.10]]
    assert len(resultado) == 2


def test_estado_es_de_otro_proyecto_de_revit(tmp_path):
    ruta = tmp_path / "e.json"
    EstadoMapeo("doc-a").guardar(ruta)
    with pytest.raises(ValueError):
        EstadoMapeo.cargar(ruta, "doc-b")


def test_si_no_se_puede_releer_los_muros_quedan_anotados_y_no_se_duplican(paquete):
    falso = ArchicadFalso()
    original = falso.muros._GetDetailsOfElements
    falso.muros._GetDetailsOfElements = lambda _p: {"detailsOfElements": [{"type": "Wall"}]}  # respuesta rota
    _prep, items, _ = _importar(falso, paquete)
    errores = [it for it in items if it["status"] == "error"]
    assert len(errores) == 12 and all("No se pudo releer" in it["message"] for it in errores)
    assert len(falso.muros.muros) == 11

    falso.muros._GetDetailsOfElements = original
    _prep, items, _ = _importar(falso, paquete)
    assert len(falso.muros.muros) == 11 and not [it for it in items if it["status"] in ("error", "created")]


def test_longitud_distinta_es_error_y_el_informe_cumple_el_contrato(paquete, tmp_path):
    falso = ArchicadFalso()
    falso.muros.alargar = 0.5
    _prep, items, informe = _importar(falso, paquete)
    assert any("La longitud difiere" in it["message"] for it in items if it["status"] == "error")
    assert {d["quantity"] for d in informe.diferencias} == {"length", "area"}
    informe.guardar(tmp_path)  # valida report.json contra el esquema


def _reescribir(paquete, cambiar):
    import hashlib
    import json
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    cambiar(modelo)
    (paquete / "model.json").write_text(json.dumps(modelo, ensure_ascii=False), encoding="utf-8")
    manifiesto = json.loads((paquete / "manifest.json").read_text(encoding="utf-8"))
    for entrada in manifiesto.get("contents", []):
        if entrada["path"] == "model.json":
            entrada["sha256"] = hashlib.sha256((paquete / "model.json").read_bytes()).hexdigest()
    (paquete / "manifest.json").write_text(json.dumps(manifiesto, ensure_ascii=False), encoding="utf-8")


def test_curvo_con_exterior_concavo_usa_el_compuesto_invertido(paquete):
    # Como en el Caso Patrón real (17-oct-2026): arco antihorario de Revit con el exterior hacia el centro.
    # Archicad no guarda arcos horarios, así que se dibuja desde la otra cara con las capas al revés.
    def concavo(modelo):
        curvo = next(w for w in modelo["elements"]["walls"]
                     if w["locationCurve"]["type"] == "arc" and w["locationCurve"]["arcAngle"] > 0)
        curvo["orientation"] = {"x": -0.707107, "y": -0.707107}
    _reescribir(paquete, concavo)
    falso = ArchicadFalso()
    prep, items, _ = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert all(m["angulo"] >= 0 for m in falso.muros.muros.values())
    assert any(h["name"] == "Ladrillo 25 (invertido)" for h in falso.attrs["Composite"])
    assert any("Ladrillo 25 (invertido)" in it["message"] for it in items)
    # La segunda vez no cambia nada.
    _prep, items, _ = _importar(falso, paquete)
    assert {it["status"] for it in items} == {"unchanged"}


def test_los_lotes_grandes_se_parten_en_trozos():
    """Casa Larrea: 84 Formas en una sola llamada CreateMorphs tardaron 150 s (la paleta espera 120 s)."""
    from bimbridge_ac.muros import trozos
    mallas = [{"vertices": [0] * 15_000, "polygons": [0] * 15_000} for _ in range(5)]
    assert [len(t) for t in trozos(mallas)] == [1, 1, 1, 1, 1]
    pequenas = [{"vertices": [0] * 10, "polygons": [0] * 10} for _ in range(450)]
    assert [len(t) for t in trozos(pequenas)] == [200, 200, 50]
    assert list(trozos([])) == []
    morphs = [{"floorIndex": 0, "body": {"vertices": [0] * 15_000, "polygons": [0] * 15_000}} for _ in range(3)]
    assert [len(t) for t in trozos(morphs)] == [1, 1, 1]
