"""P16b · Limpia lo que dejó P16 y repite lo que falló porque la ventana activa era la sección.

P16 abrió la sección con ChangeWindow y después CreateSections («Failed to create section») y DeleteElements («Failed to
delete the element») fallaron: hay que volver a la planta antes. Esta prueba vuelve a la Planta baja, borra las losas de
prueba (x ≥ 300) y las secciones «P16 …», repite la sección de fin → inicio y comprueba los ajustes del clon de una sección.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import buscar_nodos, ejecutar, guardar, llamar  # noqa: E402
from p16_vistas import X0, _losa, _resumen, _todos  # noqa: E402

SECCION_P16 = "C1D6C1F2-EB3D-4180-A3E0-C0A1EC2137B3"


def _planta(c, llamadas):
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
    piso = next(n for n in buscar_nodos(arbol, "StoryItem") if n.get("prefix") == "0")
    llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": piso["navigatorItemId"]})


def _p16(c, llamadas, mapa):
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": mapa})["navigatorItemTree"]
    return [n for n in _todos(arbol) if "P16" in n.get("name", "")]


def principal(c):
    llamadas, datos = [], {}
    _planta(c, llamadas)
    # Losas de prueba que quedaron (todas las de x ≥ 300) y las secciones P16
    losas = llamar(c, llamadas, "GetElementsByType", {"elementType": "Slab"}).get("elements", [])
    detalles = llamar(c, llamadas, "GetDetailsOfElements", {"elements": losas}).get("detailsOfElements", []) if losas else []
    sobran = [e for e, d in zip(losas, detalles)
              if min(float(p["x"]) for p in d.get("details", {}).get("polygonCoordinates", [{"x": 0}])) >= X0 - 0.01]
    secciones = [{"elementId": {"guid": SECCION_P16}}]
    datos["borrarLosas"] = llamar(c, llamadas, "DeleteElements", {"elements": sobran}) if sobran else None
    print("Losas de prueba borradas:", len(sobran), datos["borrarLosas"])

    # Repetir la sección de fin → inicio, ya desde la planta
    r = llamar(c, llamadas, "CreateSlabs", {"slabsData": [_losa(2.0, 3.0), _losa(-3.0, -2.0)]})
    nuevas = {k: e["elementId"]["guid"] for k, e in zip("NS", r["elements"])}
    nombre = f"P16b atras {time.strftime('%H%M%S')}"
    s = llamar(c, llamadas, "CreateSections", {"sectionsData": [
        {"startCoordinate": {"x": X0 + 4, "y": 0.0}, "endCoordinate": {"x": X0, "y": 0.0}, "depth": 5.0,
         "floorIndex": 0, "name": nombre}]})
    datos["seccionAtras"] = s
    item = next((n for n in _p16(c, llamadas, "ProjectMap") if n.get("name") == nombre), None)
    if item:
        db = llamar(c, llamadas, "GetDatabaseIdFromNavigatorItemId", {"navigatorItemIds": [{"navigatorItemId": item["navigatorItemId"]}]})
        sec = llamar(c, llamadas, "GetSectionElements", {"databases": [{"databaseId": d["databaseId"]} for d in db["databases"]]})
        duenos = {e["ownerElementId"]["guid"].upper() for e in sec.get("sectionElements", [])}
        datos["atrasVe"] = sorted(k for k, g in nuevas.items() if g.upper() in duenos)
        clon = llamar(c, llamadas, "CloneProjectMapItemToViewMap", {"viewsData": [{"navigatorItemId": item["navigatorItemId"]}]})
        cid = clon["navigatorItems"][0]["navigatorItemId"]
        datos["ajustesClonSeccion"] = llamar(c, llamadas, "GetViewSettings", {"navigatorItemIds": [{"navigatorItemId": cid}]})
        print("Fin → inicio ve:", datos["atrasVe"], "· ajustes del clon:", datos["ajustesClonSeccion"])
    if "elementId" in s["elements"][0]:
        secciones = [*secciones, {"elementId": s["elements"][0]["elementId"]}]
    _planta(c, llamadas)
    datos["borrarPrueba"] = llamar(c, llamadas, "DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in nuevas.values()]})

    # Secciones de prueba: la de P16 (su GUID está en P16.json) y la de ahora
    datos["borrarSecciones"] = llamar(c, llamadas, "DeleteElements", {"elements": secciones})

    # Navegador: primero los clones del Mapa de Vistas, luego hojas y detalles del Mapa del Proyecto
    vistas = _p16(c, llamadas, "PublicViewMap")
    datos["borrarClones"] = llamar(c, llamadas, "DeleteNavigatorItems", {
        "navigatorItemIds": [{"navigatorItemId": n["navigatorItemId"]} for n in vistas]}) if vistas else None
    proyecto = [n for n in _p16(c, llamadas, "ProjectMap") if n["type"] in ("WorksheetDrawingItem", "DetailDrawingItem")]
    datos["borrarHojas"] = llamar(c, llamadas, "DeleteNavigatorItems", {
        "navigatorItemIds": [{"navigatorItemId": n["navigatorItemId"]} for n in proyecto]}) if proyecto else None
    datos["restos"] = [_resumen(n) for n in _p16(c, llamadas, "PublicViewMap") + _p16(c, llamadas, "ProjectMap")]
    print("Restos:", datos["restos"])
    guardar("P16b", f"fin → inicio ve {datos.get('atrasVe')}; restos {len(datos['restos'])}", datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
