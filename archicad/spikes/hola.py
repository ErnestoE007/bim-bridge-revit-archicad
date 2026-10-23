"""Fase 0 · criterio "hola": Archicad muestra un aviso con ShowAlert (alertType information)."""
from comun import ejecutar, guardar, llamar


def payload_hola() -> dict:
    return {
        "alertType": "information",
        "title": "BIM Bridge",
        "message": "Hola desde el puente Revit → Archicad.",
        "subMessage": "Si ves este mensaje, Python, la API JSON y Tapir funcionan en este equipo.",
        "button1": "Aceptar",
    }


def principal(c):
    llamadas = []
    r = llamar(c, llamadas, "ShowAlert", payload_hola())
    guardar("hola", "Aviso mostrado; botón pulsado: " + str(r.get("clickedButton")), {}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
