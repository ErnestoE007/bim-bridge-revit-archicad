"""P13 · Tuberías y conductos (MEP, Tapir 1.7.1, Archicad 28+): ¿crea CreateMEPRoutingElements un tramo de tubería
y uno de conducto con la sección pedida? ¿Qué tablas de preferencias y sistemas hay? ¿Se colocan terminales y
equipos con CreateMEPElements? Se crean en x ≥ 220 (piso 0), se miden y se borran."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar, llamar  # noqa: E402

X_MIN = 219.0


def restos(c):
    el = [{"elementId": e["elementId"]} for e in c.tapir("GetMEPElements", {}).get("elements", [])]
    if not el:
        return []
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": el}).get("boundingBoxes3D", [])
    return [e for e, b in zip(el, cajas) if b.get("boundingBox3D", {}).get("xMin", -1e9) >= X_MIN]


def caja(c, e):
    return c.tapir("Get3DBoundingBoxes", {"elements": [{"elementId": e["elementId"]}]})["boundingBoxes3D"][0]


def principal(c):
    llamadas = []
    datos = {}
    viejos = restos(c)
    if viejos:
        llamar(c, llamadas, "DeleteElements", {"elements": viejos})
    for dominio in ("Piping", "Ventilation"):
        try:
            datos[f"tablas{dominio}"] = llamar(c, llamadas, "GetMEPPreferenceTables", {"domain": dominio})
        except Exception as e:  # noqa: BLE001
            datos[f"tablas{dominio}"] = str(e)
    try:
        sistemas = llamar(c, llamadas, "GetAttributesByType", {"attributeType": "MEPSystem"})
        datos["sistemasCabeceras"] = sistemas
        ids = [{"attributeId": a["attributeId"]} for a in sistemas.get("attributes", [])]
        datos["GetMEPSystems"] = llamar(c, llamadas, "GetMEPSystems", {"attributeIds": ids}) if ids else []
        print("Sistemas MEP:", [(a.get("index"), a.get("name")) for a in sistemas.get("attributes", [])])
    except Exception as e:  # noqa: BLE001
        datos["GetMEPSystems"] = str(e)
    try:
        datos["GetMEPDistributionSystems"] = llamar(c, llamadas, "GetMEPDistributionSystems")
    except Exception as e:  # noqa: BLE001
        datos["GetMEPDistributionSystems"] = str(e)
    for dominio in ("Piping", "Ventilation"):
        t = datos[f"tablas{dominio}"]
        if isinstance(t, dict):
            print(dominio, "tablas:", [(x["guid"], [r["diameter"] for r in x["rows"]][:12]) for x in t.get("tables", [])])
    casos = [
        ("tubería sin medidas", {"domain": "Piping", "nodeCoordinates": [
            {"x": 220, "y": 0, "z": 1}, {"x": 223, "y": 0, "z": 1}]}),
        ("tubería Ø0.1 con codo", {"domain": "Piping", "crossSectionShape": "Circular", "crossSectionWidth": 0.1,
                                   "crossSectionHeight": 0.1, "nodeCoordinates": [
            {"x": 220, "y": 2, "z": 1}, {"x": 223, "y": 2, "z": 1}, {"x": 223, "y": 4, "z": 1}, {"x": 223, "y": 4, "z": 2.5}]}),
        ("conducto 0.4×0.3", {"domain": "Ventilation", "crossSectionShape": "Rectangular", "crossSectionWidth": 0.4,
                              "crossSectionHeight": 0.3, "nodeCoordinates": [
            {"x": 220, "y": 6, "z": 2.5}, {"x": 225, "y": 6, "z": 2.5}, {"x": 225, "y": 9, "z": 2.5}]}),
        ("conducto redondo Ø0.25", {"domain": "Ventilation", "crossSectionShape": "Circular", "crossSectionWidth": 0.25,
                                    "crossSectionHeight": 0.25, "nodeCoordinates": [
            {"x": 220, "y": 11, "z": 2.5}, {"x": 224, "y": 11, "z": 2.5}]}),
        ("bandeja 0.3×0.1", {"domain": "CableCarrier", "crossSectionShape": "Rectangular", "crossSectionWidth": 0.3,
                             "crossSectionHeight": 0.1, "nodeCoordinates": [
            {"x": 220, "y": 13, "z": 2.7}, {"x": 224, "y": 13, "z": 2.7}]}),
    ]
    rutas = []
    for nombre, d in casos:
        try:
            r = llamar(c, llamadas, "CreateMEPRoutingElements", {"routingElementsData": [d]})
            e = r.get("elements", [{}])[0]
        except Exception as ex:  # noqa: BLE001
            e = {"error": str(ex)}
        caso = {"nombre": nombre, "enviado": d, "respuesta": e}
        if "elementId" in e:
            caso["caja"] = caja(c, e)
            try:
                caso["detalles"] = llamar(c, llamadas, "GetMEPRoutingElements", {"elements": [{"elementId": e["elementId"]}]})
            except Exception as ex:  # noqa: BLE001
                caso["detalles"] = str(ex)
            try:
                caso["general"] = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": e["elementId"]}]})
            except Exception as ex:  # noqa: BLE001
                caso["general"] = str(ex)
        print(f"\n{nombre}: {e}\n   caja {caso.get('caja')}\n   detalles {str(caso.get('detalles'))[:900]}")
        rutas.append(caso)
    componentes = []
    for nombre, d in [
        ("terminal ventilación", {"type": "Terminal", "domain": "Ventilation", "position": {"x": 230, "y": 0, "z": 2.5}}),
        ("terminal tubería", {"type": "Terminal", "domain": "Piping", "position": {"x": 232, "y": 0, "z": 1}}),
        ("equipo", {"type": "Equipment", "position": {"x": 234, "y": 0, "z": 0},
                    "orientationDirection": {"x": 1, "y": 0, "z": 0}, "orientationRotation": 0.0}),
        ("accesorio tubería", {"type": "Accessory", "domain": "Piping", "position": {"x": 236, "y": 0, "z": 1}}),
    ]:
        try:
            e = llamar(c, llamadas, "CreateMEPElements", {"elementsData": [d]}).get("elements", [{}])[0]
        except Exception as ex:  # noqa: BLE001
            e = {"error": str(ex)}
        caso = {"nombre": nombre, "enviado": d, "respuesta": e}
        if "elementId" in e:
            caso["caja"] = caja(c, e)
            try:
                caso["puertos"] = c.tapir("GetMEPPorts", {"elements": [{"elementId": e["elementId"]}]})
            except Exception as ex:  # noqa: BLE001
                caso["puertos"] = str(ex)
        print(f"\n{nombre}: {e}\n   caja {caso.get('caja')}")
        componentes.append(caso)
    datos.update({"rutas": rutas, "componentes": componentes})
    try:
        datos["todosMEP"] = c.tapir("GetMEPElements", {})
    except Exception as ex:  # noqa: BLE001
        datos["todosMEP"] = str(ex)
    creados = restos(c)
    if creados:
        llamar(c, llamadas, "DeleteElements", {"elements": creados})
    datos["quedanTrasBorrar"] = len(restos(c))
    print(f"\nBorrados {len(creados)} elementos MEP de prueba; quedan {datos['quedanTrasBorrar']}.")
    guardar("P13", "; ".join(f"{d['nombre']}: {'ok' if 'caja' in d else 'error'}" for d in rutas + componentes),
            datos, llamadas)


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
