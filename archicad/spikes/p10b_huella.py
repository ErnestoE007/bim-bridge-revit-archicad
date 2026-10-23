"""P10b · ¿Por qué Archicad cambia la huella de un tramo de 9 contrahuellas (1,516 m) de 0,28 a 0,296?
Se crean variantes en x ≥ 160, se mide la línea de paso y se borran."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402

LINEA_DE_PASO = "C58C7FC2-CBFC-4998-93D1-0A40A0D0681E"
CONTRAHUELLAS = "4FFCB82F-1D60-4262-85B9-EC6FEC785D40"
X_MIN = 159.0


def base(x, **extra):
    d = {"baseLinePoints": [{"x": x, "y": 0.5}, {"x": x, "y": 2.74}], "zCoordinate": 0.0, "floorIndex": 0,
         "flightWidth": 1.0}
    d.update(extra)
    return {k: v for k, v in d.items() if v is not None}


H, N = 1.515789, 9
CASOS = [
    ("control", base(160, totalHeight=H, stepNum=N, riserHeight=0.168421, treadDepth=0.28)),
    ("sin huella", base(162, totalHeight=H, stepNum=N, riserHeight=0.168421)),
    ("sin contrahuella", base(164, totalHeight=H, stepNum=N, treadDepth=0.28)),
    ("sin altura total", base(166, stepNum=N, riserHeight=0.168421, treadDepth=0.28)),
    ("solo altura y N", base(168, totalHeight=H, stepNum=N)),
    ("huella 0.30", base(170, totalHeight=H, stepNum=N, riserHeight=0.168421, treadDepth=0.30)),
    ("huella 0.27", base(172, totalHeight=H, stepNum=N, riserHeight=0.168421, treadDepth=0.27)),
    ("N 10", base(174, totalHeight=H, stepNum=10, riserHeight=H / 10, treadDepth=0.28)),
    ("larga 4.48 N17 h3", base(176, totalHeight=3.0, stepNum=17, riserHeight=3 / 17, treadDepth=0.28) | {
        "baseLinePoints": [{"x": 176, "y": 0.5}, {"x": 176, "y": 4.98}]}),
    ("larga 4.48 N17 h2.8", base(178, totalHeight=2.8, stepNum=17, riserHeight=2.8 / 17, treadDepth=0.28) | {
        "baseLinePoints": [{"x": 178, "y": 0.5}, {"x": 178, "y": 4.98}]}),
]


def restos(c):
    el = c.tapir("GetElementsByType", {"elementType": "Stair"}).get("elements", [])
    if not el:
        return []
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": el}).get("boundingBoxes3D", [])
    return [e for e, b in zip(el, cajas) if b.get("boundingBox3D", {}).get("xMin", 0) >= X_MIN]


def principal(c):
    llamadas, filas = [], []
    viejos = restos(c)
    if viejos:
        llamar(c, llamadas, "DeleteElements", {"elements": viejos})
    for nombre, d in CASOS:
        e = llamar(c, llamadas, "CreateStairs", {"stairsData": [d]})["elements"][0]
        if "elementId" not in e:
            print(nombre, "error", e)
            filas.append({"nombre": nombre, "error": e})
            continue
        ids = [{"elementId": e["elementId"]}]
        v = c.tapir("GetPropertyValuesOfElements", {"elements": ids, "properties": [
            {"propertyId": {"guid": LINEA_DE_PASO}}, {"propertyId": {"guid": CONTRAHUELLAS}}]})
        vals = [(x.get("propertyValue") or {}).get("value") for x in v["propertyValuesForElements"][0]["propertyValues"]]
        b = c.tapir("Get3DBoundingBoxes", {"elements": ids})["boundingBoxes3D"][0].get("boundingBox3D", {})
        print(f"{nombre:22} paso {vals[0]} contrahuellas {vals[1]} y {b.get('yMin', 0):.3f}…{b.get('yMax', 0):.3f}"
              f" z {b.get('zMin', 0):.3f}…{b.get('zMax', 0):.3f}")
        filas.append({"nombre": nombre, "enviado": d, "paso": vals[0], "contrahuellas": vals[1], "caja": b})
    creados = restos(c)
    if creados:
        llamar(c, llamadas, "DeleteElements", {"elements": creados})
    guardar("P10b", "; ".join(f"{f['nombre']}: {f.get('paso')}" for f in filas), {"casos": filas}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
