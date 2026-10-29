"""Diagnóstico: por qué Archicad no deja escribir las propiedades «Revit» en un elemento del último informe."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402

carpeta = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge")
informe = json.loads((carpeta / "report.json").read_text(encoding="utf-8"))
item = next(i for i in informe["items"] if i["category"].startswith("Propiedades") and i["status"] == "error")
print("elemento:", item["name"], item["archicadGuid"], item["message"])
c = cliente()
todo = c.tapir("GetAllProperties")
revit = [p for p in todo["properties"] if p.get("propertyGroupName") == "Revit"]
print("propiedades Revit:", len(revit))
nombre = item["message"].split("»")[0].strip("«")
p = next(p for p in revit if p["propertyName"] == nombre)
print("definición:", json.dumps(p, ensure_ascii=False)[:800])
elem = {"elementId": {"guid": item["archicadGuid"]}}
print("detalles:", json.dumps(c.tapir("GetDetailsOfElements", {"elements": [elem]}), ensure_ascii=False)[:500])
leido = c.tapir("GetPropertyValuesOfElements", {"elements": [elem], "properties": [{"propertyId": p["propertyId"]}]})
print("valor:", json.dumps(leido, ensure_ascii=False)[:500])
print("clasif:", json.dumps(c.api("API.GetClassificationsOfElements", {"elements": [elem], "classificationSystemIds": [
    {"classificationSystemId": s["classificationSystemId"]} for s in c.api("API.GetAllClassificationSystems")["classificationSystems"]]}),
    ensure_ascii=False)[:800])
try:
    actual = leido["propertyValuesForElements"][0]["propertyValues"][0]["propertyValue"]["value"]
except (KeyError, IndexError, TypeError):
    actual = ""
for valor in (actual, actual + " (prueba)", actual):
    r = c.tapir("SetPropertyValuesOfElements", {"elementPropertyValues": [
        {**elem, "propertyId": p["propertyId"], "propertyValue": {"value": valor}}]})
    print("escribir:", json.dumps(r, ensure_ascii=False))
