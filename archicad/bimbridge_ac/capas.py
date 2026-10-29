"""Capas ocultas o bloqueadas durante la importación.

Archicad no deja cambiar (ni escribir propiedades en) elementos que están en capas ocultas o bloqueadas, y eso depende
de la combinación de capas que el usuario tenga puesta: con «07 Plantas - Estructural» del Caso Patrón todas las capas
de BIM Bridge quedan ocultas y cada propiedad devuelve «Failed to set property value for element». Durante la
importación se muestran y desbloquean solo las capas de los elementos que BIM Bridge ya colocó, y al terminar se dejan
como estaban.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from . import anotaciones

LOTE = 200


def _capas_de(c, guids: list[str]) -> set[int]:
    indices: set[int] = set()
    for inicio in range(0, len(guids), LOTE):
        trozo = guids[inicio:inicio + LOTE]
        detalles = anotaciones.leer_detalles(c, trozo)
        for d in detalles.get("detailsOfElements", []):
            if "layerIndex" in d:
                indices.add(int(d["layerIndex"]))
    return indices


def _datos(capa: dict, oculta: bool, bloqueada: bool) -> dict:
    d = {"name": capa["name"], "isHidden": oculta, "isLocked": bloqueada}
    for k in ("isWireframe", "intersectionGroupNr"):
        if k in capa:
            d[k] = capa[k]
    return d


@contextmanager
def accesibles(c, guids: list[str]) -> Iterator[list[str]]:
    """Muestra y desbloquea las capas de esos elementos mientras dura el bloque; luego las deja como estaban.
    Devuelve los nombres de las capas que tuvo que tocar."""
    tocadas: list[dict] = []
    if guids:
        indices = _capas_de(c, guids)
        cabeceras = [h for h in c.tapir("GetAttributesByType", {"attributeType": "Layer"})["attributes"]
                     if int(h.get("index", -1)) in indices]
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
