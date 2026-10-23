"""P1 · Coordenadas de plano.

Crea un Plano de prueba, coloca la planta del primer piso con CreateDrawings en una posición
y escala conocidas, y lee de vuelta posición, caja y escala del dibujo. Así se fija:
- en qué unidades trabaja el Plano (m o mm) para horizontalSize/verticalSize y position;
- qué punto del dibujo es `position` (centro, esquina o el origen del modelo);
- la conversión entre coordenadas de hoja de Revit (m, origen abajo a la izquierda) y de Plano.
"""
from comun import buscar_nodos, ejecutar, guardar, guid_de, llamar

POSICION = {"x": 0.20, "y": 0.15}
ESCALA = 100


def payload_layout() -> dict:
    # Tamaño A3 horizontal expresado en metros; GetLayoutSettings dirá si Archicad lo tomó así.
    # Tapir exige un maestro: con masterLayoutName crea uno nuevo para este Plano.
    return {"layoutsData": [{"layoutName": "P1 prueba coordenadas", "masterLayoutName": "P1 maestro", "layoutParameters": {
        "horizontalSize": 0.420, "verticalSize": 0.297,
        "leftMargin": 0.0, "topMargin": 0.0, "rightMargin": 0.0, "bottomMargin": 0.0,
        "customLayoutNumbering": True, "customLayoutNumber": "P1"}}]}


def payload_dibujo(navigator_item_guid: str, layout_db_guid: str) -> dict:
    return {"drawingsData": [{
        "navigatorItemId": {"guid": navigator_item_guid},
        "layoutDatabaseId": {"guid": layout_db_guid},
        "position": POSICION,
        "drawingScale": ESCALA,
        "angle": 0.0,
        "name": "P1 planta a 1:100",
    }]}


def principal(c):
    llamadas = []
    lay = llamar(c, llamadas, "CreateLayout", payload_layout())
    layout_db = guid_de(lay, "databases")
    ajustes = llamar(c, llamadas, "GetLayoutSettings", {"layoutDatabaseIds": [{"databaseId": {"guid": layout_db}}]})

    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
    pisos = buscar_nodos(arbol, "StoryItem")
    if not pisos:
        raise SystemExit("El proyecto no tiene pisos en el Mapa del Proyecto.")
    piso = pisos[-1]
    dib = llamar(c, llamadas, "CreateDrawings", payload_dibujo(piso["navigatorItemId"]["guid"], layout_db))
    dibujo = guid_de(dib)
    det = llamar(c, llamadas, "GetDetailsOfElements", {"elements": [{"elementId": {"guid": dibujo}}]})
    d = det["detailsOfElements"][0].get("details", {})

    s = (ajustes["layoutSettings"] or [{}])[0]
    datos = {
        "tamanoPedido": [0.420, 0.297], "tamanoDevuelto": [s.get("horizontalSize"), s.get("verticalSize")],
        "posicionPedida": POSICION, "posDevuelta": d.get("pos"), "caja": d.get("bounds"),
        "escalaPedida": ESCALA, "drawingScale": d.get("drawingScale"), "ratio": d.get("ratio"),
        "modelOffset": d.get("modelOffset"), "piso": piso.get("name"),
    }
    unidades = "metros" if s.get("horizontalSize") and s["horizontalSize"] < 5 else "milímetros (u otra)"
    conclusion = (f"El Plano interpreta los tamaños en {unidades} (pedido 0,420, devuelto {s.get('horizontalSize')}). "
                  f"Posición pedida {POSICION}, devuelta {d.get('pos')}, caja {d.get('bounds')}. "
                  "Mide en Archicad dónde quedó el centro del dibujo y anótalo en docs/spikes/P1.md.")
    guardar("P1", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
