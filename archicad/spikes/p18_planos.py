"""P18 · Planos: subconjuntos, Planos, Planos Maestros, datos del cajetín y dibujos recortados.

    py -3.11 archicad/spikes/p18_planos.py crear    → crea un subconjunto «P18», un Plano con 5 dibujos y los relee
    py -3.11 archicad/spikes/p18_planos.py borrar   → borra lo que creó «crear» (dibujos, Plano, subconjunto)

Preguntas: ¿qué Planos Maestros y campos de cajetín trae la plantilla? ¿cómo se relacionan pos, bounds, modelOffset y
clipPolygon (y en qué coordenadas va el recorte de una sección)? ¿se mueve un dibujo con SetDetailsOfElements? ¿cómo se
borran dibujos, Planos y subconjuntos?
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import RESULTADOS, ejecutar, guardar, llamar  # noqa: E402
from p16_vistas import _todos  # noqa: E402

CREADOS = RESULTADOS / "P18_creados.json"
RECORTE = [{"x": 0.0, "y": 0.0}, {"x": 12.0, "y": 0.0}, {"x": 12.0, "y": 10.0}, {"x": 0.0, "y": 10.0}]


def _arbol(c, llamadas, mapa):
    return _todos(llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": mapa})["navigatorItemTree"])


def _intento(datos, clave, f):
    try:
        datos[clave] = f()
    except Exception as exc:  # noqa: BLE001 - es una prueba: se anota y se sigue
        datos[clave] = {"excepcion": str(exc)}
    print(clave, "→", json.dumps(datos[clave], ensure_ascii=False)[:400])
    return datos[clave]


def _resumen(n):
    return {k: n.get(k) for k in ("type", "name", "uiId", "prefix")} | {"guid": n["navigatorItemId"]["guid"]}


def _detalle(c, llamadas, guid):
    r = llamar(c, llamadas, "GetDetailsOfElements", {"elements": [{"elementId": {"guid": guid}}]})
    return r["detailsOfElements"][0]


def crear(c):
    llamadas, datos, creados = [], {}, {"dibujos": []}
    libro = _arbol(c, llamadas, "LayoutBook")
    datos["libro"] = [_resumen(n) for n in libro]
    print("Libro de Planos:", json.dumps(datos["libro"], ensure_ascii=False)[:1500])
    _intento(datos, "esquemaCajetin", lambda: llamar(c, llamadas, "GetLayoutCustomScheme"))
    maestros = [n for n in libro if n.get("type") == "MasterLayoutItem"]
    planos = [n for n in libro if n.get("type") == "LayoutItem"]
    if planos:
        _intento(datos, "ajustesPlanoExistente", lambda: llamar(c, llamadas, "GetLayoutSettings", {
            "layoutDatabaseIds": [{"navigatorItemId": planos[0]["navigatorItemId"]}]}))

    raiz = next((n for n in libro if n.get("type") == "BookItem"), libro[0])
    sub = _intento(datos, "subconjunto", lambda: llamar(c, llamadas, "CreateLayoutSubset", {"subsetsData": [{
        "name": "P18 subconjunto", "parentNavigatorItemId": raiz["navigatorItemId"], "customNumbering": True,
        "customNumber": "P18", "addOwnPrefix": True, "ownPrefix": "P18-", "numberingStyle": "1"}]}))
    sub_id = (sub.get("navigatorItems") or [{}])[0].get("navigatorItemId") if isinstance(sub, dict) else None
    creados["subconjunto"] = sub_id

    datos_plano = {"layoutName": "P18 prueba", "layoutParameters": {
        "horizontalSize": 0.841, "verticalSize": 0.594, "leftMargin": 0.0, "topMargin": 0.0, "rightMargin": 0.0,
        "bottomMargin": 0.0, "customLayoutNumbering": True, "customLayoutNumber": "A-918"}}
    if maestros:
        datos_plano["masterNavigatorItemId"] = maestros[0]["navigatorItemId"]
    else:
        datos_plano["masterLayoutName"] = "P18 maestro"
    if sub_id:
        datos_plano["parentNavigatorItemId"] = sub_id
    lay = _intento(datos, "plano", lambda: llamar(c, llamadas, "CreateLayout", {"layoutsData": [datos_plano]}))
    db = lay["databases"][0]["databaseId"]
    creados["planoDb"] = db
    _intento(datos, "ajustesPlano", lambda: llamar(c, llamadas, "GetLayoutSettings", {"layoutDatabaseIds": [{"databaseId": db}]}))
    esquema = datos.get("esquemaCajetin", {}).get("customScheme") or []
    if esquema:
        _intento(datos, "cajetin", lambda: llamar(c, llamadas, "SetLayoutSettings", {"layoutsData": [{
            "layoutDatabaseId": db, "customData": [{"customSchemeKey": esquema[0]["customSchemeKey"],
                                                    "customSchemeValue": "P18 valor"}]}]}))
        _intento(datos, "ajustesPlano2", lambda: llamar(c, llamadas, "GetLayoutSettings", {"layoutDatabaseIds": [{"databaseId": db}]}))

    vistas = _arbol(c, llamadas, "PublicViewMap")
    planta = next(n for n in vistas if n.get("type") == "StoryItem" and "Planta baja" in (n.get("name") or ""))
    seccion = next((n for n in vistas if n.get("type") == "SectionItem"), None)
    datos["planta"], datos["seccion"] = _resumen(planta), seccion and _resumen(seccion)

    def dibujo(clave, item, **extra):
        d = {"navigatorItemId": item["navigatorItemId"], "layoutDatabaseId": db, "drawingScale": 100, "angle": 0.0,
             "name": "P18 " + clave} | extra
        r = _intento(datos, clave, lambda: llamar(c, llamadas, "CreateDrawings", {"drawingsData": [d]}))
        e = (r.get("elements") or [{}])[0] if isinstance(r, dict) else {}
        if "elementId" in e:
            g = e["elementId"]["guid"]
            creados["dibujos"].append(g)
            _intento(datos, clave + "_detalle", lambda: _detalle(c, llamadas, g))
            return g
        return None

    dibujo("plantaLibre", planta, position={"x": 0.05, "y": 0.05})
    g = dibujo("plantaRecortada", planta, position={"x": 0.30, "y": 0.05}, clipPolygon=RECORTE)
    dibujo("plantaRecortadaOffset", planta, position={"x": 0.30, "y": 0.30}, clipPolygon=RECORTE,
           modelOffset={"x": 0.0, "y": 0.0})
    if seccion:
        dibujo("seccionLibre", seccion, position={"x": 0.55, "y": 0.05})
        dibujo("seccionRecortada", seccion, position={"x": 0.55, "y": 0.30},
               clipPolygon=[{"x": 0.0, "y": -1.0}, {"x": 10.0, "y": -1.0}, {"x": 10.0, "y": 5.0}, {"x": 0.0, "y": 5.0}])
    if g:
        _intento(datos, "mover", lambda: llamar(c, llamadas, "SetDetailsOfElements", {"elementsWithDetails": [{
            "elementId": {"guid": g}, "details": {"typeSpecificDetails": {"pos": {"x": 0.31, "y": 0.07}}}}]}))
        _intento(datos, "plantaRecortada_movida", lambda: _detalle(c, llamadas, g))
    _intento(datos, "libroDespues", lambda: [_resumen(n) for n in _arbol(c, llamadas, "LayoutBook")])
    CREADOS.write_text(json.dumps(creados, ensure_ascii=False, indent=1), encoding="utf-8")
    guardar("P18", "Ver datos: libro, esquemaCajetin, plano, dibujos y sus detalles.", datos, llamadas)


def borrar(c):
    llamadas, datos = [], {}
    creados = json.loads(CREADOS.read_text(encoding="utf-8"))
    elementos = [{"elementId": {"guid": g}} for g in creados["dibujos"]]
    if elementos:
        _intento(datos, "borrarDibujosSinVentana", lambda: llamar(c, llamadas, "DeleteElements", {"elements": elementos}))
    plano = next((n for n in _arbol(c, llamadas, "LayoutBook") if n.get("type") == "LayoutItem"
                  and "P18" in (n.get("name") or "")), None)
    if plano:
        if elementos:
            _intento(datos, "abrirPlano", lambda: llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": plano["navigatorItemId"]}))
            _intento(datos, "borrarDibujosEnPlano", lambda: llamar(c, llamadas, "DeleteElements", {"elements": elementos}))
        _intento(datos, "borrarPlano", lambda: llamar(c, llamadas, "DeleteNavigatorItems", {"navigatorItemIds": [{"navigatorItemId": plano["navigatorItemId"]}]}))
    sub = next((n for n in _arbol(c, llamadas, "LayoutBook") if n.get("name") == "P18 subconjunto"), None)
    if sub:
        _intento(datos, "borrarSubconjunto", lambda: llamar(c, llamadas, "DeleteNavigatorItems", {
            "navigatorItemIds": [{"navigatorItemId": sub["navigatorItemId"]}]}))
    _intento(datos, "libroDespues", lambda: [_resumen(n) for n in _arbol(c, llamadas, "LayoutBook")])
    guardar("P18_borrar", "Ver datos: qué se pudo borrar y cómo.", datos, llamadas)


def _cruz(x, y, d=0.01):
    return [{"begCoordinate": {"x": x - d, "y": y}, "endCoordinate": {"x": x + d, "y": y}},
            {"begCoordinate": {"x": x, "y": y - d}, "endCoordinate": {"x": x, "y": y + d}}]


def medir(c):
    """Plano A1 de verdad (tamaños en mm), dentro del subconjunto, con cruces 2D donde deberían caer las esquinas."""
    llamadas, datos, creados = [], {}, {"dibujos": []}
    libro = _arbol(c, llamadas, "LayoutBook")
    sub = next((n for n in libro if n.get("name") == "P18 subconjunto"), None)
    if sub is None:
        raiz = next(n for n in libro if n.get("type") == "BookItem")
        _intento(datos, "subconjunto", lambda: llamar(c, llamadas, "CreateLayoutSubset", {"subsetsData": [{
            "name": "P18 subconjunto", "parentNavigatorItemId": raiz["navigatorItemId"]}]}))
        sub = next(n for n in _arbol(c, llamadas, "LayoutBook") if n.get("name") == "P18 subconjunto")
    maestro = next(n for n in libro if n.get("type") == "MasterLayoutItem" and n.get("name") == "A1 Horizontal")
    lay = _intento(datos, "plano", lambda: llamar(c, llamadas, "CreateLayout", {"layoutsData": [{
        "layoutName": "P18 medir", "masterNavigatorItemId": maestro["navigatorItemId"],
        "parentNavigatorItemId": sub["navigatorItemId"], "layoutParameters": {
            "horizontalSize": 841, "verticalSize": 594, "leftMargin": 10, "topMargin": 10, "rightMargin": 10,
            "bottomMargin": 10, "customLayoutNumbering": True, "customLayoutNumber": "A-919"}}]}))
    db = lay["databases"][0]["databaseId"]
    _intento(datos, "ajustesPlano", lambda: llamar(c, llamadas, "GetLayoutSettings", {"layoutDatabaseIds": [{"databaseId": db}]}))
    libro = _arbol(c, llamadas, "LayoutBook")
    plano = next(n for n in libro if n.get("type") == "LayoutItem" and "P18 medir" in (n.get("name") or ""))
    datos["dondeQuedo"] = [_resumen(n) for n in libro if n.get("name") in ("P18 subconjunto",) or "P18" in (n.get("name") or "")]
    _intento(datos, "abrirPlano", lambda: llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": plano["navigatorItemId"]}))
    vistas = _arbol(c, llamadas, "PublicViewMap")
    planta = next(n for n in vistas if n.get("type") == "StoryItem" and "Planta baja" in (n.get("name") or ""))
    seccion = next((n for n in vistas if n.get("type") == "SectionItem"), None)

    def dibujo(clave, item, **extra):
        d = {"navigatorItemId": item["navigatorItemId"], "layoutDatabaseId": db, "drawingScale": 100, "angle": 0.0,
             "name": "P18 " + clave} | extra
        r = _intento(datos, clave, lambda: llamar(c, llamadas, "CreateDrawings", {"drawingsData": [d]}))
        e = (r.get("elements") or [{}])[0] if isinstance(r, dict) else {}
        if "elementId" in e:
            creados["dibujos"].append(e["elementId"]["guid"])
            _intento(datos, clave + "_detalle", lambda: _detalle(c, llamadas, e["elementId"]["guid"]))

    # P18c: el recorte va en coordenadas absolutas del Plano (m) y el origen del modelo cae en position − mín(recorte)
    # (hipótesis de P18b). Casa del Caso Patrón: muros de (0,0) a (12,8).
    def marco(x0, y0, x1, y1):
        return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]

    dibujo("A_formula", planta, position={"x": 0.11 + 0.10, "y": 0.11 + 0.10}, clipPolygon=marco(0.10, 0.10, 0.26, 0.23))
    dibujo("A2_fijado", planta, position={"x": 0.40, "y": 0.10}, clipPolygon=marco(0.40, 0.10, 0.56, 0.23))
    g = creados["dibujos"][-1] if len(creados["dibujos"]) == 2 else None
    if g:
        _intento(datos, "A2_mover", lambda: llamar(c, llamadas, "SetDetailsOfElements", {"elementsWithDetails": [{
            "elementId": {"guid": g}, "details": {"typeSpecificDetails": {"pos": {"x": 0.41, "y": 0.11}}}}]}))
        _intento(datos, "A2_detalle2", lambda: _detalle(c, llamadas, g))
    if seccion:
        dibujo("C_formula", seccion, position={"x": 0.11 + 0.10, "y": 0.31 + 0.30}, clipPolygon=marco(0.10, 0.30, 0.26, 0.37))
    lineas = (_cruz(0.11, 0.11, 0.005) + _cruz(0.23, 0.19, 0.005) + _cruz(0.41, 0.11, 0.005) + _cruz(0.53, 0.19, 0.005)
              + _cruz(0.11, 0.31, 0.005))
    r = _intento(datos, "cruces", lambda: llamar(c, llamadas, "CreateLineElements", {"linesData": lineas}))
    creados["dibujos"] += [e["elementId"]["guid"] for e in r.get("elements", []) if "elementId" in e] if isinstance(r, dict) else []
    CREADOS.write_text(json.dumps(creados, ensure_ascii=False, indent=1), encoding="utf-8")
    guardar("P18c", "Recorte en papel (modelo/100). Cruces: marco A (0,10;0,10)-(0,26;0,23), origen (0,11;0,11); B (0,40;0,10); marco C (0,10;0,35)-(0,26;0,42), x=0/z=0 en (0,11;0,36).",
            datos, llamadas)


def actualizar(c):
    llamadas, datos = [], {}
    creados = json.loads(CREADOS.read_text(encoding="utf-8"))
    _intento(datos, "actualizar", lambda: llamar(c, llamadas, "UpdateDrawings", {
        "elements": [{"elementId": {"guid": g}} for g in creados["dibujos"][:3]]}))


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "crear"
    raise SystemExit(ejecutar({"crear": crear, "borrar": borrar, "medir": medir, "actualizar": actualizar}[modo]))
