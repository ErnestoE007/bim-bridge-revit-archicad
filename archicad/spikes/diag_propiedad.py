"""Diagnóstico: valor de una propiedad del grupo de Revit en puertas, ventanas, objetos y Formas."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402

nombre = sys.argv[1] if len(sys.argv) > 1 else "Superficie de paso"
c = cliente()
c.validar_respuestas = False
todo = c.tapir("GetAllProperties")
ids = [p for p in todo.get("properties", []) if p.get("propertyType") == "Custom" and p["propertyName"] == nombre]
print("definiciones:", [(p.get("propertyGroupName"), p["propertyName"]) for p in ids])
for tipo in ("Door", "Window", "Object", "Morph"):
    el = c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", [])
    if not el or not ids:
        continue
    v = c.tapir("GetPropertyValuesOfElements", {"elements": el, "properties": [{"propertyId": p["propertyId"]} for p in ids]})
    for x in v.get("propertyValuesForElements", []):
        vals = [(p.get("propertyValue") or {}).get("value") for p in x.get("propertyValues", [])]
        if any(a not in (None, "") for a in vals):
            print(tipo, vals)
