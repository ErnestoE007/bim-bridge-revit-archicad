"""Validador de payloads de Tapir (Fase 1, criterios 2 y 3)."""
import pytest

from bimbridge_ac.errores import ComandoDesconocido, PayloadInvalido

MURO_OK = {"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 5, "y": 0}}
ZONA_GEOM = {"polygonCoordinates": [{"x": 0, "y": 0}, {"x": 4, "y": 0}, {"x": 4, "y": 3}, {"x": 0, "y": 3}]}


def test_conoce_los_268_comandos(validador):
    assert len(validador.comandos) == 268
    assert validador.version_maxima == "1.7.1"


def test_todos_los_esquemas_son_json_schema_validos(validador):
    assert validador.comprobar_esquemas() == []


# --- criterio: referenceLine OutsideFace se rechaza -----------------------------------

def test_rechaza_referenceLine_OutsideFace(validador):
    """El error de la guía v3: campo inventado con valor inventado."""
    payload = {"wallsData": [{**MURO_OK, "referenceLine": "OutsideFace"}]}
    with pytest.raises(PayloadInvalido) as exc:
        validador.validar_entrada("CreateWalls", payload)
    texto = str(exc.value)
    assert "referenceLine" in texto
    assert "referenceLineLocation" in texto  # sugiere el campo correcto


def test_rechaza_OutsideFace_aunque_el_campo_sea_correcto(validador):
    payload = {"wallsData": [{**MURO_OK, "referenceLineLocation": "OutsideFace"}]}
    with pytest.raises(PayloadInvalido) as exc:
        validador.validar_entrada("CreateWalls", payload)
    assert "Outside" in str(exc.value) and "CoreInside" in str(exc.value)


@pytest.mark.parametrize("linea", ["Outside", "Center", "Inside", "CoreOutside", "CoreCenter", "CoreInside"])
def test_acepta_las_seis_lineas_de_referencia(validador, linea):
    validador.validar_entrada("CreateWalls", {"wallsData": [{**MURO_OK, "referenceLineLocation": linea}]})


# --- criterio: zona sin geometry se rechaza -------------------------------------------

def test_rechaza_zona_sin_geometry(validador):
    payload = {"zonesData": [{"name": "Estar", "numberStr": "1"}]}
    with pytest.raises(PayloadInvalido) as exc:
        validador.validar_entrada("CreateZones", payload)
    assert "geometry" in str(exc.value)


def test_rechaza_zona_con_polygonCoordinates_suelto(validador):
    """El otro error de la guía v3: el polígono fuera de geometry."""
    payload = {"zonesData": [{"name": "Estar", "numberStr": "1", **ZONA_GEOM}]}
    with pytest.raises(PayloadInvalido):
        validador.validar_entrada("CreateZones", payload)


def test_acepta_zona_manual_y_automatica(validador):
    validador.validar_entrada("CreateZones", {"zonesData": [{"name": "Estar", "numberStr": "1", "geometry": ZONA_GEOM}]})
    validador.validar_entrada("CreateZones", {"zonesData": [
        {"name": "Estar", "numberStr": "1", "geometry": {"referencePosition": {"x": 1, "y": 1}}}]})


def test_rechaza_zona_con_las_dos_geometrias_a_la_vez(validador):
    geom = {**ZONA_GEOM, "referencePosition": {"x": 1, "y": 1}}
    with pytest.raises(PayloadInvalido):
        validador.validar_entrada("CreateZones", {"zonesData": [{"name": "E", "numberStr": "1", "geometry": geom}]})


# --- casos válidos e inválidos por comando (api-tester) -------------------------------

GUID = "8C2B4F2E-1D3A-4B5C-9E8F-0A1B2C3D4E5F"

VALIDOS = [
    ("GetAddOnVersion", None),
    ("ShowAlert", {"alertType": "information", "title": "BIM Bridge", "message": "Hola", "button1": "Aceptar"}),
    ("CreateWalls", {"wallsData": [{**MURO_OK, "floorIndex": 0, "zCoordinate": 0, "height": 3, "thickness": 0.25, "structureType": "Basic"}]}),
    ("CreateWalls", {"wallsData": [{**MURO_OK, "arcAngle": 1.5708, "favoriteName": "Muro ladrillo 25"}]}),
    ("CreateSlabs", {"slabsData": [{"level": 0, "polygonCoordinates": ZONA_GEOM["polygonCoordinates"],
                                    "polygonArcs": [{"begIndex": 2, "endIndex": 3, "arcAngle": 0.5}], "floorIndex": 0}]}),
    ("CreateDoors", {"doorsData": [{"ownerWallId": {"guid": GUID}, "centerOffset": 1.5, "width": 0.9, "height": 2.1}]}),
    ("CreateWindows", {"windowsData": [{"ownerWallId": {"guid": GUID}, "centerOffset": 2.0, "sillHeight": 0.9}]}),
    ("CreateLayers", {"layerDataArray": [{"name": "Muros - Exteriores"}]}),
    ("SetStories", {"stories": [{"dispOnSections": True, "level": 0, "name": "Planta baja"}]}),
    ("GetDetailsOfElements", {"elements": [{"elementId": {"guid": GUID}}]}),
]

INVALIDOS = [
    ("ShowAlert", {"alertType": "info", "title": "x", "message": "y", "button1": "OK"}, "alertType"),
    ("ShowAlert", {"alertType": "information", "title": "x", "message": "y"}, "button1"),
    ("CreateWalls", {"wallsData": [{"begCoordinate": {"x": 0, "y": 0}}]}, "endCoordinate"),
    ("CreateWalls", {"wallsData": [{**MURO_OK, "height": 0}]}, "height"),
    ("CreateWalls", {"wallsData": [{**MURO_OK, "thickness": -0.2}]}, "thickness"),
    ("CreateWalls", {"wallsData": [{"begCoordinate": {"x": 0, "y": 0, "z": 0}, "endCoordinate": {"x": 1, "y": 0}}]}, "begCoordinate"),
    ("CreateSlabs", {"slabsData": [{"level": 0, "polygonCoordinates": [{"x": 0, "y": 0}, {"x": 1, "y": 0}]}]}, "polygonCoordinates"),
    ("CreateDoors", {"doorsData": [{"ownerWallId": {"guid": "no-es-guid"}, "centerOffset": 1}]}, "guid"),
    ("CreateDoors", {"doorsData": [{"ownerWallId": {"guid": GUID}, "centerOffset": -1}]}, "centerOffset"),
    ("CreateLayers", {"layerDataArray": [{"nombre": "x"}]}, "nombre"),
    ("SetStories", {"stories": [{"level": 0, "name": "PB"}]}, "dispOnSections"),
    ("GetAddOnVersion", {"loQueSea": 1}, "no admite"),
]


@pytest.mark.parametrize("comando,payload", VALIDOS, ids=[c for c, _ in VALIDOS])
def test_payload_valido(validador, comando, payload):
    assert validador.problemas_entrada(comando, payload) == []


@pytest.mark.parametrize("comando,payload,pista", INVALIDOS, ids=[f"{c}-{p}" for c, _, p in INVALIDOS])
def test_payload_invalido(validador, comando, payload, pista):
    problemas = validador.problemas_entrada(comando, payload)
    assert problemas, f"{comando} debía rechazar {payload}"
    assert pista in " ".join(f"{p.ruta} {p.mensaje}" for p in problemas)


def test_comando_inexistente_sugiere_el_correcto(validador):
    with pytest.raises(ComandoDesconocido) as exc:
        validador.validar_entrada("CreateWall", {})
    assert "CreateWalls" in str(exc.value)


def test_valida_respuestas(validador):
    assert validador.problemas_salida("GetAddOnVersion", {"version": "1.7.1"}) == []
    assert validador.problemas_salida("GetAddOnVersion", {"ver": "1.7.1"})
