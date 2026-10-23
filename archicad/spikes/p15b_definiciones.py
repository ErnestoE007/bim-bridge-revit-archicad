"""P15b · ¿Por qué CreatePropertyDefinitions responde «failed to create the property»? Se prueban variantes de una
propiedad de texto (grupo por nombre o por id, con o sin disponibilidad, con o sin valor por defecto) en un grupo
«BB P15b» que se borra al final."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402

GRUPO = "BB P15b"


def _items(c):
    sistemas = c.api("API.GetAllClassificationSystems")["classificationSystems"]
    salida = []
    for s in sistemas:
        pila = list(c.api("API.GetAllClassificationsInSystem",
                          {"classificationSystemId": s["classificationSystemId"]}).get("classificationItems", []))
        while pila:
            n = pila.pop()
            item = n.get("classificationItem", n)
            salida.append({"classificationItemId": item["classificationItemId"]})
            pila.extend(item.get("children", []))
    return salida


def principal(c):
    llamadas, casos = [], []
    for g in c.tapir("GetAllProperties").get("propertyGroups", []):
        if g["name"] == GRUPO:
            llamar(c, llamadas, "DeletePropertyGroups", {"propertyGroupIds": [{"propertyGroupId": g["propertyGroupId"]}]})
    grupo_id = llamar(c, llamadas, "CreatePropertyGroups", {"propertyGroups": [{"propertyGroup": {
        "name": GRUPO, "description": "Prueba P15b"}}]})["propertyGroupIds"][0]["propertyGroupId"]
    todos = _items(c)
    print(f"Ítems de clasificación: {len(todos)}")
    defecto_texto = {"basicDefaultValue": {"type": "string", "status": "normal", "value": ""}}
    defecto_num = {"basicDefaultValue": {"type": "number", "status": "normal", "value": 0}}
    variantes = [
        ("nombre de grupo, sin disponibilidad", {"group": {"name": GRUPO}, "availability": []}, "string"),
        ("id de grupo, sin disponibilidad", {"group": {"propertyGroupId": grupo_id}, "availability": []}, "string"),
        ("id de grupo, todos los ítems", {"group": {"propertyGroupId": grupo_id}, "availability": todos}, "string"),
        ("id de grupo, sin disp., con defecto", {"group": {"propertyGroupId": grupo_id}, "availability": [],
                                                 "defaultValue": defecto_texto}, "string"),
        ("id de grupo, todos, con defecto", {"group": {"propertyGroupId": grupo_id}, "availability": todos,
                                             "defaultValue": defecto_texto}, "string"),
        ("número, todos, con defecto", {"group": {"propertyGroupId": grupo_id}, "availability": todos,
                                        "defaultValue": defecto_num}, "number"),
    ]
    for i, (nombre, extra, tipo) in enumerate(variantes):
        d = {"name": f"P15b {i}", "description": nombre, "type": tipo, "isEditable": True, **extra}
        try:
            r = llamar(c, llamadas, "CreatePropertyDefinitions", {"propertyDefinitions": [{"propertyDefinition": d}]})
            res = r["propertyIds"][0]
        except Exception as ex:  # noqa: BLE001
            res = {"excepcion": str(ex)}
        casos.append({"variante": nombre, "resultado": res})
        print(f"{nombre}: {res}")
    llamar(c, llamadas, "DeletePropertyGroups", {"propertyGroupIds": [{"propertyGroupId": grupo_id}]})
    quedan = [g["name"] for g in c.tapir("GetAllProperties").get("propertyGroups", []) if g["name"] == GRUPO]
    print("Grupo borrado:", not quedan)
    guardar("P15b", "; ".join(f"{x['variante']}: {'ok' if 'propertyId' in x['resultado'] else 'error'}" for x in casos),
            {"casos": casos}, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
