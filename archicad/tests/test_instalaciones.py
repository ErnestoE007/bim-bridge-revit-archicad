"""Tuberías y conductos: Forma con el cuerpo exacto de Revit en la capa de instalaciones (P13: la licencia de
Archicad no crea MEP nativo), con la sección y el sistema en el informe."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, instalaciones
from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.muros import caja_malla
from test_paleta import ArchicadFalso

ETIQUETA = instalaciones.ETIQUETA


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


def _capas(falso):
    return {h["index"]: h["name"] for h in falso.attrs["Layer"]}


def test_tuberias_y_conductos_van_como_forma_exacta_en_su_capa(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sum(1 for it in items if it["status"] == "created") == 5
    assert prep.plan_instalaciones.describir() == ["Crear 5 como Forma con su cuerpo exacto"]
    assert all(it["command"] == "CreateMorphs" for it in items)
    modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
    esperadas = sorted(caja_malla(modelo["geometries"][e["geometryKey"]]) for e in modelo["elements"]["mep"])
    capas = _capas(falso)
    mep = [f for f in falso.muros.formas.values() if capas[f["capa"]].startswith("MEP - ")]
    creadas = sorted(caja_malla({"vertices": [{"x": x, "y": y, "z": z} for x, y, z in f["vertices"]]}) for f in mep)
    assert len(creadas) == len(esperadas) and all(a == pytest.approx(b) for a, b in zip(creadas, esperadas))
    assert sorted(capas[f["capa"]] for f in mep) == ["MEP - Fontanería"] * 3 + ["MEP - HVAC"] * 2
    tubo = next(it for it in items if "Ø 28 mm" in it["message"])
    assert "3.40 m de largo" in tubo["message"] and "sistema «Agua fría doméstica 1»" in tubo["message"]
    conducto = next(it for it in items if "400 × 300 mm" in it["message"])
    assert conducto["name"] == "Conducto"


def test_reimportar_no_duplica(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = len(falso.muros.formas)
    prep, _items = _importar(falso, paquete)
    assert len(falso.muros.formas) == antes
    assert prep.plan_instalaciones.describir() == ["5 ya coinciden"]


def test_el_montante_va_al_piso_de_su_altura_media(caso_patron):
    plan = instalaciones.planificar(caso_patron.model, cargar_configuracion())
    pisos = {p.nombre + str(round(p.malla["vertices"][0]["z"], 2)): p.nivel["name"] for p in plan.formas}
    assert set(pisos.values()) == {"Planta baja"}
    assert any("licencia de Archicad no crea tuberías" in a for a in plan.avisos)


def test_sin_cuerpo_se_omite(caso_patron):
    modelo = json.loads(json.dumps(caso_patron.model))
    modelo["elements"]["mep"][0]["geometryKey"] = "no_existe"
    plan = instalaciones.planificar(modelo, cargar_configuracion())
    assert [m for _u, _n, m in plan.omitidos] == ["No trae su cuerpo 3D."]
    assert len(plan.formas) == 4
