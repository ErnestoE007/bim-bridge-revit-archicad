"""Terreno: sólidos topográficos de Revit como mallas de Archicad, con z relativas al piso (P14) y los puntos de
cota como líneas de nivel de un punto. Comprobación: cada punto de Revit releído a ±5 mm."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, terreno
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = terreno.ETIQUETA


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


def test_el_terreno_va_como_malla_con_sus_cotas(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert [it["status"] for it in items] == ["created"]
    assert items[0]["command"] == "CreateMeshes"
    assert prep.plan_terreno.describir() == ["Crear 1 malla de terreno con 9 puntos de cota"]
    (guid, malla), = falso.muros.mallas.items()
    capas = {h["index"]: h["name"] for h in falso.attrs["Layer"]}
    assert capas[malla["capa"]] == "Terreno"
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    topo = modelo["elements"]["topography"][0]
    cota = falso.muros._cota_piso(malla["piso"])
    enviados = [*malla["datos"]["polygonCoordinates"], *(s["coordinates"][0] for s in malla["datos"]["sublines"])]
    assert [cota + q["z"] for q in enviados] == pytest.approx([q["z"] for q in [*topo["boundary"], *topo["points"]]])
    # Fondo: la cota más baja de la superficie (−0,50) menos el espesor (1,00).
    assert falso.muros.fondo_malla(guid) == pytest.approx(-1.5)
    assert "cotas de -0.50 a 0.80 m, espesor 1.00 m" in items[0]["message"]


def test_va_al_piso_de_su_superficie_con_aviso(caso_patron):
    plan = terreno.planificar(caso_patron.model, cargar_configuracion())
    (p,) = plan.terrenos
    assert p.nivel["name"] == "Planta baja"
    assert any("«Sótano»" in a and "«Planta baja»" in a for a in p.avisos)


def test_reimportar_no_duplica(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    prep, items = _importar(falso, paquete)
    assert len(falso.muros.mallas) == 1
    assert prep.plan_terreno.describir() == ["1 ya coinciden"]
    assert [it["status"] for it in items] == ["unchanged"]


def test_si_cambia_en_revit_se_reemplaza(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    viejo = next(iter(falso.muros.mallas))
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    modelo["elements"]["topography"][0]["points"][0]["z"] = 0.25
    (paquete / "model.json").write_text(json.dumps(modelo), encoding="utf-8")
    _prep, items = _importar(falso, paquete)
    assert [it["status"] for it in items] == ["updated"]
    assert list(falso.muros.mallas) != [viejo] and len(falso.muros.mallas) == 1


def test_detecta_cotas_desviadas(paquete):
    falso = ArchicadFalso()
    falso.muros.desfase_malla = 0.01
    _prep, items = _importar(falso, paquete)
    assert any(it["status"] == "error" and "10 mm" in it["message"] for it in items)


def test_cinco_milimetros_se_aceptan(paquete):
    falso = ArchicadFalso()
    falso.muros.desfase_malla = 0.004
    _prep, items = _importar(falso, paquete)
    assert [it["status"] for it in items] == ["created"]


def test_payload_relativo_al_piso(caso_patron):
    (p,) = terreno.planificar(caso_patron.model, cargar_configuracion()).terrenos
    datos = terreno.payload_malla(p, 1, 3.2)
    assert datos["level"] == 0.0
    assert datos["polygonCoordinates"][0] == {"x": -10.0, "y": -10.0, "z": pytest.approx(-3.7)}
    assert datos["skirtLevel"] == pytest.approx(3.2 + 1.5)
    assert all(len(s["coordinates"]) == 1 for s in datos["sublines"])


def test_superficie_antigua_sin_espesor_y_contorno_corto(caso_patron):
    modelo = json.loads(json.dumps(caso_patron.model))
    t = modelo["elements"]["topography"][0]
    antiguo = {**t, "uniqueId": "antiguo", "category": "OST_Topography"}
    antiguo.pop("thickness")
    corto = {**t, "uniqueId": "corto", "boundary": t["boundary"][:2]}
    modelo["elements"]["topography"] = [antiguo, corto]
    plan = terreno.planificar(modelo, cargar_configuracion())
    assert [p.espesor for p in plan.terrenos] == [1.0]
    assert any("no tiene espesor" in a for a in plan.terrenos[0].avisos)
    assert [m for _u, _n, m in plan.omitidos] == ["Su contorno tiene menos de 3 puntos."]


def test_contorno_con_punto_de_cierre_repetido(caso_patron):
    modelo = json.loads(json.dumps(caso_patron.model))
    t = modelo["elements"]["topography"][0]
    t["boundary"].append(dict(t["boundary"][0]))
    (p,) = terreno.planificar(modelo, cargar_configuracion()).terrenos
    assert len(p.elemento["boundary"]) == 4
