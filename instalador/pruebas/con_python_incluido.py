"""Se ejecuta con el Python instalado: comprueba que está aislado y que el lado de Archicad funciona con él."""
import sys
from pathlib import Path

raiz, paquete = Path(sys.argv[1]), Path(sys.argv[2])
assert all(Path(p).is_relative_to(raiz) for p in sys.path), sys.path
sys.path.insert(0, str(raiz / "archicad"))

import importlib  # noqa: E402

modulos = sorted(p.stem for p in (raiz / "archicad" / "bimbridge_ac").glob("*.pyc"))
for m in modulos:
    importlib.import_module(f"bimbridge_ac.{m}")

import ssl  # noqa: E402,F401
from bimbridge_ac.configuracion import cargar_configuracion, carpeta_por_defecto  # noqa: E402
from bimbridge_ac.contrato import leer_paquete, validar_paquete  # noqa: E402
from bimbridge_ac.validacion_tapir import validador_por_defecto  # noqa: E402

assert validar_paquete(leer_paquete(paquete)).es_valido
validador_por_defecto().validar_entrada("GetAddOnVersion", None)
cargar_configuracion()
assert "BimBridge" in carpeta_por_defecto().parts, carpeta_por_defecto()
assert not list(raiz.joinpath("archicad").rglob("*.py")), "hay código fuente"
print(f"{len(modulos)} módulos, {sys.version}")
