"""Diagnóstico: propiedades de escalera de todas las escaleras del proyecto abierto (solo lectura)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar  # noqa: E402

CLAVES = ("contrahuella", "huella", "peldaño", "escalera", "tramo", "descanso", "paso", "altura", "longitud", "anchura")


def principal(c):
    elementos = c.tapir("GetElementsByType", {"elementType": "Stair"}).get("elements", [])
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": elementos}).get("boundingBoxes3D", [])
    todas = c.tapir("GetAllProperties", {}).get("properties", [])
    props = [p for p in todas if any(k in json.dumps(p, ensure_ascii=False).lower() for k in CLAVES)][:120]
    v = c.tapir("GetPropertyValuesOfElements", {"elements": elementos,
                                                "properties": [{"propertyId": p["propertyId"]} for p in props]})
    for e, b, vals in zip(elementos, cajas, v["propertyValuesForElements"]):
        bb = b.get("boundingBox3D", {})
        print("==", e["elementId"]["guid"], {k: round(x, 3) for k, x in bb.items()})
        for p, x in zip(props, vals["propertyValues"]):
            val = (x.get("propertyValue") or {}).get("value")
            if val not in (None, "", []):
                print("   ", p.get("propertyName") or p.get("name"), "=", val)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
