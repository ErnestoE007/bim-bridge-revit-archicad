"""Diagnóstico: estado (bloqueada/oculta) de las capas de los elementos con errores del último informe."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402

carpeta = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge")
informe = json.loads((carpeta / "report.json").read_text(encoding="utf-8"))
guids = list(dict.fromkeys(i["archicadGuid"] for i in informe["items"]
                           if i["category"].startswith("Propiedades") and i["status"] == "error"))
c = cliente()
det = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})["detailsOfElements"]
indices = sorted({d.get("layerIndex") for d in det if "layerIndex" in d})
print("capas de los elementos:", indices)
ids = c.api("API.GetAttributesByType", {"attributeType": "Layer"})["attributeIds"]
capas = c.api("API.GetLayerAttributes", {"attributeIds": ids})["attributes"]
for a in capas:
    a = a.get("layerAttribute", a)
    print(json.dumps(a, ensure_ascii=False)[:200])
