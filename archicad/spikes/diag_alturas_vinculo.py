"""Diagnóstico: alturas (z mín/máx) de los elementos de los módulos vinculados, por tipo y piso."""
import collections, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente
c = cliente()
pisos = {s["index"]: (s["name"], s["level"]) for s in c.tapir("GetStories")["stories"]}
print("Pisos:", pisos)
for tipo in ("Column", "Beam", "Slab", "Wall", "Morph", "Object"):
    ids = c.tapir("GetElementsByType", {"elementType": tipo})["elements"]
    if not ids:
        continue
    det = c.tapir("GetDetailsOfElements", {"elements": ids})["detailsOfElements"]
    vinc = [(e, d) for e, d in zip(ids, det) if d.get("hotlinkId")]
    if not vinc:
        continue
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": [e for e, _ in vinc]})["boundingBoxes3D"]
    grupos = collections.defaultdict(list)
    for (e, d), b in zip(vinc, cajas):
        caja = b.get("boundingBox3D")
        if caja:
            grupos[d.get("floorIndex")].append((caja["zMin"], caja["zMax"]))
    for piso, zs in sorted(grupos.items(), key=lambda x: x[0] if x[0] is not None else -99):
        print(f"{tipo:7} piso {piso} {pisos.get(piso, ('?',))[0]:30} n={len(zs):4} zMin {min(z[0] for z in zs):7.3f}..{max(z[0] for z in zs):7.3f}  zMax {min(z[1] for z in zs):7.3f}..{max(z[1] for z in zs):7.3f}")
