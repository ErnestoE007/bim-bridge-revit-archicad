"""P5 · Forma (Morph) con cuerpo.

Crea con CreateMorphs y `body` un prisma triangulado como los que teselará Revit, y lee de
vuelta su tipo de cuerpo. Tapir avisa que bodyType puede volver siempre como sólido; la
comprobación visual (cerrado, sin caras invertidas) la haces tú en la ventana 3D.
"""
from comun import ejecutar, guardar, guid_de, llamar


def payload_morph(sx: float = 2.0, sy: float = 1.0, sz: float = 3.0, x0: float = 10.0) -> dict:
    v = [{"x": x, "y": y, "z": z} for z in (0.0, sz) for y in (0.0, sy) for x in (0.0, sx)]
    # Dos triángulos por cara, con la normal hacia fuera, como sale de TessellateSolidOrShell.
    quads = [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
    tris = [t for a, b, cc, d in quads for t in ([a, b, cc], [a, cc, d])]
    return {"morphsData": [{
        "basePoint": {"x": x0, "y": 0.0, "z": 0.0},
        "floorIndex": 0,
        "body": {"bodyType": "Solid", "isClosed": True, "edgeDefault": "SoftHidden",
                 "vertices": v, "polygons": [{"vertexIds": t} for t in tris]},
    }]}


def principal(c):
    llamadas = []
    r = llamar(c, llamadas, "CreateMorphs", payload_morph())
    guid = guid_de(r)
    det = llamar(c, llamadas, "GetDetailsOfElements", {"elements": [{"elementId": {"guid": guid}}]})
    d = det["detailsOfElements"][0].get("details", {})
    cuerpo = d.get("body", {})
    enviado = payload_morph()["morphsData"][0]["body"]
    datos = {"guid": guid, "bodyTypeDevuelto": cuerpo.get("bodyType"), "isClosedDevuelto": cuerpo.get("isClosed"),
             "verticesEnviados": len(enviado["vertices"]), "verticesDevueltos": len(cuerpo.get("vertices", [])),
             "poligonosEnviados": len(enviado["polygons"]), "poligonosDevueltos": len(cuerpo.get("polygons", []))}
    conclusion = (f"Forma creada ({guid}). bodyType devuelto: {cuerpo.get('bodyType', 'no informado')}, "
                  f"cerrada: {cuerpo.get('isClosed', 'no informado')}, polígonos {datos['poligonosDevueltos']}/{datos['poligonosEnviados']}. "
                  "Revisa en 3D que se vea cerrada y anota el resultado en docs/spikes/P5.md.")
    guardar("P5", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
