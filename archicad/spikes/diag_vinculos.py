"""Diagnóstico: módulos vinculados del proyecto abierto y dónde quedan sus muros."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente
c = cliente()
print("Hotlinks:", json.dumps(c.tapir("GetHotlinks"), ensure_ascii=False))
print("Pisos:", [(s["index"], s["name"], s["level"]) for s in c.tapir("GetStories")["stories"]])
ids = c.tapir("GetElementsByType", {"elementType": "Wall"})["elements"]
det = c.tapir("GetDetailsOfElements", {"elements": ids})["detailsOfElements"]
for d in det:
    if d.get("hotlinkId"):
        dd = d["details"]
        print("vinculado piso", d["floorIndex"], dd.get("begCoordinate"), dd.get("endCoordinate"), "z", dd.get("zCoordinate"), "h", dd.get("height"))
print("Ejemplares:", c.tapir("GetElementsByType", {"elementType": "Hotlink"}))
