"""P9c · Con sección rectangular (0,3 × 0,6): ¿cómo se orienta la sección de un pilar inclinado según el giro y la
dirección de la inclinación? P9b usó secciones cuadradas y no lo distinguía. Todo se borra al terminar.
"""
import math
import subprocess
import sys
from pathlib import Path

try:
    import jsonschema  # noqa: F401
except ModuleNotFoundError:
    registro = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "resultados" / "P9c.log"
    with registro.open("w", encoding="utf-8") as salida:
        r = subprocess.run(["py", "-3.11", str(Path(__file__).resolve())], stdout=salida, stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    raise SystemExit(r.returncode)

from comun import ejecutar, guardar, guid_de, llamar  # noqa: E402
from p9_columnas_vigas import borrar_restos  # noqa: E402

CASOS = [("A giro 0 dir 0", 0.0, 0.0), ("B giro 0 dir 45", 0.0, math.pi / 4), ("C giro 30 dir 0", math.radians(30), 0.0),
         ("D giro 90 dir -90", math.pi / 2, -math.pi / 2), ("E giro 0 dir -90", 0.0, -math.pi / 2),
         ("F giro 30 dir 45", math.radians(30), math.pi / 4)]


def payload_columnas() -> dict:
    return {"columnsData": [
        {"floorIndex": 0, "coordinates": {"x": 140 + 3 * i, "y": 0, "z": 0.0}, "height": 3.2, "width": 0.3, "depth": 0.6,
         "isWidthAndHeightLinked": False, "circleBased": False, "axisRotationAngle": giro, "coreAnchor": "Center"}
        for i, (_n, giro, _d) in enumerate(CASOS)]}


def principal(c):
    llamadas = []
    borrar_restos(c, llamadas)
    r = llamar(c, llamadas, "CreateColumns", payload_columnas())
    ids = [{"elementId": {"guid": guid_de({"elements": [e]})}} for e in r["elements"]]
    llamar(c, llamadas, "ModifyColumns", {"columnsWithDetails": [
        {"elementId": i["elementId"], "isSlanted": True, "slantAngle": math.radians(76), "slantDirectionAngle": d}
        for i, (_n, _g, d) in zip(ids, CASOS)]})
    cajas = llamar(c, llamadas, "Get3DBoundingBoxes", {"elements": ids})
    detalles = llamar(c, llamadas, "GetDetailsOfElements", {"elements": ids})
    datos = []
    for i, (n, _g, _d), caja, det in zip(range(len(CASOS)), CASOS, cajas["boundingBoxes3D"],
                                         detalles["detailsOfElements"]):
        b = caja["boundingBox3D"]
        cx, cy = 140 + 3 * i, 0
        d = det.get("details", {})
        datos.append({"nombre": n, "caja": {k: round(v - (cx if k[0] == "x" else cy if k[0] == "y" else 0), 4)
                                            for k, v in b.items()},
                      "leido": {k: d.get(k) for k in ("axisRotationAngle", "slantAngle", "slantDirectionAngle",
                                                      "width", "depth")}})
        print(f"{n}: dx {b['xMin'] - cx:.3f} … {b['xMax'] - cx:.3f} · dy {b['yMin'] - cy:.3f} … {b['yMax'] - cy:.3f}")
    llamar(c, llamadas, "DeleteElements", {"elements": ids})
    guardar("P9c", "; ".join(f"{d['nombre']}: dx {d['caja']['xMin']:.3f}…{d['caja']['xMax']:.3f} dy {d['caja']['yMin']:.3f}…"
                             f"{d['caja']['yMax']:.3f}" for d in datos), {"casos": datos}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
