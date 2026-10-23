"""P12 · Objetos GDL con CreateObjects (Tapir 1.7.1): ¿qué hay en la biblioteca cargada? ¿Dónde queda la caja del
objeto respecto a `coordinates` (origen en una esquina o en el centro)? ¿Respeta `dimensions`, `angle` y `reflected`?
¿Se cambian A, B y ZZYZX con SetGDLParametersOfElements? Se crean en x ≥ 180 (piso 0), se miden y se borran."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402

X_MIN = 179.0
# Los primeros que salen al buscar son macros que no se pueden colocar: se prueban estos.
PREFERIDOS = {"mesa": "Mesa Comedor Rectangular", "silla": "Silla 01", "sofa": "Sofá 01", "cama": "Cama 01",
              "inodoro": "WC"}
BUSCAR = {"mesa": ("mesa", "table"), "silla": ("silla", "chair"), "sofa": ("sofá", "sofa"),
          "cama": ("cama", "bed"), "inodoro": ("inodoro", "wc", "toilet")}


def restos(c):
    el = c.tapir("GetElementsByType", {"elementType": "Object"}).get("elements", [])
    if not el:
        return []
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": el}).get("boundingBoxes3D", [])
    return [e for e, b in zip(el, cajas) if b.get("boundingBox3D", {}).get("xMin", 0) >= X_MIN]


def parametros(c, ids, nombres=("A", "B", "ZZYZX")):
    r = c.tapir("GetGDLParametersOfElements", {"elements": ids})["gdlParametersOfElements"][0]["parameters"]
    return {p["name"]: p.get("value") for p in r if p.get("name") in nombres}


def medir(c, e):
    ids = [{"elementId": e["elementId"]}]
    caja = c.tapir("Get3DBoundingBoxes", {"elements": ids})["boundingBoxes3D"][0].get("boundingBox3D", {})
    det = c.tapir("GetDetailsOfElements", {"elements": ids})["detailsOfElements"][0]
    return {"caja": caja, "detalles": det.get("details", {}), "piso": det.get("floorIndex"), "gdl": parametros(c, ids)}


def principal(c):
    llamadas = []
    viejos = restos(c)
    if viejos:
        llamar(c, llamadas, "DeleteElements", {"elements": viejos})
    partes = c.tapir("GetAvailableLibraryParts", {"filterByTypeId": "Object"})
    lista = partes.get("libraryParts", [])
    print(f"Objetos en la biblioteca: {len(lista)} (sin leer: {partes.get('skippedCount')})")
    candidatos = {}
    for clave, palabras in BUSCAR.items():
        hallados = [p["documentName"] for p in lista
                    if any(w in (p.get("documentName", "") + " " + p.get("fileName", "")).lower() for w in palabras)]
        preferido = PREFERIDOS[clave]
        candidatos[clave] = ([preferido] if preferido in hallados else []) + [h for h in hallados if h != preferido]
        print(f"  {clave}: {len(hallados)} → {candidatos[clave][:15]}")
    casos = []
    x = 180.0
    for clave, hallados in candidatos.items():
        if hallados:
            casos.append((f"{clave} 0°", {"libraryPartName": hallados[0], "coordinates": {"x": x, "y": 0, "z": 0},
                                          "angle": 0.0, "dimensions": {"x": 1.6, "y": 0.8, "z": 0.75}}))
            x += 5
    if candidatos["mesa"]:
        mesa = candidatos["mesa"][0]
        casos.append(("mesa 45°", {"libraryPartName": mesa, "coordinates": {"x": x, "y": 0, "z": 0}, "angle": math.pi / 4,
                                   "dimensions": {"x": 1.6, "y": 0.8, "z": 0.75}}))
        casos.append(("mesa reflejada", {"libraryPartName": mesa, "coordinates": {"x": x + 5, "y": 0, "z": 0},
                                         "angle": 0.0, "reflected": True, "dimensions": {"x": 1.6, "y": 0.8, "z": 0.75}}))
        casos.append(("mesa z 0.5 sin medidas", {"libraryPartName": mesa, "coordinates": {"x": x + 10, "y": 0, "z": 0.5}}))
    datos = []
    for nombre, d in casos:
        e = llamar(c, llamadas, "CreateObjects", {"objectsData": [d]})["elements"][0]
        caso = {"nombre": nombre, "enviado": d, "respuesta": e}
        if "elementId" in e:
            caso.update(medir(c, e))
            if nombre == "mesa 0°":
                llamar(c, llamadas, "SetGDLParametersOfElements", {"elementsWithGDLParameters": [{
                    "elementId": e["elementId"],
                    "gdlParameters": [{"name": "A", "value": 2.0}, {"name": "B", "value": 1.0}, {"name": "ZZYZX", "value": 0.9}]}]})
                caso["trasCambiarGDL"] = medir(c, e)
            b, det = caso["caja"], caso["detalles"]
            print(f"\n{nombre} ({d['libraryPartName']}): caja x {b.get('xMin', 0):.3f}…{b.get('xMax', 0):.3f}"
                  f" y {b.get('yMin', 0):.3f}…{b.get('yMax', 0):.3f} z {b.get('zMin', 0):.3f}…{b.get('zMax', 0):.3f}")
            print("   origen", det.get("origin"), "offset", det.get("offset"), "medidas", det.get("dimensions"),
                  "ángulo", det.get("angle"), "reflejado", det.get("reflected"), "gdl", caso["gdl"])
            if "trasCambiarGDL" in caso:
                b2 = caso["trasCambiarGDL"]["caja"]
                print(f"   tras A=2,B=1,ZZYZX=0.9: caja x {b2.get('xMin', 0):.3f}…{b2.get('xMax', 0):.3f}"
                      f" y {b2.get('yMin', 0):.3f}…{b2.get('yMax', 0):.3f} z {b2.get('zMin', 0):.3f}…{b2.get('zMax', 0):.3f}"
                      f" medidas {caso['trasCambiarGDL']['detalles'].get('dimensions')}")
        else:
            print(nombre, "error", e)
        datos.append(caso)
    creados = restos(c)
    if creados:
        llamar(c, llamadas, "DeleteElements", {"elements": creados})
    print(f"\nBorrados {len(creados)} objetos de prueba.")
    guardar("P12", "; ".join(f"{d['nombre']}: {'ok' if 'caja' in d else 'error'}" for d in datos),
            {"candidatos": candidatos, "objetos": [p.get("documentName") for p in lista], "casos": datos}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
