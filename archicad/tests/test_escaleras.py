"""Fase 9 · Escaleras y barandillas: un tramo recto → escalera recta de Archicad por su borde izquierdo (P10),
descanso → losa, barandilla → Forma; contrahuellas, línea de paso y altura releídas por propiedades."""
import copy
import json
import shutil

import pytest

from bimbridge_ac import escaleras, importacion
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = escaleras.ETIQUETA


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


def test_la_linea_base_es_el_borde_izquierdo_al_subir(caso_patron):
    plan = escaleras.planificar(caso_patron.model, cargar_configuracion())
    recta = plan.tramos[0]
    assert recta.borde_izquierdo == ((19.5, 0.5), (19.5, pytest.approx(4.98)))
    assert recta.huella_en_planta == pytest.approx((19.5, 20.5, 0.5, 4.98))
    bajada = plan.tramos[2]          # segundo tramo de la U: va hacia −y, su izquierda es +x
    assert bajada.borde_izquierdo[0] == pytest.approx((25.0, 2.74))
    assert bajada.huella_en_planta == pytest.approx((24.0, 25.0, 0.5, 2.74))


def test_caso_patron_sin_errores(paquete, caso_patron):
    falso = ArchicadFalso()
    _prep, items, _ = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    # recta + 2 tramos de la U + descanso + barandilla
    assert sum(1 for it in items if it["status"] == "created") == 5
    sim = falso.muros
    assert len(sim.escaleras) == 3
    datos = sorted((x["datos"] for x in sim.escaleras.values()), key=lambda d: d["zCoordinate"])
    recta, u1, u2 = datos
    assert (recta["zCoordinate"], recta["stepNum"], recta["totalHeight"]) == (-3.0, 17, 3.0)
    assert recta["treadDepth"] == pytest.approx(0.28) and recta["flightWidth"] == 1.0
    assert (u1["stepNum"], u2["stepNum"], u2["zCoordinate"]) == (9, 9, 1.6)
    descanso = next(x["datos"] for x in sim.losas.values() if x["datos"]["level"] == pytest.approx(1.6))
    assert descanso["referencePlaneLocation"] == "Top"
    barandilla = next(it for it in items if it["name"].startswith("Barandilla"))
    assert barandilla["command"] == "CreateMorphs"


def test_detecta_contrahuellas_distintas(paquete):
    falso = ArchicadFalso()
    original = falso.muros._CreateStairs

    def una_mas(p):
        p = copy.deepcopy(p)
        for d in p["stairsData"]:
            d["stepNum"] += 1
        return original(p)

    falso.muros._CreateStairs = una_mas
    _prep, items, _ = _importar(falso, paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert "Tiene 18 contrahuellas y en Revit 17." in errores


def test_detecta_el_tramo_del_otro_lado(paquete):
    falso = ArchicadFalso()
    original = falso.muros._CreateStairs

    def al_reves(p):
        p = copy.deepcopy(p)
        for d in p["stairsData"]:
            d["baseLinePoints"].reverse()
        return original(p)

    falso.muros._CreateStairs = al_reves
    _prep, items, _ = _importar(falso, paquete)
    assert any("x mínima" in it["message"] or "y mínima" in it["message"] for it in items if it["status"] == "error")


def test_reimportar_no_duplica_y_un_cambio_recrea(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = set(falso.muros.escaleras)
    _prep, items, _ = _importar(falso, paquete)
    assert set(falso.muros.escaleras) == antes
    assert {it["status"] for it in items} == {"unchanged"}

    modelo = paquete / "model.json"
    doc = json.loads(modelo.read_text(encoding="utf-8"))
    doc["elements"]["stairs"][0]["runs"][0]["width"] = 1.2
    modelo.write_text(json.dumps(doc), encoding="utf-8")
    _prep, items, _ = _importar(falso, paquete)
    assert [it["status"] for it in items].count("updated") == 1
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert len(falso.muros.escaleras) == 3


def test_tramo_no_recto_va_como_forma_o_se_omite(caso_patron):
    modelo = copy.deepcopy(caso_patron.model)
    e = modelo["elements"]["stairs"][0]
    e["runs"][0]["path"].insert(1, {"x": 20.5, "y": 2.0})
    plan = escaleras.planificar(modelo, cargar_configuracion())
    assert plan.omitidos[0][2].startswith("El tramo 1 no es recto.")
    modelo["geometries"]["escalera"] = modelo["geometries"]["barandilla_900"]
    e["geometryKey"] = "escalera"
    plan = escaleras.planificar(modelo, cargar_configuracion())
    assert any(f.elemento is e for f in plan.formas) and any("Va como Forma" in a for a in plan.avisos)


def test_si_archicad_cambia_la_huella_la_escalera_va_como_forma(paquete):
    """P10b: Archicad calcula la huella con sus reglas. La U (contrahuella 17,8 cm) no cuadra y cae a Forma con el
    cuerpo de respaldo; la recta (contrahuella 17,6 cm → 28 cm) se queda nativa. La segunda vez va directa a Forma."""
    modelo = paquete / "model.json"
    doc = json.loads(modelo.read_text(encoding="utf-8"))
    u = doc["elements"]["stairs"][1]
    doc["geometries"]["escalera-u"] = doc["geometries"]["barandilla_900"]
    u["geometryKey"] = "escalera-u"
    modelo.write_text(json.dumps(doc), encoding="utf-8")
    falso = ArchicadFalso()
    falso.muros.huella_forzada = lambda contrahuella: round(0.633 - 2 * contrahuella, 4)

    _prep, items, _ = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    forma = next(it for it in items if it["revitUniqueId"] == u["uniqueId"])
    assert forma["status"] == "created" and forma["command"] == "CreateMorphs"
    assert "Archicad no deja fijar la huella" in forma["hint"]
    assert len(falso.muros.escaleras) == 1                 # solo la recta
    assert not any(x["datos"]["level"] == pytest.approx(1.6) for x in falso.muros.losas.values())

    _prep, items, _ = _importar(falso, paquete)
    assert {it["status"] for it in items} == {"unchanged"}
    assert len(falso.muros.escaleras) == 1


def test_la_preparacion_lo_describe(paquete):
    prep = importacion.preparar(ArchicadFalso(), paquete)
    seccion = next(s for s in prep.secciones if s.titulo == ETIQUETA)
    assert seccion.lineas == ["Crear 3 tramos de escalera", "Crear 1 descanso como losa", "Crear 1 barandilla como Forma"]
    assert "2 escaleras · 1 barandillas" in prep.resumen_manifiesto["Contenido"]


def test_valores_de_propiedades_con_coma():
    assert escaleras._numero("4,48") == 4.48 and escaleras._numero("17") == 17 and escaleras._numero("3,00 m") == 3.0
    assert escaleras._numero("—") is None
