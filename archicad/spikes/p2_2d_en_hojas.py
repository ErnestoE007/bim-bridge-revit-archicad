"""P2 · 2D dentro de Hojas de Trabajo y Detalles.

Crea una Hoja de Trabajo y un Detalle, abre cada uno con ChangeWindow y dibuja un texto,
una línea y un relleno. Después pregunta a Archicad en qué base de datos quedaron.
Si quedan dentro de la hoja o del detalle, la Fase 14 copia el 2D de Revit en nativo; si no,
los detalles van como DWG colocado (vía H).
"""
import time

from comun import buscar_nodos, ejecutar, guardar, guid_de, llamar
from bimbridge_ac.errores import ErrorBimBridge


def payload_2d(etiqueta: str) -> dict[str, dict]:
    return {
        "CreateTexts": {"textsData": [{"coordinate": {"x": 0.0, "y": 0.0, "z": 0.0}, "text": f"P2 {etiqueta}"}]},
        "CreateLineElements": {"linesData": [{"begCoordinate": {"x": 0.0, "y": -0.5}, "endCoordinate": {"x": 2.0, "y": -0.5}}]},
        "CreateHatches": {"hatchesData": [{"coordinates": [{"x": 0.0, "y": -2.0}, {"x": 1.0, "y": -2.0},
                                                           {"x": 1.0, "y": -1.0}, {"x": 0.0, "y": -1.0}]}]},
    }


TIPO_ELEMENTO = {"CreateTexts": "Text", "CreateLineElements": "Line", "CreateHatches": "Hatch"}


def elemento_del_navegador(c, llamadas, tipo_item: str, nombre: str) -> str:
    """GUID del elemento del Mapa del Proyecto recién creado, buscado por tipo y nombre."""
    arbol = llamar(c, llamadas, "GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"})["navigatorItemTree"]
    for n in buscar_nodos(arbol, tipo_item):
        if n.get("name") == nombre:
            return n["navigatorItemId"]["guid"]
    raise ErrorBimBridge(f"No encuentro '{nombre}' ({tipo_item}) en el Mapa del Proyecto.")


def probar(c, llamadas, crear: str, clave: str, tipo_item: str, etiqueta: str) -> dict:
    # Nombre e ID únicos por ejecución: Archicad no crea una segunda hoja con el mismo ID.
    sufijo = time.strftime("%H%M%S")
    nombre = f"P2 prueba {etiqueta} {sufijo}"
    db = guid_de(llamar(c, llamadas, crear, {clave: [{"name": nombre, "referenceId": f"P2-{etiqueta[:3]}-{sufijo}"}]}), "databases")
    # Con windowType + databaseId Archicad 29 responde "Failed to change current database" si la
    # ventana no está abierta (16-oct-2026); abrirla por su elemento del navegador sí funciona.
    item = elemento_del_navegador(c, llamadas, tipo_item, nombre)
    llamar(c, llamadas, "ChangeWindow", {"navigatorItemId": {"guid": item}})
    resultado = {}
    for comando, payload in payload_2d(etiqueta).items():
        try:
            creado = guid_de(llamar(c, llamadas, comando, payload))
        except Exception as exc:  # noqa: BLE001 - el fallo es justo lo que se quiere observar
            resultado[comando] = {"creado": False, "error": str(exc)}
            continue
        en_db = llamar(c, llamadas, "GetElementsByType", {"elementType": TIPO_ELEMENTO[comando],
                                                          "databases": [{"databaseId": {"guid": db}}]})
        guids = {e["elementId"]["guid"].lower() for e in en_db.get("elements", [])}
        resultado[comando] = {"creado": True, "guid": creado, "dentroDeLaBase": creado.lower() in guids}
    return {"databaseId": db, "elementos": resultado}


def principal(c):
    llamadas = []
    datos = {
        "Hoja de trabajo": probar(c, llamadas, "CreateWorksheets", "worksheetsData", "WorksheetDrawingItem", "Hoja de trabajo"),
        "Detalle": probar(c, llamadas, "CreateDetails", "detailsData", "DetailDrawingItem", "Detalle"),
    }
    llamar(c, llamadas, "ChangeWindow", {"windowType": "FloorPlan", "storyIndex": 0})
    dentro = [f"{donde}/{cmd}" for donde, r in datos.items() for cmd, e in r["elementos"].items() if e.get("dentroDeLaBase")]
    total = sum(len(r["elementos"]) for r in datos.values())
    conclusion = (f"{len(dentro)} de {total} elementos 2D quedaron dentro de su hoja o detalle. "
                  + ("El 2D nativo es viable." if len(dentro) == total else "Lo que no quedó dentro pasa a DWG colocado (vía H)."))
    guardar("P2", conclusion, datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
