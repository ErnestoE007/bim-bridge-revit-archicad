"""Diagnóstico: qué hay en el proyecto abierto (módulos vinculados) y de qué color salen superficies y materiales."""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402

c = ClienteArchicad(timeout=120.0)
c.validar_respuestas = False
todos = c.tapir("GetAllElements")["elements"]
det = c.tapir("GetDetailsOfElements", {"elements": todos[:400]})["detailsOfElements"] if todos else []
print("Elementos:", len(todos), Counter(d.get("type") for d in det).most_common())
print("Hotlinks:", json.dumps(c.tapir("GetHotlinks"), ensure_ascii=False)[:500])
ids = lambda tipo: [{"attributeId": a["attributeId"]} for a in c.tapir("GetAttributesByType", {"attributeType": tipo})["attributes"]]
for s in c.tapir("GetSurfaces", {"attributeIds": ids("Surface")})["surfaces"]:
    print("  sup", json.dumps(s, ensure_ascii=False)[:220])
for m in c.tapir("GetBuildingMaterials", {"attributeIds": ids("BuildingMaterial")})["buildingMaterials"][-25:]:
    print("  mat", json.dumps(m, ensure_ascii=False)[:260])
