"""P16 · Vistas (Tapir 1.7.1): ¿cómo se clona un piso al Mapa de Vistas, se renombra y se le pone escala? ¿Hacia qué lado
mira una sección creada con CreateSections (izquierda o derecha de inicio → fin) y corta `depth`? ¿Cómo se encuentra la
sección, la hoja de trabajo y el detalle recién creados en el Mapa del Proyecto?

Trabaja en x ≥ 300 con tres losas de prueba y una carpeta «BB P16» del Mapa de Vistas; lo borra todo al final.
- Losa N: 2 a 3 m al norte de la línea (y > 0).
- Losa S: 2 a 3 m al sur.
- Losa L: 7 a 8 m al norte, más allá de la profundidad de 5 m.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import buscar_nodos, ejecutar, guardar, llamar  # noqa: E402

X0 = 300.0
LOSAS = {"N": (2.0, 3.0), "S": (-3.0, -2.0), "L": (7.0, 8.0)}
CARPETA = "BB P16"


def _todos(arbol):
    salida, pila = [], [arbol]
    while pila:
        n = pila.pop()
        salida.append(n)
        pila.extend(h.get("navigatorItem", h) for h in n.get("children", []))
    return salida


def _buscar(c, llamadas, mapa, tipo, nombre):
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": mapa})["navigatorItemTree"]
    return [n for n in buscar_nodos(arbol, tipo) if n.get("name") == nombre]


def _resumen(n):
    return {k: n.get(k) for k in ("type", "name", "uiId", "prefix", "customName", "isIndependent", "sourceNavigatorItemId")}


def _losa(y0, y1):
    return {"level": 0.0, "thickness": 0.3, "floorIndex": 0, "polygonCoordinates": [
        {"x": X0 + 1, "y": y0}, {"x": X0 + 3, "y": y0}, {"x": X0 + 3, "y": y1}, {"x": X0 + 1, "y": y1}]}


def _seccion(c, llamadas, datos, clave, inicio, fin, losas):
    nombre = f"P16 {clave} {time.strftime('%H%M%S')}"
    r = llamar(c, llamadas, "CreateSections", {"sectionsData": [
        {"startCoordinate": {"x": X0 + inicio, "y": 0.0}, "endCoordinate": {"x": X0 + fin, "y": 0.0},
         "depth": 5.0, "floorIndex": 0, "name": nombre}]})
    caso = {"respuesta": r["elements"][0], "nombre": nombre}
    items = _buscar(c, llamadas, "ProjectMap", "SectionItem", nombre)
    caso["itemsConEseNombre"] = [_resumen(n) for n in items]
    if not items:
        arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
        caso["seccionesDelMapa"] = [_resumen(n) for n in buscar_nodos(arbol, "SectionItem")]
        datos[clave] = caso
        print(clave, "no aparece en el Mapa del Proyecto:", caso["seccionesDelMapa"])
        return r, None
    item = items[0]["navigatorItemId"]
    llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": item})
    db = llamar(c, llamadas, "GetDatabaseIdFromNavigatorItemId", {"navigatorItemIds": [{"navigatorItemId": item}]})
    caso["database"] = db
    bases = [{"databaseId": d["databaseId"]} for d in db.get("databases", []) if "databaseId" in d]
    sec = llamar(c, llamadas, "GetSectionElements", {"databases": bases} if bases else {})
    duenos = {e["ownerElementId"]["guid"].upper() for e in sec.get("sectionElements", [])}
    caso["losasVistas"] = sorted(k for k, g in losas.items() if g.upper() in duenos)
    caso["ajustes"] = llamar(c, llamadas, "GetViewSettings", {"navigatorItemIds": [{"navigatorItemId": item}]})
    datos[clave] = caso
    print(f"{clave}: inicio x={inicio}, fin x={fin} → ve las losas {caso['losasVistas']}")
    return r, item


def principal(c):
    llamadas, datos = [], {}
    # Losas de prueba
    r = llamar(c, llamadas, "CreateSlabs", {"slabsData": [_losa(*v) for v in LOSAS.values()]})
    losas = {k: e["elementId"]["guid"] for k, e in zip(LOSAS, r["elements"])}

    # 1 · Planta: clonar el piso 0 en una carpeta del Mapa de Vistas, renombrar y poner escala
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
    piso = next(n for n in buscar_nodos(arbol, "StoryItem") if n.get("prefix") == "0")
    datos["piso"] = _resumen(piso)
    carpeta = llamar(c, llamadas, "CreateViewMapFolder", {"folderName": CARPETA})["navigatorItemId"]
    clon = llamar(c, llamadas, "CloneProjectMapItemToViewMap", {"viewsData": [
        {"navigatorItemId": piso["navigatorItemId"], "parentNavigatorItemId": carpeta}]})["navigatorItems"][0]
    datos["clon"] = clon
    clon_id = clon["navigatorItemId"]
    datos["renombrar"] = llamar(c, llamadas, "RenameNavigatorItem", {"navigatorItemId": clon_id, "newName": "P16 Planta baja"})
    datos["ajustesAntes"] = llamar(c, llamadas, "GetViewSettings", {"navigatorItemIds": [{"navigatorItemId": clon_id}]})
    datos["setEscala"] = llamar(c, llamadas, "SetViewSettings", {"navigatorItemIdsWithViewSettings": [
        {"navigatorItemId": clon_id, "viewSettings": {"drawingScale": 50}}]})
    datos["ajustesDespues"] = llamar(c, llamadas, "GetViewSettings", {"navigatorItemIds": [{"navigatorItemId": clon_id}]})
    vistas = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "PublicViewMap"})["navigatorItemTree"]
    datos["carpetaEnMapa"] = [_resumen(n) for n in _todos(vistas) if n.get("name", "").startswith(("BB P16", "P16"))]
    datos["nombrePiso"] = [_resumen(n) for n in buscar_nodos(
        llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"], "StoryItem")
        if n["navigatorItemId"]["guid"] == piso["navigatorItemId"]["guid"]]
    print("Planta:", datos["ajustesDespues"], "· ¿el piso cambió de nombre?", datos["nombrePiso"])

    # 2 · Secciones en los dos sentidos
    secciones, items = [], []
    for clave, ini, fin in (("adelante", 0.0, 4.0), ("atras", 4.0, 0.0)):
        r, item = _seccion(c, llamadas, datos, clave, ini, fin, losas)
        secciones += [e for e in r["elements"] if "elementId" in e]
        if item:
            items.append(item)
    if items:
        clones = llamar(c, llamadas, "CloneProjectMapItemToViewMap", {"viewsData": [
            {"navigatorItemId": items[0], "parentNavigatorItemId": carpeta}]})
        datos["clonSeccion"] = clones
        cid = clones["navigatorItems"][0].get("navigatorItemId")
        if cid:
            datos["renombrarSeccion"] = llamar(c, llamadas, "RenameNavigatorItem", {"navigatorItemId": cid, "newName": "P16 Sección A-A"})
            datos["escalaSeccion"] = llamar(c, llamadas, "SetViewSettings", {"navigatorItemIdsWithViewSettings": [
                {"navigatorItemId": cid, "viewSettings": {"drawingScale": 50}}]})

    # 3 · Hoja de trabajo y detalle independientes, y su clon
    sufijo = time.strftime("%H%M%S")
    hojas = {}
    for comando, clave, tipo in (("CreateWorksheets", "worksheetsData", "WorksheetDrawingItem"),
                                 ("CreateDetails", "detailsData", "DetailDrawingItem")):
        nombre = f"P16 {tipo[:6]} {sufijo}"
        r = llamar(c, llamadas, comando, {clave: [{"name": nombre, "referenceId": f"P16-{tipo[:3]}-{sufijo}"}]})
        encontrados = _buscar(c, llamadas, "ProjectMap", tipo, nombre)
        hojas[tipo] = {"respuesta": r, "items": [_resumen(n) for n in encontrados]}
        if encontrados:
            cl = llamar(c, llamadas, "CloneProjectMapItemToViewMap", {"viewsData": [
                {"navigatorItemId": encontrados[0]["navigatorItemId"], "parentNavigatorItemId": carpeta}]})
            hojas[tipo]["clon"] = cl
            hojas[tipo]["itemId"] = encontrados[0]["navigatorItemId"]
    datos["hojas"] = hojas
    print("Hojas:", {k: len(v["items"]) for k, v in hojas.items()})

    # Limpieza
    llamar(c, llamadas, "DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in losas.values()]
                                            + [{"elementId": e["elementId"]} for e in secciones]})
    borrar = [{"navigatorItemId": carpeta}] + [{"navigatorItemId": h["itemId"]} for h in hojas.values() if "itemId" in h]
    datos["borrarNavegador"] = llamar(c, llamadas, "DeleteNavigatorItems", {"navigatorItemIds": borrar})
    vistas = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "PublicViewMap"})["navigatorItemTree"]
    proyecto = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
    datos["restos"] = [_resumen(n) for n in _todos(vistas) + _todos(proyecto) if "P16" in n.get("name", "")]
    print("Restos tras limpiar:", datos["restos"])
    vistos = {k: datos.get(k, {}).get("losasVistas") for k in ("adelante", "atras")}
    guardar("P16", f"secciones: {vistos}; escala releída {datos['ajustesDespues']['viewSettings'][0].get('drawingScale')}",
            datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
