"""P8 · Losas y cubiertas en Archicad: a qué cota quedan, hacia dónde va un arco y hacia dónde sube una cubierta.

Dibuja, lejos del modelo (x ≥ 100), y lee de vuelta los detalles y las cajas 3D:
- Losa A en el piso 1 con `level` 0,5, referencia arriba, 0,20 de espesor y un arco de +60° en el lado norte
  (de (104,3) a (100,3)): la caja dice si `level` es relativa al piso y hacia qué lado sale el arco.
- Losa B en el piso 0 con `level` 0,5 y referencia abajo: ¿la cara inferior queda en 0,5?
- Losa C con un hueco cuadrado: ¿qué índices usan los arcos y los huecos?
- Cubierta D multiplano sobre (110,0)-(114,3), `level` 1, una sola altura a 30°, alero 0.
- Cubierta E de un agua sobre (120,0)-(124,3), línea de giro (120,0)→(124,0), 15°, `level` 1.
Todo lo de la prueba anterior se borra al empezar (losas y cubiertas con x ≥ 99).
"""
import math
import subprocess
import sys
from pathlib import Path

try:
    import jsonschema  # noqa: F401
except ModuleNotFoundError:
    # Lanzado desde la paleta de Tapir, cuyo Python no trae jsonschema: se vuelve a lanzar con el de siempre
    # (py -3.11) y lo que imprima queda en docs/spikes/resultados/P8.log.
    registro = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "resultados" / "P8.log"
    registro.parent.mkdir(parents=True, exist_ok=True)
    with registro.open("w", encoding="utf-8") as salida:
        r = subprocess.run(["py", "-3.11", str(Path(__file__).resolve())], stdout=salida, stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    raise SystemExit(r.returncode)

from comun import ejecutar, guardar, guid_de, llamar  # noqa: E402

ARCO = math.pi / 3


def _xy(x, y):
    return {"x": x, "y": y}


def rect(x0, y0, x1, y1):
    return [_xy(x0, y0), _xy(x1, y0), _xy(x1, y1), _xy(x0, y1)]


def payload_losas() -> dict:
    return {"slabsData": [
        {"floorIndex": 1, "level": 0.5, "referencePlaneLocation": "Top", "structureType": "Basic", "thickness": 0.2,
         "polygonCoordinates": rect(100, 0, 104, 3), "polygonArcs": [{"begIndex": 2, "endIndex": 3, "arcAngle": ARCO}]},
        {"floorIndex": 0, "level": 0.5, "referencePlaneLocation": "Bottom", "structureType": "Basic", "thickness": 0.2,
         "polygonCoordinates": rect(100, 5, 104, 8)},
        {"floorIndex": 0, "level": 0.0, "referencePlaneLocation": "Top", "structureType": "Basic", "thickness": 0.2,
         "polygonCoordinates": rect(100, 10, 104, 13), "holes": [{"polygonOutline": rect(101, 11, 102, 12)}]},
    ]}


def payload_cubiertas() -> dict:
    return {"roofsData": [
        {"floorIndex": 0, "level": 1.0, "structureType": "Basic", "thickness": 0.25, "eavesOverhang": 0.0,
         "polygonCoordinates": rect(110, 0, 114, 3), "levels": [{"levelHeight": 10.0, "levelAngle": math.radians(30)}]},
        {"floorIndex": 0, "level": 1.0, "structureType": "Basic", "thickness": 0.25,
         "polygonCoordinates": rect(120, 0, 124, 3), "angle": math.radians(15),
         "pivotLine": {"begCoordinate": _xy(120, 0), "endCoordinate": _xy(124, 0)}},
    ]}


def borrar_restos(c, llamadas: list) -> int:
    restos = []
    for tipo, clave in (("Slab", "polygonOutline"), ("Roof", "polygonOutline")):
        elementos = c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", [])
        if not elementos:
            continue
        det = c.tapir("GetDetailsOfElements", {"elements": elementos}).get("detailsOfElements", [])
        for e, d in zip(elementos, det):
            puntos = d.get("details", {}).get(clave) or []
            if puntos and min(p["x"] for p in puntos) >= 99.0:
                restos.append(e)
    if restos:
        llamar(c, llamadas, "DeleteElements", {"elements": restos})
    return len(restos)


def principal(c):
    llamadas = []
    n = borrar_restos(c, llamadas)
    if n:
        print(f"Borrados {n} elementos de prueba de una ejecución anterior.")
    pisos = llamar(c, llamadas, "GetStories")
    losas = llamar(c, llamadas, "CreateSlabs", payload_losas())
    cubiertas = llamar(c, llamadas, "CreateRoofs", payload_cubiertas())
    ids = [{"elementId": {"guid": guid_de({"elements": [e]})}} for e in losas["elements"] + cubiertas["elements"]]
    det = llamar(c, llamadas, "GetDetailsOfElements", {"elements": ids})
    cajas = llamar(c, llamadas, "Get3DBoundingBoxes", {"elements": ids})
    nombres = ["A losa piso 1 level 0.5 Top arco", "B losa piso 0 level 0.5 Bottom", "C losa con hueco",
               "D cubierta multiplano 30°", "E cubierta un agua 15°"]
    datos = {"pisos": pisos.get("stories"), "elementos": []}
    for nombre, i, d, caja in zip(nombres, ids, det["detailsOfElements"], cajas["boundingBoxes3D"]):
        b = caja.get("boundingBox3D", {})
        datos["elementos"].append({"nombre": nombre, "guid": i["elementId"]["guid"], "floorIndex": d.get("floorIndex"),
                                   "detalles": d.get("details"), "caja": b})
        print(f"{nombre}: z {b.get('zMin', 0):.3f} … {b.get('zMax', 0):.3f} · "
              f"x {b.get('xMin', 0):.3f} … {b.get('xMax', 0):.3f} · y {b.get('yMin', 0):.3f} … {b.get('yMax', 0):.3f}")
    a, bb, _c, dd, e = (x["caja"] for x in datos["elementos"])
    flecha = 4 / (2 * math.sin(ARCO / 2)) * (1 - math.cos(ARCO / 2))
    conclusion = (f"A: zMax={a.get('zMax', 0):.3f} (relativa al piso 1 = 3.7; absoluta = 0.5), yMax={a.get('yMax', 0):.3f} "
                  f"(arco hacia +y daría {3 + flecha:.3f}). B: zMin={bb.get('zMin', 0):.3f}. "
                  f"D: z {dd.get('zMin', 0):.3f}…{dd.get('zMax', 0):.3f}. E: z {e.get('zMin', 0):.3f}…{e.get('zMax', 0):.3f}.")
    guardar("P8", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
