"""P23 · Fusionar el IFC de muros cortina y barandillas que exporta Revit (ifc/elementos.ifc del paquete) y medir qué
crea Archicad: tipos, pisos, capas, cajas 3D y si GetElementsByIFCIds encuentra cada elemento por su GlobalId.
Al final vuelve a abrir el proyecto desde el disco, así no queda nada de la prueba (el proyecto debe estar guardado).

    py -3.11 spikes\\p23_ifc.py "<paquete.bimbridge>"
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from bimbridge_ac import capas  # noqa: E402

paquete = Path(sys.argv[1])
modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
ifc = [e for e in modelo["elements"].get("ifc", [])]
print("Elementos por IFC en el paquete:", [(e["category"], e["typeName"], e["ifcGuid"]) for e in ifc])
c = cliente()
proyecto = c.tapir("GetProjectInfo")["projectPath"]
pisos_antes = [(s["index"], s["name"], s["level"]) for s in c.tapir("GetStories")["stories"]]
antes = {e["elementId"]["guid"] for e in c.tapir("GetAllElements")["elements"]}
with capas.accesibles(c):
    print("Merge:", c.tapir("IFCFileOperation", {"method": "merge", "ifcFilePath": str(paquete / modelo["ifcFile"])}))
despues = c.tapir("GetAllElements")["elements"]
nuevos = [e for e in despues if e["elementId"]["guid"] not in antes]
print("Nuevos:", len(nuevos))
pisos = [(s["index"], s["name"], s["level"]) for s in c.tapir("GetStories")["stories"]]
print("Pisos antes:", pisos_antes, "\nPisos después:", pisos)
if nuevos:
    det = c.tapir("GetDetailsOfElements", {"elements": nuevos})["detailsOfElements"]
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": nuevos})["boundingBoxes3D"]
    cab = {int(h["index"]): h["name"] for h in c.tapir("GetAttributesByType", {"attributeType": "Layer"})["attributes"]}
    for e, d, b in zip(nuevos, det, cajas):
        print(e["elementId"]["guid"], d.get("type"), "piso", d.get("floorIndex"), "capa", cab.get(d.get("layerIndex")),
              {k: round(v, 3) for k, v in (b.get("boundingBox3D") or {}).items()})
r = c.tapir("GetElementsByIFCIds", {"ifcIds": [e["ifcGuid"] for e in ifc]})
print("Por GlobalId:", json.dumps(r, ensure_ascii=False)[:1500])
if nuevos:
    ids = c.tapir("GetIFCIdsOfElements", {"elements": nuevos[:10]})
    print("GlobalId de los nuevos:", json.dumps(ids, ensure_ascii=False)[:1200])
# Las Formas que ya hay de esos mismos elementos (importación anterior), para comparar posición.
previos = []
for f in (paquete.parent / "estado").glob("*.mapping_state.json"):
    ent = json.loads(f.read_text(encoding="utf-8"))["entries"]
    previos += [{"guid": ent[e["uniqueId"]]["archicadGuid"]} for e in ifc if e["uniqueId"] in ent]
if previos:
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": [{"elementId": p} for p in previos]})["boundingBoxes3D"]
    for p, b in zip(previos, cajas):
        print("Forma previa", p["guid"], {k: round(v, 3) for k, v in (b.get("boundingBox3D") or {}).items()})
print("Reabrir sin guardar:", c.tapir("OpenProject", {"projectFilePath": proyecto}))
