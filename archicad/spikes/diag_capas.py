"""Diagnóstico: capas ocultas o bloqueadas ahora mismo, y capa de cada Forma (Morph)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402

c = cliente()
c.validar_respuestas = False
cab = c.tapir("GetAttributesByType", {"attributeType": "Layer"})["attributes"]
capas = c.tapir("GetLayers", {"attributeIds": [{"attributeId": h["attributeId"]} for h in cab]})["layers"]
for h, x in zip(cab, capas):
    if x.get("isHidden") or x.get("isLocked"):
        print("capa", h["index"], x.get("name"), "oculta" if x.get("isHidden") else "", "bloqueada" if x.get("isLocked") else "")
morphs = c.tapir("GetElementsByType", {"elementType": "Morph"}).get("elements", [])
det = c.tapir("GetDetailsOfElements", {"elements": morphs})
print("capas de Formas:", sorted({d.get("layerIndex") for d in det.get("detailsOfElements", [])}))
