"""P15 · Propiedades y clasificaciones (Tapir 1.7.1): ¿una propiedad propia sin «disponibilidad» admite valores?
¿SetPropertyValuesOfElements acepta números con punto o con coma, y qué devuelve al releer? ¿Se crea un sistema de
clasificación con sus elementos y se clasifica un elemento? Todo se crea en un grupo y un sistema «BB P15», con una
malla en x ≥ 250, y se borra al final."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402
from p15b_definiciones import _items  # noqa: E402

X0 = 250.0
GRUPO = "BB P15"
SISTEMA = "BB P15"
TIPOS = ["string", "number", "integer", "boolean", "length", "area", "volume", "string-sin"]
DEFECTO = {"string": "", "boolean": False}
VALORES = {"string": ["Hola ñandú"], "string-sin": ["Sin disponibilidad"], "number": ["12.5", "12,5"], "integer": ["7"], "boolean": ["true", "Sí"],
           "length": ["2.75", "2,75"], "area": ["14.88", "14,88"], "volume": ["3.2", "3,2"]}


def _todos_los_items(arbol):
    salida = []
    pila = list(arbol)
    while pila:
        n = pila.pop()
        item = n.get("classificationItem", n)
        salida.append(item)
        pila.extend(item.get("children", []))
    return salida


def _leer(c, llamadas, malla, ids):
    r = llamar(c, llamadas, "GetPropertyValuesOfElements", {"elements": [malla], "properties": ids})
    return r["propertyValuesForElements"][0]


def principal(c):
    llamadas, datos = [], {}
    antes = c.tapir("GetAllProperties")
    datos["propiedadesAntes"] = len(antes["properties"])
    datos["gruposAntes"] = [g["name"] for g in antes.get("propertyGroups", [])]
    for g in antes.get("propertyGroups", []):
        if g["name"] == GRUPO:
            llamar(c, llamadas, "DeletePropertyGroups", {"propertyGroupIds": [{"propertyGroupId": g["propertyGroupId"]}]})
    sistemas = c.api("API.GetAllClassificationSystems")["classificationSystems"]
    datos["sistemas"] = [s["name"] for s in sistemas]
    for s in sistemas:
        if s["name"] == SISTEMA:
            llamar(c, llamadas, "DeleteClassificationSystems",
                   {"classificationSystemIds": [{"classificationSystemId": s["classificationSystemId"]}]})
    print("Sistemas:", datos["sistemas"])

    grupo = llamar(c, llamadas, "CreatePropertyGroups", {"propertyGroups": [{"propertyGroup": {"name": GRUPO}}]})
    grupo_id = grupo["propertyGroupIds"][0]["propertyGroupId"]
    todos = _items(c)

    def definicion(t):
        base = t.split("-")[0]
        return {"propertyDefinition": {
            "name": f"P15 {t}", "description": "Prueba P15", "type": base, "isEditable": True,
            "availability": [] if t.endswith("-sin") else todos, "group": {"propertyGroupId": grupo_id},
            "defaultValue": {"basicDefaultValue": {"type": base, "status": "normal", "value": DEFECTO.get(base, 0)}}}}

    definiciones = [definicion(t) for t in TIPOS]
    r = llamar(c, llamadas, "CreatePropertyDefinitions", {"propertyDefinitions": definiciones})
    ids = {t: x.get("propertyId") for t, x in zip(TIPOS, r["propertyIds"])}
    datos["crearDefiniciones"] = r["propertyIds"]
    print("Definiciones:", {t: ("ok" if i else "error") for t, i in ids.items()})
    validos = [t for t in TIPOS if ids[t]]
    pid = [{"propertyId": ids[t]} for t in validos]

    malla = llamar(c, llamadas, "CreateMeshes", {"meshesData": [{"floorIndex": 0, "level": 0.0, "polygonCoordinates": [
        {"x": X0, "y": 0, "z": 0}, {"x": X0 + 4, "y": 0, "z": 0}, {"x": X0 + 4, "y": 3, "z": 0}, {"x": X0, "y": 3, "z": 0}]}]})
    elemento = {"elementId": malla["elements"][0]["elementId"]}
    datos["leidoSinValor"] = _leer(c, llamadas, elemento, pid)

    datos["valores"] = []
    for t in validos:
        for v in VALORES[t]:
            r = llamar(c, llamadas, "SetPropertyValuesOfElements", {"elementPropertyValues": [
                {**elemento, "propertyId": ids[t], "propertyValue": {"value": v}}]})
            leido = _leer(c, llamadas, elemento, [{"propertyId": ids[t]}])
            caso = {"tipo": t, "enviado": v, "respuesta": r["executionResults"][0], "leido": leido}
            datos["valores"].append(caso)
            print(f"{t:8} {v!r:14} → {r['executionResults'][0]} · releído {leido}")

    # Clasificación propia con dos niveles.
    sistema = {"classificationSystem": {"name": SISTEMA, "description": "Prueba P15", "source": "BIM Bridge",
                                        "version": "1", "date": "2026-10-23"},
               "classificationItems": [{"id": "B20", "name": "Cerramientos", "description": "",
                                        "children": [{"id": "B2010", "name": "Muros exteriores", "description": "x"}]}]}
    datos["crearSistema"] = llamar(c, llamadas, "CreateClassificationSystems", {"classificationSystemsWithItems": [sistema]})
    sistemas = c.api("API.GetAllClassificationSystems")["classificationSystems"]
    nuevo = next((s for s in sistemas if s["name"] == SISTEMA), None)
    if nuevo is not None:
        arbol = c.api("API.GetAllClassificationsInSystem", {"classificationSystemId": nuevo["classificationSystemId"]})
        items = _todos_los_items(arbol.get("classificationItems", []))
        datos["items"] = [{"id": i.get("id"), "name": i.get("name")} for i in items]
        b2010 = next(i for i in items if i.get("id") == "B2010")
        sid = nuevo["classificationSystemId"]
        datos["clasificar"] = llamar(c, llamadas, "SetClassificationsOfElements", {"elementClassifications": [
            {**elemento, "classificationId": {"classificationSystemId": sid,
                                              "classificationItemId": b2010["classificationItemId"]}}]})
        datos["clasificacionLeida"] = llamar(c, llamadas, "GetClassificationsOfElements", {
            "elements": [elemento], "classificationSystemIds": [{"classificationSystemId": sid}]})
        print("Ítems:", datos["items"], "· clasificado:", datos["clasificar"], "· leído:", datos["clasificacionLeida"])
        # ¿Sigue admitiendo el valor una propiedad sin disponibilidad tras clasificarlo en otro sistema?
        datos["leidoTrasClasificar"] = _leer(c, llamadas, elemento, pid)

    # Limpieza
    llamar(c, llamadas, "DeleteElements", {"elements": [elemento]})
    llamar(c, llamadas, "DeletePropertyGroups", {"propertyGroupIds": [{"propertyGroupId": grupo_id}]})
    if nuevo is not None:
        llamar(c, llamadas, "DeleteClassificationSystems",
               {"classificationSystemIds": [{"classificationSystemId": nuevo["classificationSystemId"]}]})
    despues = c.tapir("GetAllProperties")
    datos["propiedadesDespues"] = len(despues["properties"])
    datos["sistemasDespues"] = [s["name"] for s in c.api("API.GetAllClassificationSystems")["classificationSystems"]]
    print("Propiedades antes/después:", datos["propiedadesAntes"], datos["propiedadesDespues"],
          "· sistemas después:", datos["sistemasDespues"])
    bien = sum(1 for v in datos["valores"] if v["respuesta"].get("success"))
    guardar("P15", f"{bien} de {len(datos['valores'])} valores aceptados; sistema {'creado' if nuevo else 'NO creado'}",
            datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
