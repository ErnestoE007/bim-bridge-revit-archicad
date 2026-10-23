"""P6 · Conexión directa con Archicad (versión Python).

La prueba principal es el botón "Probar conexión" del add-in de Revit, que hace lo mismo
desde dentro de Revit. Este guion sirve para descartar problemas de Archicad o Tapir
antes de culpar a Revit.
"""
from comun import cliente, guardar


def main() -> int:
    c = cliente()
    try:
        info = c.comprobar_requisitos()
    except Exception as exc:  # noqa: BLE001 - se informa completo
        guardar("P6-python", f"Sin conexión: {exc}", {}, [])
        return 1
    guardar("P6-python", f"Archicad responde en el puerto {c.puerto} con Tapir {info['tapir']}.", info, [])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
