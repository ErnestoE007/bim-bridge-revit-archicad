"""P4 · Lado exterior del muro.

Dibuja un muro de (0,0) a (5,0) con cada línea de referencia y espesor 0,30 m, y mide hacia
qué lado de la línea de inicio→fin queda el cuerpo del muro. De ahí sale la regla de volteo
que usará la Fase 5 para traducir WALL_KEY_REF_PARAM + Wall.Flipped.
"""
from comun import ejecutar, guardar, guid_de, llamar

ESPESOR = 0.30
LINEAS = ["Outside", "Center", "Inside"]


def payload_muros(y0: float = 0.0, separacion: float = 2.0) -> dict:
    return {"wallsData": [
        {
            "begCoordinate": {"x": 0.0, "y": y0 + i * separacion},
            "endCoordinate": {"x": 5.0, "y": y0 + i * separacion},
            "floorIndex": 0, "zCoordinate": 0.0, "height": 3.0,
            "structureType": "Basic", "thickness": ESPESOR,
            "referenceLineLocation": linea,
        }
        for i, linea in enumerate(LINEAS)
    ]}


def lado_del_cuerpo(poligono: list[dict], y_linea: float) -> str:
    """'izquierda' si el cuerpo queda en +Y (a la izquierda yendo de inicio a fin)."""
    ys = [p["y"] - y_linea for p in poligono]
    arriba, abajo = max(ys), -min(ys)
    if abs(arriba - abajo) < 1e-3:
        return "centrado"
    return "izquierda" if arriba > abajo else "derecha"


def principal(c):
    llamadas = []
    payload = payload_muros()
    r = llamar(c, llamadas, "CreateWalls", payload)
    ids = [{"elementId": {"guid": guid_de({"elements": [e]})}} for e in r["elements"]]
    det = llamar(c, llamadas, "GetDetailsOfElements", {"elements": ids})
    datos = {}
    for muro, d in zip(payload["wallsData"], det["detailsOfElements"]):
        y = muro["begCoordinate"]["y"]
        poligonos = d.get("floorPlanPolygons") or []
        lado = lado_del_cuerpo(poligonos[0]["coordinates"], y) if poligonos else "sin polígono"
        datos[muro["referenceLineLocation"]] = {"ladoDelCuerpo": lado, "flipped": d.get("details", {}).get("flipped")}
    outside = datos.get("Outside", {}).get("ladoDelCuerpo")
    exterior = {"izquierda": "derecha", "derecha": "izquierda"}.get(outside, "?")
    conclusion = (f"Con referenceLineLocation=Outside el cuerpo queda a la {outside} del sentido inicio→fin, "
                  f"así que la cara exterior queda a la {exterior}.")
    guardar("P4", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
