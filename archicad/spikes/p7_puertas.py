"""P7 · Puertas en Archicad: dónde caen y hacia dónde abren.

Dibuja, lejos del modelo (x ≥ 100), un muro recto de (100,0) a (106,0) con «Outside» (cuerpo hacia +Y,
cara exterior en y=0) y cuatro puertas con las cuatro combinaciones de oSide y reflected; además un muro
curvo antihorario de radio 3 con una puerta a centerOffset=1. Lee de vuelta los detalles y las cajas 3D:
la caja dice dónde cae cada puerta (¿centerOffset se mide desde el inicio? ¿en arco o en cuerda?). Hacia
dónde abre cada una se mira en la planta. Los GUID quedan en P7.json para borrarlo todo con p7_borrar.py.
"""
import math

from comun import ejecutar, guardar, guid_de, llamar

COMBINACIONES = [(False, False), (True, False), (False, True), (True, True)]  # (oSide, reflected)
OFFSETS = [1.0, 2.5, 4.0, 5.5]


def payload_muros() -> dict:
    return {"wallsData": [
        {"begCoordinate": {"x": 100.0, "y": 0.0}, "endCoordinate": {"x": 106.0, "y": 0.0},
         "floorIndex": 0, "zCoordinate": 0.0, "height": 3.0, "structureType": "Basic", "thickness": 0.30,
         "referenceLineLocation": "Outside", "offset": 0.0},
        {"begCoordinate": {"x": 113.0, "y": 0.0}, "endCoordinate": {"x": 110.0, "y": 3.0}, "arcAngle": math.pi / 2,
         "floorIndex": 0, "zCoordinate": 0.0, "height": 3.0, "structureType": "Basic", "thickness": 0.30,
         "referenceLineLocation": "Outside", "offset": 0.0},
    ]}


def payload_puertas(recto: str, curvo: str) -> dict:
    datos = [{"ownerWallId": {"guid": recto}, "centerOffset": d, "width": 0.9, "height": 2.1,
              "oSide": o, "reflected": r} for d, (o, r) in zip(OFFSETS, COMBINACIONES)]
    datos.append({"ownerWallId": {"guid": curvo}, "centerOffset": 1.0, "width": 0.9, "height": 2.1})
    return {"doorsData": datos}


def borrar_restos(c, llamadas: list) -> int:
    """Borra los muros de prueba que hayan quedado de una ejecución anterior (todo muro con x ≥ 99 en ambos
    extremos; el Caso Patrón está entre x=0 y x=20). Archicad borra las puertas junto con su muro."""
    muros = c.tapir("GetElementsByType", {"elementType": "Wall"}).get("elements", [])
    if not muros:
        return 0
    det = c.tapir("GetDetailsOfElements", {"elements": muros}).get("detailsOfElements", [])
    restos = [m for m, d in zip(muros, det)
              if min(d.get("details", {}).get("begCoordinate", {}).get("x", 0),
                     d.get("details", {}).get("endCoordinate", {}).get("x", 0)) >= 99.0]
    if restos:
        llamar(c, llamadas, "DeleteElements", {"elements": restos})
    return len(restos)


def principal(c):
    llamadas = []
    n = borrar_restos(c, llamadas)
    if n:
        print(f"Borrados {n} muros de prueba de una ejecución anterior.")
    muros = llamar(c, llamadas, "CreateWalls", payload_muros())
    recto, curvo = (guid_de({"elements": [e]}) for e in muros["elements"])
    puertas = llamar(c, llamadas, "CreateDoors", payload_puertas(recto, curvo))
    ids = [{"elementId": {"guid": guid_de({"elements": [e]})}} for e in puertas["elements"]]
    det = llamar(c, llamadas, "GetDetailsOfElements", {"elements": ids})
    cajas = llamar(c, llamadas, "Get3DBoundingBoxes", {"elements": ids})
    datos = {"muros": [recto, curvo], "puertas": []}
    for i, (d, caja) in enumerate(zip(det["detailsOfElements"], cajas["boundingBoxes3D"])):
        b = caja.get("boundingBox3D", {})
        centro = ((b.get("xMin", 0) + b.get("xMax", 0)) / 2, (b.get("yMin", 0) + b.get("yMax", 0)) / 2)
        fila = {"guid": ids[i]["elementId"]["guid"], "detalles": d.get("details"), "caja": b,
                "centroCaja": [round(centro[0], 4), round(centro[1], 4)]}
        if i < 4:
            fila["oSide"], fila["reflected"] = COMBINACIONES[i]
        else:
            ang = math.atan2(centro[1], centro[0] - 110.0)
            fila["anguloDesdeElInicio"] = round(math.degrees(ang), 2)
            fila["siEsArcoEnR3"] = round(math.degrees(1.0 / 3.0), 2)
        datos["puertas"].append(fila)
    datos["favoritosPuerta"] = llamar(c, llamadas, "GetFavoritesByType", {"elementType": "Door"}).get("favorites")
    datos["favoritosVentana"] = llamar(c, llamadas, "GetFavoritesByType", {"elementType": "Window"}).get("favorites")
    xs = [p["centroCaja"][0] for p in datos["puertas"][:4]]
    conclusion = (f"Centros en x={xs} para centerOffset={OFFSETS} (inicio en x=100). "
                  f"Puerta en curvo a {datos['puertas'][4].get('anguloDesdeElInicio')}° "
                  f"(arco en r=3 daría {datos['puertas'][4].get('siEsArcoEnR3')}°). El sentido de apertura se mira en planta.")
    guardar("P7", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
