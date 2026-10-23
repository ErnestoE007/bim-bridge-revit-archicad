"""Valida un paquete .bimbridge (zip o carpeta) contra el contrato v4.

Uso:  python archicad/validar_paquete.py caso_patron/caso_patron.bimbridge
Sale con código 0 si es válido y 1 si no, listando cada problema.
"""
from __future__ import annotations

import sys
from pathlib import Path

# La consola de Windows puede no ser UTF-8: no reventar por un acento o un ✓.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bimbridge_ac.contrato import leer_paquete, validar_paquete  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    paquete = leer_paquete(Path(argv[0]))
    resultado = validar_paquete(paquete)
    total = 0
    for archivo, problemas in resultado.problemas_por_archivo.items():
        for p in problemas:
            print(f"✗ {archivo} · {p}")
            total += 1
    if resultado.es_valido:
        print(f"✓ {paquete.origen}: {len(paquete.archivos)} archivos cumplen el contrato v4")
        return 0
    print(f"{total} problema(s)")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
