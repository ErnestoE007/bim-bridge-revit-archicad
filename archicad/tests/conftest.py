import copy
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "archicad"))
sys.path.insert(0, str(RAIZ / "caso_patron"))


@pytest.fixture(scope="session")
def validador():
    from bimbridge_ac.validacion_tapir import ValidadorTapir
    return ValidadorTapir()


@pytest.fixture(scope="session")
def _caso_patron():
    import generar_paquete
    return generar_paquete.construir()


@pytest.fixture
def caso_patron(_caso_patron):
    """Copia fresca del Caso Patrón para que cada prueba pueda alterarla."""
    from bimbridge_ac.contrato import Paquete
    return Paquete("caso_patron", copy.deepcopy(_caso_patron["archivos"]))


@pytest.fixture
def raiz():
    return RAIZ
