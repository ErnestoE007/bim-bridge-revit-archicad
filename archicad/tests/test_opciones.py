"""Opciones de diseño: los conjuntos y opciones de Revit se crean en Archicad 29 con el mismo nombre, cada elemento va a
la suya y la combinación «Revit - principales» deja activa la principal de cada conjunto. Al reimportar se reutilizan."""
import shutil

import pytest

from bimbridge_ac import importacion, opciones
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

CAMA = "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-00001057"


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, config=cargar_configuracion(), carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == opciones.ETIQUETA]


def test_la_cama_va_a_su_opcion_y_la_principal_queda_activa(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert [it["status"] for it in items] == ["created", "created"]
    sim = falso.muros
    assert set(sim.conjuntos_opciones) == {"Distribución dormitorio"}
    por_nombre = {d["name"]: g for g, d in sim.opciones_diseno.items()}
    assert set(por_nombre) == {"A - Cama al norte", "B - Cama al este"}
    cama = prep.estado.guid_de(CAMA)
    assert sim.opcion_de == {cama: por_nombre["A - Cama al norte"]}
    (combinacion,) = sim.combinaciones.values()
    assert combinacion["name"] == opciones.COMBINACION
    assert combinacion["activeDesignOptions"] == [{"designOptionId": {"guid": por_nombre["A - Cama al norte"]}}]
    assert "1 de 1 elementos" in items[0]["message"]
    assert any("2 opciones de diseño en 1 conjuntos" in linea for linea in prep.plan_opciones.describir())


def test_al_reimportar_no_se_duplican(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    _prep, items = _importar(falso, paquete)
    assert [it["status"] for it in items] == ["unchanged", "unchanged"]
    assert len(falso.muros.opciones_diseno) == 2 and len(falso.muros.combinaciones) == 1
