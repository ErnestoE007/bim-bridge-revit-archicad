"""P14 · Terreno con CreateMeshes (Tapir 1.7.1): ¿las z de polygonCoordinates y sublines son absolutas o relativas a
`level` y al piso? ¿Acepta una línea de nivel de un solo punto (punto de cota suelto)? ¿Qué devuelve
GetDetailsOfElements de una malla? Se crean en x ≥ 250, se miden y se borran."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402

X0 = 250.0


def contorno(dx, zs):
    return [{"x": X0 + dx + x, "y": y, "z": z} for (x, y), z in zip(((0, 0), (10, 0), (10, 8), (0, 8)), zs)]


def restos(c):
    el = c.tapir("GetElementsByType", {"elementType": "Mesh"}).get("elements", [])
    if not el:
        return []
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": el}).get("boundingBoxes3D", [])
    return [e for e, b in zip(el, cajas) if b.get("boundingBox3D", {}).get("xMin", -1e9) >= X0 - 1]


def principal(c):
    llamadas = []
    viejos = restos(c)
    if viejos:
        llamar(c, llamadas, "DeleteElements", {"elements": viejos})
    zs = (-0.5, -0.2, 0.3, 0.0)
    casos = [
        ("piso 0, level 0", {"floorIndex": 0, "level": 0.0, "polygonCoordinates": contorno(0, zs)}),
        ("piso -1 (Sótano -3), level 0", {"floorIndex": -1, "level": 0.0, "polygonCoordinates": contorno(15, zs)}),
        ("piso 0, level 1", {"floorIndex": 0, "level": 1.0, "polygonCoordinates": contorno(30, zs)}),
        ("puntos sueltos", {"floorIndex": 0, "level": 0.0, "polygonCoordinates": contorno(45, zs),
                            "sublines": [{"coordinates": [{"x": X0 + 50, "y": 4, "z": 0.8}]},
                                         {"coordinates": [{"x": X0 + 47, "y": 2, "z": -0.4}]}]}),
        ("línea de 2 puntos", {"floorIndex": 0, "level": 0.0, "polygonCoordinates": contorno(60, zs),
                               "sublines": [{"coordinates": [{"x": X0 + 62, "y": 4, "z": 0.8}, {"x": X0 + 68, "y": 4, "z": 0.8}]}]}),
        ("sólido con faldón", {"floorIndex": 0, "level": 0.0, "polygonCoordinates": contorno(75, zs),
                               "skirtType": "SolidBodyWithSkirt", "skirtLevel": 1.0, "ridges": "AllSmooth"}),
    ]
    datos = []
    for nombre, d in casos:
        try:
            e = llamar(c, llamadas, "CreateMeshes", {"meshesData": [d]})["elements"][0]
        except Exception as ex:  # noqa: BLE001
            e = {"error": str(ex)}
        caso = {"nombre": nombre, "enviado": d, "respuesta": e}
        if "elementId" in e:
            ids = [{"elementId": e["elementId"]}]
            caso["caja"] = c.tapir("Get3DBoundingBoxes", {"elements": ids})["boundingBoxes3D"][0]
            caso["detalles"] = c.tapir("GetDetailsOfElements", {"elements": ids})["detailsOfElements"][0]
            det = caso["detalles"].get("details", {})
            print(f"\n{nombre}: caja z {caso['caja'].get('boundingBox3D', {}).get('zMin')}…{caso['caja'].get('boundingBox3D', {}).get('zMax')}"
                  f" piso {caso['detalles'].get('floorIndex')} level {det.get('level')}")
            print("   contorno z", [p.get("z") for p in det.get("polygonCoordinates", [])],
                  "sublines", det.get("sublines"))
        else:
            print(f"\n{nombre}: {e}")
        datos.append(caso)
    creados = restos(c)
    if creados:
        llamar(c, llamadas, "DeleteElements", {"elements": creados})
    print(f"\nBorradas {len(creados)} mallas de prueba.")
    guardar("P14", "; ".join(f"{d['nombre']}: {'ok' if 'caja' in d else 'error'}" for d in datos), {"casos": datos}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
