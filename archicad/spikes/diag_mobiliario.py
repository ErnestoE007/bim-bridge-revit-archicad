"""Diagnóstico: dónde quedaron las Formas del mobiliario importado (piso, caja) frente al cuerpo de Revit."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar  # noqa: E402

PAQUETE = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge\Caso Patron.bimbridge")
ESTADO = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge\estado")


def principal(c):
    modelo = json.loads((PAQUETE / "model.json").read_text(encoding="utf-8"))
    els = modelo["elements"].get("familyInstances", []) + modelo["elements"].get("genericForms", [])
    guids = {}
    for f in ESTADO.glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for uid, e in (d.get("entries") or d.get("entradas") or {}).items():
            guids[uid] = e.get("archicadGuid")
    niveles = {n["uniqueId"]: n["name"] for n in modelo["levels"]}
    for e in els:
        g = guids.get(e["uniqueId"])
        vs = modelo["geometries"][e["geometryKey"]]["vertices"]
        zs = [v["z"] for v in vs]
        print(e.get("familyName"), "| nivel", niveles.get(e.get("levelUniqueId")), f"| Revit z {min(zs):.3f}…{max(zs):.3f}", "| guid", g)
        if g:
            det = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}}]})["detailsOfElements"][0]
            b = c.tapir("Get3DBoundingBoxes", {"elements": [{"elementId": {"guid": g}}]})["boundingBoxes3D"][0]
            print("    piso", det.get("floorIndex"), "capa", det.get("layerIndex"), "caja", json.dumps(b.get("boundingBox3D")))


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
