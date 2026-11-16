"""Fase 11 · Mobiliario y familias: objeto de la biblioteca si hay mapeo y existe (P12), si no Forma con el cuerpo
exacto de Revit; el objeto se mide y se mueve hasta que su caja coincide con la del cuerpo."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, mobiliario
from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.muros import caja_malla
from test_paleta import ArchicadFalso

ETIQUETA = mobiliario.ETIQUETA


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _config(*mapeos):
    config = cargar_configuracion()
    config.family_to_gdl = {"schemaVersion": "4.0.0", "mappings": list(mapeos)}
    return config


def _importar(falso, paquete, config=None):
    prep = importacion.preparar(falso, paquete, config=config or _config(), carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA]


def _modelo(paquete):
    return json.loads((paquete / "model.json").read_text(encoding="utf-8"))


def test_sin_mapeo_todo_va_como_forma_exacta(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sum(1 for it in items if it["status"] == "created") == 6      # 5 muebles y la jardinera in situ
    assert prep.plan_mobiliario.describir() == ["Crear 6 como Forma con su cuerpo exacto"]
    modelo = _modelo(paquete)
    cajas = sorted(caja_malla(g) for k, g in modelo["geometries"].items() if k.startswith(("familia_", "in_situ")))
    creadas = sorted(caja_malla({"vertices": [{"x": x, "y": y, "z": z} for x, y, z in f["vertices"]]})
                     for f in falso.muros.formas.values() if f["capa"] in _indices(falso, "Mobiliario", "Sanitarios",
                                                                                  "Modelos genéricos"))
    assert len(creadas) == len(cajas) and all(a == pytest.approx(b) for a, b in zip(creadas, cajas))
    assert all(it["command"] == "CreateMorphs" for it in items)


def _indices(falso, *nombres):
    return {h["index"] for h in falso.attrs["Layer"] if h["name"] in nombres}


def test_con_mapeo_va_como_objeto_y_queda_donde_el_cuerpo(paquete):
    """«Sofá 01» tiene el origen en una esquina y está girado 45°: se mide y se mueve hasta coincidir."""
    falso = ArchicadFalso()
    config = _config({"category": "OST_Furniture", "familyName": "Sofá 3 plazas", "libraryPartName": "Sofá 01"},
                     {"category": "OST_Furniture", "familyName": "Silla oficina", "libraryPartName": "Silla 01"})
    prep, items = _importar(falso, paquete, config)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert prep.plan_mobiliario.describir() == ["Crear 2 como objeto de la biblioteca y 4 como Forma con su cuerpo exacto"]
    sofa = next(o for o in falso.muros.objetos.values() if o["parte"] == "Sofá 01")
    assert (sofa["A"], sofa["B"], sofa["ZZYZX"]) == (2.1, 0.9, 0.8)       # medidas de Revit en A, B y ZZYZX
    caja = falso.muros.caja_objeto(next(g for g, o in falso.muros.objetos.items() if o is sofa))
    esperada = caja_malla(_modelo(paquete)["geometries"]["familia_sofa"])
    leida = (caja["xMin"], caja["xMax"], caja["yMin"], caja["yMax"], caja["zMin"], caja["zMax"])
    assert leida == pytest.approx(esperada, abs=1e-6)
    item = next(it for it in items if it["name"].startswith("Sofá"))
    assert item["command"] == "CreateObjects" and "Objeto «Sofá 01»" in item["message"]


def test_objeto_que_no_adopta_las_medidas_avisa(paquete):
    """La mesa de comedor fija su fondo y su alto (P12): queda centrada, pero el tamaño no cuadra y se avisa."""
    falso = ArchicadFalso()
    config = _config({"category": "OST_Furniture", "familyName": "Mesa rectangular",
                      "libraryPartName": "Mesa Comedor Rectangular"})
    _prep, items = _importar(falso, paquete, config)
    mesa = next(it for it in items if it["name"].startswith("Mesa"))
    assert mesa["status"] == "created"
    assert "ocupa 1.60 × 1.80 × 0.85 m y en Revit 1.60 × 0.80 × 0.75 m" in mesa["hint"]


def test_objeto_que_no_esta_en_la_biblioteca_va_como_forma(paquete):
    falso = ArchicadFalso()
    config = _config({"category": "OST_Furniture", "familyName": "Mesa rectangular", "libraryPartName": "Mesa Rectangular 29"})
    prep, items = _importar(falso, paquete, config)
    assert any("«Mesa Rectangular 29» del mapeo no está en la biblioteca" in a for a in prep.plan_mobiliario.avisos)
    assert all(it["command"] == "CreateMorphs" for it in items) and not falso.muros.objetos


def test_objeto_que_archicad_no_coloca_es_error(paquete):
    falso = ArchicadFalso()
    config = _config({"category": "OST_PlumbingFixtures", "familyName": "Inodoro", "libraryPartName": "CompleteToiletMacro"})
    _prep, items = _importar(falso, paquete, config)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert errores == ["CreateObjects: Failed to create new Object"]


def test_reimportar_no_duplica_y_un_cambio_recrea(paquete):
    falso = ArchicadFalso()
    config = _config({"category": "OST_Furniture", "familyName": "Silla oficina", "libraryPartName": "Silla 01"})
    _importar(falso, paquete, config)
    antes = (len(falso.muros.objetos), len(falso.muros.formas))
    prep, items = _importar(falso, paquete, config)
    assert (len(falso.muros.objetos), len(falso.muros.formas)) == antes
    assert prep.plan_mobiliario.describir() == ["6 ya coinciden"]
    # Quitar el mapeo de la silla: se borra el objeto y llega como Forma.
    prep, _items = _importar(falso, paquete, _config())
    assert prep.plan_mobiliario.describir() == ["Actualizar 1 como Forma con su cuerpo exacto", "5 ya coinciden"]
    assert not falso.muros.objetos


def test_forma_que_no_cuadra_es_error():
    malla = {"vertices": [{"x": 0, "y": 0, "z": 0}, {"x": 1, "y": 1, "z": 1}], "faces": []}
    p = mobiliario.FormaPlan({"uniqueId": "x"}, "x", malla, {}, "Mobiliario", "crear")
    fallos, _ = mobiliario.revisar(p, (0, 1, 0, 1, 0, 1.05))
    assert fallos == ["La caja de la Forma se desvía 50 mm de la de Revit."]


def test_la_preparacion_lo_describe(caso_patron):
    plan = mobiliario.planificar(caso_patron.model, _config(), set())
    assert plan.describir() == ["Crear 6 como Forma con su cuerpo exacto"]
    assert [f.capa for f in plan.formas] == ["Mobiliario"] * 4 + ["Sanitarios", "Modelos genéricos"]


def test_el_piso_sale_de_donde_esta_el_cuerpo(paquete):
    """En su Revit la mesa cuelga del Sótano con desfase: su cuerpo está en Planta baja y ahí tiene que ir."""
    doc = _modelo(paquete)
    sotano = next(n["uniqueId"] for n in doc["levels"] if n["name"] == "Sótano")
    doc["elements"]["familyInstances"][0]["levelUniqueId"] = sotano
    (paquete / "model.json").write_text(json.dumps(doc), encoding="utf-8")
    falso = ArchicadFalso()
    _prep, items = _importar(falso, paquete)
    mesa = next(it for it in items if it["name"].startswith("Mesa"))
    assert "cuelga del nivel «Sótano», pero está en «Planta baja»" in mesa["hint"]
    pisos = {f["piso"] for f in falso.muros.formas.values() if f["capa"] in _indices(falso, "Mobiliario")}
    assert pisos == {0}
