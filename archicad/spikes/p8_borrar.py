"""Borra lo que dibujó p8_losas_cubiertas.py: losas y cubiertas con x ≥ 99."""
import subprocess
from pathlib import Path

try:
    import jsonschema  # noqa: F401
except ModuleNotFoundError:
    # Desde la paleta de Tapir (sin jsonschema): se relanza con py -3.11 y la salida queda en P8_borrar.log.
    registro = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "resultados" / "P8_borrar.log"
    registro.parent.mkdir(parents=True, exist_ok=True)
    with registro.open("w", encoding="utf-8") as salida:
        r = subprocess.run(["py", "-3.11", str(Path(__file__).resolve())], stdout=salida, stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    raise SystemExit(r.returncode)

from comun import ejecutar  # noqa: E402
from p8_losas_cubiertas import borrar_restos  # noqa: E402


def principal(c):
    print(f"Borrados {borrar_restos(c, [])} elementos de prueba (losas y cubiertas).")


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
