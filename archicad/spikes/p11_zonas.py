"""P11 · Zonas con CreateZones (Tapir 1.7.1): ¿qué área, altura y cota da una zona manual? ¿Usa el favorito?
¿Qué propiedades de área hay? Se crean en x ≥ 160 (piso 0), se miden y se borran."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402

X_MIN = 159.0
CLAVES = ("área", "area", "altura", "height", "perímetro", "perimeter", "volumen", "volume", "zona", "zone",
          "nombre", "número", "categor", "cota", "elevation")


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


def restos(c):
    el = c.tapir("GetElementsByType", {"elementType": "Zone"}).get("elements", [])
    if not el:
        return []
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": el}).get("boundingBoxes3D", [])
    return [e for e, b in zip(el, cajas) if b.get("boundingBox3D", {}).get("xMin", 0) >= X_MIN]


def principal(c):
    llamadas = []
    viejos = restos(c)
    if viejos:
        llamar(c, llamadas, "DeleteElements", {"elements": viejos})
    cats = c.tapir("GetAttributesByType", {"attributeType": "ZoneCategory"})["attributes"]
    print("Categorías:", [x["name"] for x in cats])
    favs = c.tapir("GetFavoritesByType", {"elementType": "Zone"})
    print("Favoritos de zona:", json.dumps(favs, ensure_ascii=False)[:400])
    cat = cats[0]["attributeId"]
    stories = c.tapir("GetStories")["stories"]
    print("Pisos:", [(s.get("index"), s.get("name"), s.get("level")) for s in stories])
    casos = [
        ("A manual 4x3", {"name": "Prueba A", "numberStr": "P-A", "categoryAttributeId": cat, "floorIndex": 0,
                          "stampPosition": {"x": 162, "y": 1.5}, "geometry": {"polygonCoordinates": rect(160, 0, 164, 3)}}),
        ("B manual piso 1", {"name": "Prueba B", "numberStr": "P-B", "categoryAttributeId": cat, "floorIndex": 1,
                             "stampPosition": {"x": 167, "y": 1.5}, "geometry": {"polygonCoordinates": rect(165, 0, 169, 3)}}),
    ]
    nombres_fav = [f for f in (favs.get("favorites") or []) if isinstance(f, str)]
    if nombres_fav:
        casos.append(("C favorito " + nombres_fav[0], {"name": "Prueba C", "numberStr": "P-C", "categoryAttributeId": cat,
                     "floorIndex": 0, "favoriteName": nombres_fav[0], "stampPosition": {"x": 172, "y": 1.5},
                     "geometry": {"polygonCoordinates": rect(170, 0, 174, 3)}}))
    todas = c.tapir("GetAllProperties", {}).get("properties", [])
    print("propiedades totales", len(todas), json.dumps(todas[:2], ensure_ascii=False)[:400])
    print("grupos", sorted({p.get("propertyGroupName", "") for p in todas}))
    props = [p for p in todas if p.get("propertyType") == "StaticBuiltIn"
             and any(k in (p.get("propertyGroupName", "") + " " + p.get("propertyName", "")).lower() for k in ("zona", "zone"))]
    props += [p for p in todas if p.get("propertyGroupName", "").lower() in ("general", "elemento general", "geometría general")]
    datos = []
    for nombre, d in casos:
        e = llamar(c, llamadas, "CreateZones", {"zonesData": [d]})["elements"][0]
        caso = {"nombre": nombre, "enviado": d, "respuesta": e}
        if "elementId" in e:
            ids = [{"elementId": e["elementId"]}]
            caso["caja"] = c.tapir("Get3DBoundingBoxes", {"elements": ids})["boundingBoxes3D"][0]
            caso["detalles"] = c.tapir("GetDetailsOfElements", {"elements": ids})["detailsOfElements"][0]
            v = c.tapir("GetPropertyValuesOfElements",
                        {"elements": ids, "properties": [{"propertyId": p["propertyId"]} for p in props]})
            caso["propiedades"] = {}
            pv = v["propertyValuesForElements"][0]
            for p, x in zip(props, pv.get("propertyValues", [])):
                val = (x.get("propertyValue") or {}).get("value")
                if val not in (None, "", []):
                    caso["propiedades"][f"{p.get('propertyName') or p.get('name')} [{p['propertyId']['guid']}]"] = val
            b = caso["caja"].get("boundingBox3D", {})
            det = caso["detalles"].get("details", {})
            print(f"\n{nombre}: caja z {b.get('zMin', 0):.3f}…{b.get('zMax', 0):.3f} · zCoordinate {det.get('zCoordinate')}"
                  f" · piso {caso['detalles'].get('floorIndex')}")
            for k, val in caso["propiedades"].items():
                print("   ", k, "=", val)
        else:
            print(nombre, "error", e)
        datos.append(caso)
    creados = restos(c)
    if creados:
        llamar(c, llamadas, "DeleteElements", {"elements": creados})
    guardar("P11", "; ".join(f"{d['nombre']}: {'ok' if 'caja' in d else 'error'}" for d in datos), {"casos": datos},
            llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
