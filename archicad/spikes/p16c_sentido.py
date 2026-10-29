"""P16c · Borra las tres losas que dejó P16 y repite la sección de fin → inicio abriéndola antes de leer lo que corta.

P16b: GetSectionElements responde «Failed to switch to database» si la sección no es la ventana activa, y
DeleteNavigatorItems no borra hojas de trabajo ni detalles (ni sus clones del Mapa de Vistas).
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402
from p16_vistas import X0, _losa, _todos  # noqa: E402
from p16b_limpieza import _planta  # noqa: E402

LOSAS_P16 = ["EF667D28-0DF7-41EE-AF5B-3D2CFC124262", "EBD336A2-CA7E-4A11-94DA-076171FE551D",
             "22CDA7A0-2D59-4CBE-8265-65314DE0BA60"]


def _ve(c, llamadas, nombre, losas):
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
    item = next(n for n in _todos(arbol) if n.get("name") == nombre)
    llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": item["navigatorItemId"]})
    sec = llamar(c, llamadas, "GetSectionElements", {})
    duenos = {e["ownerElementId"]["guid"].upper() for e in sec.get("sectionElements", [])}
    return sorted(k for k, g in losas.items() if g.upper() in duenos)


def principal(c):
    llamadas, datos = [], {}
    _planta(c, llamadas)
    datos["borrarLosasP16"] = llamar(c, llamadas, "DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in LOSAS_P16]})
    r = llamar(c, llamadas, "CreateSlabs", {"slabsData": [_losa(2.0, 3.0), _losa(-3.0, -2.0)]})
    losas = {k: e["elementId"]["guid"] for k, e in zip("NS", r["elements"])}
    secciones = []
    for clave, ini, fin in (("adelante", 0.0, 4.0), ("atras", 4.0, 0.0)):
        _planta(c, llamadas)
        nombre = f"P16c {clave} {time.strftime('%H%M%S')}"
        s = llamar(c, llamadas, "CreateSections", {"sectionsData": [
            {"startCoordinate": {"x": X0 + ini, "y": 0.0}, "endCoordinate": {"x": X0 + fin, "y": 0.0}, "depth": 5.0,
             "floorIndex": 0, "name": nombre}]})
        secciones.append({"elementId": s["elements"][0]["elementId"]})
        datos[clave] = _ve(c, llamadas, nombre, losas)
        print(f"{clave}: x {ini} → {fin} ve {datos[clave]}")
    _planta(c, llamadas)
    datos["limpiar"] = llamar(c, llamadas, "DeleteElements", {"elements": secciones + [
        {"elementId": {"guid": g}} for g in losas.values()]})
    print("Limpieza:", datos["limpiar"], datos["borrarLosasP16"])
    guardar("P16c", f"adelante ve {datos['adelante']}, atrás ve {datos['atras']}", datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
