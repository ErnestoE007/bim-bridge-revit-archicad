"""Fase 4 · Abre en Archicad la paleta "Importar desde Revit".

Se lanza solo desde Revit (botón «Exportar a Archicad», casilla «abrir la importación en Archicad»),
o a mano con Archicad 29 abierto:
    py -3.11 importar_desde_revit.py                     lista los paquetes de Documentos\\BIM Bridge
    py -3.11 importar_desde_revit.py <paquete.bimbridge> va directo a la vista previa de ese paquete

También sirve desde la paleta de guiones de Tapir (sin argumentos).
El guion sigue vivo mientras la paleta esté abierta. Lo que pase queda en importar_desde_revit.log.
"""
from __future__ import annotations

import sys
import traceback
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bimbridge_ac import importacion, paleta  # noqa: E402
from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402
from bimbridge_ac.errores import ErrorBimBridge  # noqa: E402


def main(argv: list[str]) -> int:
    carpeta = importacion.carpeta_documentos() / "BIM Bridge"
    registro = carpeta / "importar_desde_revit.log"
    ruta = Path(argv[0].strip('"')) if argv else None

    def anotar(texto: str) -> None:
        print(texto)
        carpeta.mkdir(parents=True, exist_ok=True)
        with registro.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {texto}\n")

    c = ClienteArchicad()
    try:
        c.comprobar_requisitos()
    except ErrorBimBridge as exc:
        anotar(f"✗ No puedo abrir la paleta: {exc}")
        return 1

    sesion = paleta.Sesion(c, paleta.InterfazScriptUI(c), carpeta)
    anotar(f"Paleta abierta ({ruta or carpeta}).")
    try:
        sesion.ejecutar(ruta)
    except ErrorBimBridge as exc:
        anotar(f"✗ {exc}")
        return 1
    except Exception:
        # Último recurso: el guion corre sin consola, así que el fallo inesperado va al registro.
        anotar("✗ Error inesperado:\n" + traceback.format_exc())
        raise
    anotar("Paleta cerrada. Acciones: " + ", ".join(sesion.registro))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
