"""Compila e instala el add-in de Revit (lo mismo que `dotnet build -c Debug -p:Instalar=true` en revit\\).

Pensado para lanzarlo desde la paleta de scripts de Tapir en Archicad cuando no hay una terminal a mano.
Revit tiene que estar cerrado (bloquea la DLL instalada). Lo que diga la compilación queda en
docs\\compilacion.log.
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
REGISTRO = RAIZ / "docs" / "compilacion.log"


def revit_abierto() -> bool:
    if sys.platform != "win32":
        return False
    salida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Revit.exe", "/NH"], capture_output=True, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return "revit.exe" in salida.lower()


def principal() -> int:
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    with REGISTRO.open("w", encoding="utf-8") as log:
        log.write(f"Compilación del add-in de Revit · {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        if revit_abierto():
            log.write("ERROR: Revit está abierto. Ciérralo y vuelve a lanzar este script.\n")
            return 1
        r = subprocess.run(["dotnet", "build", "-c", "Debug", "-p:Instalar=true"], cwd=RAIZ / "revit",
                           stdout=log, stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        log.write(f"\nTerminó con código {r.returncode}\n")
        return r.returncode


if __name__ == "__main__":
    raise SystemExit(principal())
