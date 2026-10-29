"""P17 · Anotaciones: textos, etiquetas, líneas, arcos y tramas en planta, en una sección y en una hoja de trabajo.

    py -3.11 archicad/spikes/p17_anotaciones.py crear    → crea, relee y deja la sección A-A abierta para mirarla
    py -3.11 archicad/spikes/p17_anotaciones.py borrar   → borra todo lo que creó «crear» (por GUID) y vuelve a la planta

Preguntas: ¿qué piso y qué coordenadas toman? ¿la etiqueta queda asociada a la puerta? ¿qué sistema 2D usa la
sección (x a lo largo de la línea desde el inicio o el fin, y = cota absoluta)? ¿se crean en la hoja de trabajo?
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import RESULTADOS, ejecutar, guardar, llamar  # noqa: E402
from p16_vistas import _todos  # noqa: E402

CREADOS = RESULTADOS / "P17_creados.json"


def _item(c, llamadas, mapa, tipo, nombre=None, prefijo=None):
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": mapa})["navigatorItemTree"]
    return next(n for n in _todos(arbol) if n.get("type") == tipo
                and (nombre is None or n.get("name") == nombre) and (prefijo is None or n.get("prefix") == prefijo))


def _abrir(c, llamadas, item):
    return llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": item["navigatorItemId"]})


def _guids(r):
    return [e["elementId"]["guid"] if "elementId" in e else e for e in r.get("elements", [])]


def _intento(datos, clave, f):
    try:
        datos[clave] = f()
    except Exception as exc:  # noqa: BLE001 - es una prueba: se anota y se sigue
        datos[clave] = {"excepcion": str(exc)}
    print(clave, "→", json.dumps(datos[clave], ensure_ascii=False)[:300])
    return datos[clave]


def _detalles(c, llamadas, guids):
    return llamar(c, llamadas, "GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}} for g in guids if isinstance(g, str)]})


def crear(c):
    llamadas, datos, creados = [], {}, {"planta": [], "seccion": [], "hoja": []}
    planta = _item(c, llamadas, "ProjectMap", "StoryItem", prefijo="0")
    _abrir(c, llamadas, planta)
    # 1 · Planta baja
    r = _intento(datos, "texto", lambda: llamar(c, llamadas, "CreateTexts", {"textsData": [
        {"coordinate": {"x": 1.0, "y": 9.0, "z": 0.0}, "floorIndex": 0, "text": "P17 TEXTO", "height": 3.5,
         "justification": "Left"}]}))
    creados["planta"] += _guids(r) if isinstance(r, dict) else []
    puertas = llamar(c, llamadas, "GetElementsByType", {"elementType": "Door"})["elements"]
    datos["puerta"] = puertas[0]["elementId"]["guid"] if puertas else None
    if puertas:
        r = _intento(datos, "etiqueta", lambda: llamar(c, llamadas, "CreateLabels", {"labelsData": [
            {"parentElementId": puertas[0]["elementId"], "labelClass": "Text", "text": "P17 P1",
             "begCoordinate": {"x": 3.0, "y": -0.8}}]}))
        creados["planta"] += _guids(r) if isinstance(r, dict) else []
        r = _intento(datos, "etiquetaSinTexto", lambda: llamar(c, llamadas, "CreateLabels", {"labelsData": [
            {"parentElementId": puertas[0]["elementId"], "labelClass": "Text", "begCoordinate": {"x": 3.0, "y": -1.6}}]}))
        creados["planta"] += _guids(r) if isinstance(r, dict) else []
    r = _intento(datos, "linea", lambda: llamar(c, llamadas, "CreateLineElements", {"linesData": [
        {"begCoordinate": {"x": 0.0, "y": 10.0}, "endCoordinate": {"x": 2.0, "y": 10.0}, "floorInd": 0}]}))
    creados["planta"] += _guids(r) if isinstance(r, dict) else []
    r = _intento(datos, "arco", lambda: llamar(c, llamadas, "CreateArcs", {"arcsData": [
        {"origin": {"x": 0.0, "y": 10.0}, "radius": 0.9, "begAngle": 0.0, "endAngle": 1.5707963, "floorInd": 0}]}))
    creados["planta"] += _guids(r) if isinstance(r, dict) else []
    r = _intento(datos, "trama", lambda: llamar(c, llamadas, "CreateHatches", {"hatchesData": [
        {"coordinates": [{"x": 3.0, "y": 10.0}, {"x": 3.5, "y": 10.0}, {"x": 3.5, "y": 10.25}, {"x": 3.0, "y": 10.25}],
         "floorInd": 0}]}))
    creados["planta"] += _guids(r) if isinstance(r, dict) else []
    _intento(datos, "detallesPlanta", lambda: _detalles(c, llamadas, creados["planta"]))
    # 2 · Hoja de trabajo «Carpintería»
    hoja = _item(c, llamadas, "ProjectMap", "WorksheetDrawingItem", nombre="Carpintería")
    _intento(datos, "abrirHoja", lambda: _abrir(c, llamadas, hoja))
    for clave, comando, datos_cmd in (
            ("hojaTexto", "CreateTexts", {"textsData": [{"coordinate": {"x": 0.1, "y": -0.2, "z": 0}, "text": "P17 HOJA"}]}),
            ("hojaLinea", "CreateLineElements", {"linesData": [{"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 0.9, "y": 0}}]}),
            ("hojaTrama", "CreateHatches", {"hatchesData": [{"coordinates": [{"x": -0.6, "y": -0.05}, {"x": -0.1, "y": -0.05},
                                                                             {"x": -0.1, "y": 0.2}]}]})):
        r = _intento(datos, clave, lambda comando=comando, datos_cmd=datos_cmd: llamar(c, llamadas, comando, datos_cmd))
        creados["hoja"] += _guids(r) if isinstance(r, dict) else []
    _intento(datos, "detallesHoja", lambda: _detalles(c, llamadas, creados["hoja"]))
    # 3 · Sección A-A: una cruz en (0, 0) y un texto, para ver dónde caen
    seccion = _item(c, llamadas, "ProjectMap", "SectionItem", nombre="A-A")
    _intento(datos, "abrirSeccion", lambda: _abrir(c, llamadas, seccion))
    for clave, comando, datos_cmd in (
            ("seccionTexto", "CreateTexts", {"textsData": [{"coordinate": {"x": 0, "y": 0, "z": 0}, "text": "P17 ORIGEN", "height": 5}]}),
            ("seccionLineaX", "CreateLineElements", {"linesData": [{"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 4, "y": 0}}]}),
            ("seccionLineaY", "CreateLineElements", {"linesData": [{"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 0, "y": 2}}]})):
        r = _intento(datos, clave, lambda comando=comando, datos_cmd=datos_cmd: llamar(c, llamadas, comando, datos_cmd))
        creados["seccion"] += _guids(r) if isinstance(r, dict) else []
    _intento(datos, "detallesSeccion", lambda: _detalles(c, llamadas, creados["seccion"]))
    _intento(datos, "zoom", lambda: llamar(c, llamadas, "FitInWindow", {}))
    CREADOS.write_text(json.dumps(creados), encoding="utf-8")
    guardar("P17", "ver datos", datos, llamadas)


def borrar(c):
    llamadas, datos = [], {}
    creados = json.loads(CREADOS.read_text(encoding="utf-8"))
    ventanas = {"seccion": ("SectionItem", "A-A", None), "hoja": ("WorksheetDrawingItem", "Carpintería", None),
                "planta": ("StoryItem", None, "0")}
    for clave, (tipo, nombre, prefijo) in ventanas.items():
        guids = [g for g in creados[clave] if isinstance(g, str)]
        if not guids:
            continue
        _abrir(c, llamadas, _item(c, llamadas, "ProjectMap", tipo, nombre=nombre, prefijo=prefijo))
        _intento(datos, "borrar_" + clave, lambda guids=guids: llamar(c, llamadas, "DeleteElements", {
            "elements": [{"elementId": {"guid": g}} for g in guids]}))
    guardar("P17_borrar", "ver datos", datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(crear if sys.argv[1:] == ["crear"] else borrar))
