"""Ubicación geográfica y norte real: `location` del model.json → `SetGeoLocation`.

Convenciones:
- Contrato: `angleToTrueNorth` es el giro antihorario del norte real respecto al norte de
  proyecto (el eje +Y), en radianes.
- Archicad: `north` es la dirección del norte medida desde el eje +X, en radianes; con el
  norte hacia arriba vale π/2. Por eso north = π/2 + angleToTrueNorth.
"""
from __future__ import annotations

import math

NORTE_ARRIBA = math.pi / 2


def norte_archicad(angulo_a_norte_real: float) -> float:
    """Normalizado a [0, 2π)."""
    return (NORTE_ARRIBA + angulo_a_norte_real) % (2 * math.pi)


def payload_geolocalizacion(ubicacion: dict) -> dict | None:
    """Solo los datos que trae el paquete; None si no hay nada que enviar."""
    proyecto: dict = {"north": round(norte_archicad(ubicacion["angleToTrueNorth"]), 9)}
    if "latitude" in ubicacion:
        proyecto["latitude"] = ubicacion["latitude"]
    if "longitude" in ubicacion:
        proyecto["longitude"] = ubicacion["longitude"]
    if "elevation" in ubicacion:
        proyecto["altitude"] = ubicacion["elevation"]
    return {"projectLocation": proyecto}


def diferencias(actual: dict, payload: dict) -> list[str]:
    """Texto para la vista previa: qué cambia respecto a la ubicación actual de Archicad."""
    nombres = {"latitude": ("Latitud", "°"), "longitude": ("Longitud", "°"), "altitude": ("Altitud", " m"),
               "north": ("Norte", "°")}
    lineas = []
    previo = actual.get("projectLocation", {})
    for clave, nuevo in payload["projectLocation"].items():
        etiqueta, unidad = nombres[clave]
        antes = previo.get(clave)
        if clave == "north":
            a = None if antes is None else math.degrees(antes)
            n = math.degrees(nuevo)
        else:
            a, n = antes, nuevo
        if a is None or abs(a - n) > 1e-6:
            lineas.append(f"{etiqueta}: {'—' if a is None else f'{a:.4f}'} → {n:.4f}{unidad}")
    return lineas
