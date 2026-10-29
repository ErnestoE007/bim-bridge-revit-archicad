"""Capas ocultas o bloqueadas durante la importación.

Archicad no deja cambiar (ni escribir propiedades en) elementos que están en capas ocultas o bloqueadas, y eso depende
de la combinación de capas que el usuario tenga puesta: con «07 Plantas - Estructural» del Caso Patrón todas las capas
de BIM Bridge quedan ocultas y cada propiedad devuelve «Failed to set property value for element». Tampoco deja crear
bien en ellas: una Forma nueva nace en la capa por defecto de la herramienta («Unidad Modelo - Formas», oculta y
bloqueada en esa combinación) y CreateMorphs falla con «Morph created, but failed to set its edge type». Durante la
importación se muestran y desbloquean todas las capas ocultas o bloqueadas, y al terminar se dejan como estaban.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator


def _datos(capa: dict, oculta: bool, bloqueada: bool) -> dict:
    d = {"name": capa["name"], "isHidden": oculta, "isLocked": bloqueada}
    for k in ("isWireframe", "intersectionGroupNr"):
        if k in capa:
            d[k] = capa[k]
    return d


@contextmanager
def accesibles(c) -> Iterator[list[str]]:
    """Muestra y desbloquea todas las capas mientras dura el bloque; luego las deja como estaban.
    Devuelve los nombres de las capas que tuvo que tocar."""
    tocadas: list[dict] = []
    cabeceras = c.tapir("GetAttributesByType", {"attributeType": "Layer"})["attributes"]
    if cabeceras:
        capas = c.tapir("GetLayers", {"attributeIds": [{"attributeId": h["attributeId"]} for h in cabeceras]})["layers"]
        tocadas = [x for x in capas if "error" not in x and (x.get("isHidden") or x.get("isLocked"))]
    if tocadas:
        c.tapir("CreateLayers", {"overwriteExisting": True,
                                 "layerDataArray": [_datos(x, False, False) for x in tocadas]})
    try:
        yield [x["name"] for x in tocadas]
    finally:
        if tocadas:
            c.tapir("CreateLayers", {"overwriteExisting": True, "layerDataArray": [
                _datos(x, bool(x.get("isHidden")), bool(x.get("isLocked"))) for x in tocadas]})
