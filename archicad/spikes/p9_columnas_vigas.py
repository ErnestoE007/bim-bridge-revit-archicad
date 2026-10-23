"""P9 · Columnas y vigas en Archicad: a qué cota quedan, hacia dónde gira la sección y cómo se inclinan.

Dibuja lejos del modelo (x ≥ 130), lee los detalles y las cajas 3D y lo borra todo al terminar:
- Columna A en el piso 1, z 0,5, 2 de alto, sección 0,30 × 0,50 girada 30°: ¿z relativa al piso o absoluta?
  ¿`width` va por x local? ¿el giro es antihorario?
- Columna B en el piso 0, circular de Ø0,40.
- Columna C en el piso 0, 3,2 de alto, inclinada después con ModifyColumns (slantAngle 76°, slantDirectionAngle 0):
  ¿el ángulo se mide desde el suelo o desde la vertical? ¿hacia dónde se va la cabeza?
- Viga D en el piso 1, zCoordinate 0,5, anclada arriba al centro, 0,25 × 0,50: ¿la cara superior queda en 0,5
  sobre el piso 1?
- Viga E en el piso 0, zCoordinate 1, anclada abajo al centro.
- Viga F en el piso 0, zCoordinate 1, inclinada 10°.
"""
import math
import subprocess
import sys
from pathlib import Path

try:
    import jsonschema  # noqa: F401
except ModuleNotFoundError:
    registro = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "resultados" / "P9.log"
    registro.parent.mkdir(parents=True, exist_ok=True)
    with registro.open("w", encoding="utf-8") as salida:
        r = subprocess.run(["py", "-3.11", str(Path(__file__).resolve())], stdout=salida, stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    raise SystemExit(r.returncode)

from comun import ejecutar, guardar, guid_de, llamar  # noqa: E402

GIRO = math.radians(30)
INCLINACION = math.radians(76)


def _xy(x, y):
    return {"x": x, "y": y}


def payload_columnas() -> dict:
    return {"columnsData": [
        {"floorIndex": 1, "coordinates": {"x": 130, "y": 0, "z": 0.5}, "height": 2.0, "width": 0.3, "depth": 0.5,
         "isWidthAndHeightLinked": False, "circleBased": False, "axisRotationAngle": GIRO, "coreAnchor": "Center"},
        {"floorIndex": 0, "coordinates": {"x": 133, "y": 0, "z": 0.0}, "height": 3.2, "width": 0.4, "depth": 0.4,
         "circleBased": True, "coreAnchor": "Center"},
        {"floorIndex": 0, "coordinates": {"x": 136, "y": 0, "z": 0.0}, "height": 3.2, "width": 0.3, "depth": 0.3,
         "isWidthAndHeightLinked": False, "circleBased": False, "coreAnchor": "Center"},
    ]}


def payload_vigas() -> dict:
    return {"beamsData": [
        {"floorIndex": 1, "zCoordinate": 0.5, "begCoordinate": _xy(130, 10), "endCoordinate": _xy(136, 10),
         "width": 0.25, "height": 0.5, "isWidthAndHeightLinked": False, "anchorPoint": "TopCenter"},
        {"floorIndex": 0, "zCoordinate": 1.0, "begCoordinate": _xy(130, 14), "endCoordinate": _xy(136, 14),
         "width": 0.25, "height": 0.5, "isWidthAndHeightLinked": False, "anchorPoint": "BottomCenter"},
        {"floorIndex": 0, "zCoordinate": 1.0, "begCoordinate": _xy(130, 18), "endCoordinate": _xy(136, 18),
         "width": 0.25, "height": 0.5, "isWidthAndHeightLinked": False, "anchorPoint": "Center",
         "slantAngle": math.radians(10)},
    ]}


def borrar_restos(c, llamadas: list) -> int:
    restos = []
    for tipo in ("Column", "Beam"):
        elementos = c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", [])
        if not elementos:
            continue
        det = c.tapir("GetDetailsOfElements", {"elements": elementos}).get("detailsOfElements", [])
        for e, d in zip(elementos, det):
            x = d.get("details", {})
            punto = x.get("origin") or x.get("begCoordinate")
            if punto and punto["x"] >= 129.0:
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
    columnas = llamar(c, llamadas, "CreateColumns", payload_columnas())
    vigas = llamar(c, llamadas, "CreateBeams", payload_vigas())
    ids = [{"elementId": {"guid": guid_de({"elements": [e]})}} for e in columnas["elements"] + vigas["elements"]]
    llamar(c, llamadas, "ModifyColumns", {"columnsWithDetails": [
        {"elementId": ids[2]["elementId"], "isSlanted": True, "slantAngle": INCLINACION, "slantDirectionAngle": 0.0}]})
    det = llamar(c, llamadas, "GetDetailsOfElements", {"elements": ids})
    cajas = llamar(c, llamadas, "Get3DBoundingBoxes", {"elements": ids})
    nombres = ["A columna piso 1 z 0.5 30x50 giro 30", "B columna circular 40", "C columna inclinada 76",
               "D viga piso 1 z 0.5 TopCenter", "E viga piso 0 z 1 BottomCenter", "F viga inclinada 10"]
    datos = {"pisos": pisos.get("stories"), "elementos": []}
    for nombre, i, d, caja in zip(nombres, ids, det["detailsOfElements"], cajas["boundingBoxes3D"]):
        b = caja.get("boundingBox3D", {})
        datos["elementos"].append({"nombre": nombre, "guid": i["elementId"]["guid"], "floorIndex": d.get("floorIndex"),
                                   "detalles": d.get("details"), "caja": b})
        print(f"{nombre}: z {b.get('zMin', 0):.3f} … {b.get('zMax', 0):.3f} · "
              f"x {b.get('xMin', 0):.3f} … {b.get('xMax', 0):.3f} · y {b.get('yMin', 0):.3f} … {b.get('yMax', 0):.3f}")
    llamar(c, llamadas, "DeleteElements", {"elements": ids})
    a, _b, cc, dd, e, f = (x["caja"] for x in datos["elementos"])
    # Sección 0,3 × 0,5 girada 30° antihoraria con width por x local: ancho en x = 0,3·cos30 + 0,5·sin30 = 0,510.
    conclusion = (f"A: z {a.get('zMin', 0):.3f}…{a.get('zMax', 0):.3f} (relativa = 3.7…5.7), "
                  f"ancho x {a.get('xMax', 0) - a.get('xMin', 0):.3f} (0.510 si width va por x). "
                  f"C: x {cc.get('xMin', 0):.3f}…{cc.get('xMax', 0):.3f}. "
                  f"D: z {dd.get('zMin', 0):.3f}…{dd.get('zMax', 0):.3f}. E: z {e.get('zMin', 0):.3f}…{e.get('zMax', 0):.3f}. "
                  f"F: z {f.get('zMin', 0):.3f}…{f.get('zMax', 0):.3f}. Todo borrado.")
    guardar("P9", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
