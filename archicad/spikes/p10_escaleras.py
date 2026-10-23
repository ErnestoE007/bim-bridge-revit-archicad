"""P10 · Escaleras con CreateStairs (Tapir 1.7.1): ¿la línea base es el eje o un borde? ¿Sube desde el primer punto?
¿Respeta peldaños, contrahuella y huella? ¿Qué hace con una polilínea en U (descanso o compensadas)?

Se crean en x ≥ 160, se miden (caja, peldaños y contrahuellas conectados, detalles) y se borran.
"""
import json
import subprocess
import sys
from pathlib import Path

try:
    import jsonschema  # noqa: F401
except ModuleNotFoundError:
    registro = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "resultados" / "P10.log"
    with registro.open("w", encoding="utf-8") as salida:
        r = subprocess.run(["py", "-3.11", str(Path(__file__).resolve())], stdout=salida, stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    raise SystemExit(r.returncode)

from comun import ejecutar, guardar, llamar  # noqa: E402

X_MIN = 159.0

# (nombre, datos de CreateStairs)
def u(x0, **extra):
    """U del Caso Patrón (giro a la derecha) por su borde IZQUIERDO al subir, que es el exterior de la U."""
    return {"baseLinePoints": [{"x": x0, "y": 0.5}, {"x": x0, "y": 3.74}, {"x": x0 + 3, "y": 3.74}, {"x": x0 + 3, "y": 0.5}],
            "zCoordinate": 0.0, "floorIndex": 0, "totalHeight": 3.2, "flightWidth": 1.0, "stepNum": 18, **extra}


CASOS = [
    ("R recta 17 completa", {"baseLinePoints": [{"x": 160, "y": 0.5}, {"x": 160, "y": 4.98}], "zCoordinate": 0.0,
                             "floorIndex": 0, "totalHeight": 3.0, "flightWidth": 1.0, "stepNum": 17,
                             "riserHeight": 0.1765, "treadDepth": 0.28}),
    ("U1 borde exterior completa", u(170, riserHeight=0.1778, treadDepth=0.28)),
    ("U2 borde exterior solo peldaños", u(175)),
]


def restos(c) -> list:
    elementos = c.tapir("GetElementsByType", {"elementType": "Stair"}).get("elements", [])
    if not elementos:
        return []
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": elementos}).get("boundingBoxes3D", [])
    return [e for e, b in zip(elementos, cajas) if b.get("boundingBox3D", {}).get("xMin", 0) >= X_MIN]


def principal(c):
    llamadas = []
    viejos = restos(c)
    if viejos:
        llamar(c, llamadas, "DeleteElements", {"elements": viejos})
    todas = c.tapir("GetAllProperties", {}).get("properties", [])
    claves = ("contrahuella", "huella", "peldaño", "escalera", "tramo", "descanso", "riser", "tread", "stair", "flight")
    propiedades = [p for p in todas if any(k in json.dumps(p, ensure_ascii=False).lower() for k in claves)][:60]
    print(f"{len(propiedades)} propiedades de escalera")
    datos = []
    for nombre, d in CASOS:
        r = llamar(c, llamadas, "CreateStairs", {"stairsData": [d]})
        e = r["elements"][0]
        caso = {"nombre": nombre, "enviado": d, "respuesta": e}
        if "elementId" in e:
            ids = [{"elementId": e["elementId"]}]
            caso["caja"] = llamar(c, llamadas, "Get3DBoundingBoxes", {"elements": ids})["boundingBoxes3D"][0]
            caso["detalles"] = llamar(c, llamadas, "GetDetailsOfElements", {"elements": ids})["detailsOfElements"][0]
            sub = llamar(c, llamadas, "GetSubelementsOfHierarchicalElements", {"elements": ids})["subelements"][0]
            for clave, nombre_sub in (("stairTreads", "Tread"), ("stairRisers", "Riser"),
                                      ("stairStructures", "StairStructure")):
                hijos = sub.get(clave) or []
                caso[nombre_sub] = len(hijos)
            if propiedades:
                v = llamar(c, llamadas, "GetPropertyValuesOfElements",
                           {"elements": ids, "properties": [{"propertyId": p["propertyId"]} for p in propiedades]})
                caso["propiedades"] = {p.get("propertyName") or p.get("name"): x
                                       for p, x in zip(propiedades, v["propertyValuesForElements"][0]["propertyValues"])}
                print("   propiedades", json.dumps({k: (x.get("propertyValue") or {}).get("value")
                                                      for k, x in caso["propiedades"].items() if "propertyValue" in x},
                                                     ensure_ascii=False))
            b = caso["caja"].get("boundingBox3D", {})
            print(f"{nombre}: caja x {b.get('xMin', 0):.3f}…{b.get('xMax', 0):.3f} y {b.get('yMin', 0):.3f}…"
                  f"{b.get('yMax', 0):.3f} z {b.get('zMin', 0):.3f}…{b.get('zMax', 0):.3f} · huellas {caso['Tread']}"
                  f" · contrahuellas {caso['Riser']} · estructuras {caso['StairStructure']}")
        else:
            print(f"{nombre}: error {e}")
        datos.append(caso)
    creados = restos(c)
    if creados:
        llamar(c, llamadas, "DeleteElements", {"elements": creados})
    guardar("P10", "; ".join(f"{d['nombre']}: huellas {d.get('Tread')} contrahuellas {d.get('Riser')}"
                             for d in datos), {"casos": datos}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
