"""Utilidades comunes para validar con jsonschema y dar mensajes legibles."""
from __future__ import annotations

from typing import Iterable

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, best_match

from .errores import Problema


def ruta_json(error: ValidationError) -> str:
    partes = []
    for p in error.absolute_path:
        partes.append(f"[{p}]" if isinstance(p, int) else (f".{p}" if partes else str(p)))
    return "".join(partes)


def _mensaje(error: ValidationError) -> str:
    v = error.validator
    if v == "additionalProperties":
        extras = sorted(set(error.instance) - set(error.schema.get("properties", {})))
        permitidos = ", ".join(sorted(error.schema.get("properties", {}))) or "ninguno"
        return f"campo no permitido {extras}. Campos válidos: {permitidos}"
    if v == "required":
        return error.message.replace(" is a required property", " es obligatorio")
    if v == "enum":
        return f"valor {error.instance!r} no permitido. Valores válidos: {error.validator_value}"
    if v in ("oneOf", "anyOf"):
        # Se muestra el error de la alternativa que llegó más lejos.
        # Se descartan las alternativas que fallan solo por el discriminador (const), y se
        # muestra el error más relevante de las que quedan.
        ctx = list(error.context or [])
        utiles = [e for e in ctx if e.validator != "const"] or ctx
        mejor = best_match(utiles) if utiles else None
        detalle = f" (p. ej. {ruta_json(mejor) or 'raíz'}: {_mensaje(mejor)})" if mejor else ""
        return f"no coincide con ninguna de las formas admitidas{detalle}"
    if v == "type":
        return f"se esperaba {error.validator_value}, llegó {type(error.instance).__name__}: {error.instance!r}"
    if v in ("minimum", "exclusiveMinimum", "maximum", "exclusiveMaximum"):
        return f"{error.instance!r} incumple {v} = {error.validator_value}"
    if v == "minItems":
        return f"necesita al menos {error.validator_value} elementos"
    if v == "format":
        return f"{error.instance!r} no tiene el formato {error.validator_value}"
    if v == "pattern":
        return f"{error.instance!r} no tiene el formato esperado"
    return error.message


def problemas(validador: Draft202012Validator, instancia: object) -> list[Problema]:
    errores: Iterable[ValidationError] = validador.iter_errors(instancia)
    salida = [Problema(ruta_json(e), _mensaje(e)) for e in errores]
    salida.sort(key=lambda p: p.ruta)
    return salida
