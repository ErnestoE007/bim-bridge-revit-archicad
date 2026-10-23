"""Fase 2: pisos sin destruir, ubicación y información del proyecto (funciones puras)."""
import math

import pytest

from bimbridge_ac import info_proyecto, pisos, ubicacion


def _piso(index, name, level):
    return {"index": index, "floorId": 100 + index, "dispOnSections": True, "level": level, "name": name}


def _nivel(name, elevation, story=True, uid=None):
    return {"uniqueId": uid or f"uid-{name}", "name": name, "elevation": elevation, "isBuildingStory": story}


# --- pisos -------------------------------------------------------------------------------

def test_proyecto_nuevo_de_archicad_con_el_caso_patron(caso_patron, validador):
    """Proyecto vacío (un piso a cota 0): la planta baja se reutiliza y el resto se añade arriba y abajo."""
    niveles = caso_patron.model["levels"]
    plan = pisos.planificar([_piso(0, "Planta baja 0", 0.0)], niveles)
    assert not plan.bloqueos and not plan.avisos
    assert [s["name"] for s in plan.payload["stories"]] == ["Sótano", "Planta baja", "Planta 1", "Planta 2"]
    assert [s["index"] for s in plan.payload["stories"]] == [-1, 0, 1, 2]
    assert [s["level"] for s in plan.payload["stories"]] == [-3.0, 0.0, 3.2, 6.4]
    validador.validar_entrada("SetStories", plan.payload)


def test_el_nivel_que_no_es_planta_de_edificio_no_aparece(caso_patron):
    plan = pisos.planificar([_piso(0, "Planta baja", 0.0)], caso_patron.model["levels"])
    assert "Ref. alero" not in [s["name"] for s in plan.payload["stories"]]


def test_nunca_sobra_un_piso_existente_y_no_se_borra_nada():
    """SetStories borra los pisos que no estén en la lista: la lista siempre los lleva todos."""
    existentes = [_piso(0, "Planta baja", 0.0), _piso(1, "Altillo", 2.5), _piso(2, "Cubierta", 9.0)]
    plan = pisos.planificar(existentes, [_nivel("Planta baja", 0.0)])
    nombres = [s["name"] for s in plan.payload["stories"]]
    assert nombres == ["Planta baja", "Altillo", "Cubierta"]
    assert [c.accion for c in plan.cambios] == ["sin-cambios", "conservar", "conservar"]
    assert not plan.hay_cambios


def test_emparejar_por_nombre_cambia_la_cota_y_pide_confirmacion():
    plan = pisos.planificar([_piso(0, "Planta baja", 0.0), _piso(1, "Planta 1", 3.0)],
                            [_nivel("Planta baja", 0.0), _nivel("Planta 1", 3.2)])
    assert plan.cambios[1].accion == "mover"
    assert plan.requiere_confirmacion
    assert plan.payload["stories"][1]["level"] == 3.2


def test_emparejar_por_cota_renombra():
    plan = pisos.planificar([_piso(0, "0. Planta", 0.0)], [_nivel("Planta baja", 0.0)])
    assert plan.cambios[0].accion == "renombrar"
    assert "\"0. Planta\" → \"Planta baja\"" in plan.cambios[0].describir()


def test_piso_nuevo_entre_existentes_avisa_que_desplaza_elementos():
    existentes = [_piso(0, "Planta baja", 0.0), _piso(1, "Planta 2", 6.4)]
    plan = pisos.planificar(existentes, [_nivel("Planta baja", 0.0), _nivel("Planta 1", 3.2), _nivel("Planta 2", 6.4)])
    assert plan.avisos and "Planta 2" in plan.avisos[0]
    assert plan.requiere_confirmacion


def test_cotas_que_reordenan_los_existentes_bloquean():
    existentes = [_piso(0, "A", 0.0), _piso(1, "B", 3.0)]
    plan = pisos.planificar(existentes, [_nivel("A", 5.0), _nivel("B", 3.0)])
    assert plan.bloqueos


def test_dos_niveles_a_la_misma_cota_bloquean():
    plan = pisos.planificar([], [_nivel("A", 0.0), _nivel("B", 0.0)])
    assert plan.bloqueos


def test_respeta_dispOnSections_de_los_existentes():
    existente = _piso(0, "Planta baja", 0.0) | {"dispOnSections": False}
    plan = pisos.planificar([existente], [_nivel("Planta baja", 0.0), _nivel("Planta 1", 3.0)])
    assert [s["dispOnSections"] for s in plan.payload["stories"]] == [False, True]


def test_comprobar_acepta_1_mm_y_rechaza_mas(caso_patron):
    niveles = caso_patron.model["levels"]
    finales = [_piso(-1, "Sótano", -3.0009), _piso(0, "Planta baja", 0.0), _piso(1, "Planta 1", 3.2), _piso(2, "Planta 2", 6.4)]
    assert pisos.comprobar(finales, niveles) == []
    finales[3]["level"] = 6.402
    assert len(pisos.comprobar(finales, niveles)) == 1
    finales.append(_piso(3, "Ref. alero", 8.9))
    assert any("Ref. alero" in f for f in pisos.comprobar(finales, niveles))


# --- ubicación ---------------------------------------------------------------------------

def test_norte_arriba_y_girado(caso_patron, validador):
    assert ubicacion.norte_archicad(0.0) == pytest.approx(math.pi / 2)
    assert ubicacion.norte_archicad(math.radians(12)) == pytest.approx(math.radians(102))
    assert ubicacion.norte_archicad(-math.pi) == pytest.approx(3 * math.pi / 2)
    payload = ubicacion.payload_geolocalizacion(caso_patron.model["location"])
    assert payload["projectLocation"]["latitude"] == -12.0464
    assert payload["projectLocation"]["altitude"] == 150.0
    validador.validar_entrada("SetGeoLocation", payload)


def test_diferencias_de_ubicacion_en_grados():
    actual = {"projectLocation": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0, "north": math.pi / 2}}
    lineas = ubicacion.diferencias(actual, {"projectLocation": {"north": math.radians(102), "latitude": 0.0}})
    assert lineas == ["Norte: 90.0000 → 102.0000°"]


# --- información del proyecto -------------------------------------------------------------

def test_info_actualiza_estandar_y_crea_los_propios(caso_patron, validador):
    campos = [
        {"projectInfoId": "PROJECTNAME", "projectInfoName": "Nombre del proyecto", "projectInfoValue": ""},
        {"projectInfoId": "PROJECTNUMBER", "projectInfoName": "Número del proyecto", "projectInfoValue": "CP-001"},
    ]
    plan = info_proyecto.planificar(campos, caso_patron.model["project"])
    assert ("PROJECTNAME", "Nombre del proyecto", "", "Caso Patrón") in plan.actualizar
    assert "Número del proyecto" in plan.sin_cambios
    assert ("Arquitecto responsable", "E. Escobar") in plan.crear
    for comando, parametros in info_proyecto.payloads(plan):
        validador.validar_entrada(comando, parametros)


def test_info_reconoce_un_campo_propio_ya_creado_por_su_nombre():
    campos = [{"projectInfoId": "PROPERTY-1", "projectInfoName": "Arquitecto responsable", "projectInfoValue": "X"}]
    plan = info_proyecto.planificar(campos, {"name": "P", "custom": {"Arquitecto responsable": "E. Escobar"}})
    assert plan.actualizar == [("PROPERTY-1", "Arquitecto responsable", "X", "E. Escobar")]


def test_plantilla_nueva_de_archicad_con_pisos_sin_nombre(caso_patron):
    # Proyecto nuevo de Archicad 29 en español: "Planta Baja" y dos pisos sin nombre a 3 y 6 m.
    existentes = [_piso(0, "Planta Baja", 0.0), _piso(1, "", 3.0), _piso(2, "", 6.0)]
    niveles = [_nivel("Sótano", -3.0), _nivel("Planta baja", 0.0), _nivel("Planta 1", 3.2),
               _nivel("Planta 2", 6.4), _nivel("Ref. alero", 5.6, story=False)]
    plan = pisos.planificar(existentes, niveles)
    assert not plan.bloqueos and not plan.avisos
    assert [(s["index"], s["name"], s["level"]) for s in plan.payload["stories"]] == [
        (-1, "Sótano", -3.0), (0, "Planta baja", 0.0), (1, "Planta 1", 3.2), (2, "Planta 2", 6.4)]
    assert [c.accion for c in plan.cambios] == ["añadir", "renombrar", "renombrar-y-mover", "renombrar-y-mover"]
    assert plan.cambios[2].describir() == "Piso sin nombre a +3.000 m: pasa a \"Planta 1\" a +3.200 m"


def test_piso_sin_nombre_no_salta_por_encima_de_uno_con_nombre():
    existentes = [_piso(0, "", 0.0), _piso(1, "Cubierta", 3.0)]
    plan = pisos.planificar(existentes, [_nivel("Planta 1", 4.0)])
    assert [c.describir() for c in plan.cambios] == [
        "Conservar el piso sin nombre a +0.000 m (no está en Revit)",
        "Conservar \"Cubierta\" a +3.000 m (no está en Revit)",
        "Añadir \"Planta 1\" a +4.000 m"]


def test_info_usa_los_ids_reales_de_archicad_29():
    campos = [{"projectInfoId": i, "projectInfoName": n, "projectInfoValue": ""} for i, n in [
        ("PROJECTNAME", "Nombre Proyecto"), ("SITEADDRESS1", "Dirección1 del Sitio"),
        ("CONTACTCOMPANY", "Empresa de Contacto")]]
    plan = info_proyecto.planificar(campos, {"name": "P", "address": "Av. Larco 1", "organizationName": "Estudio"})
    assert {a[0] for a in plan.actualizar} == {"PROJECTNAME", "SITEADDRESS1", "CONTACTCOMPANY"}
    assert plan.crear == []


def test_info_detecta_lo_que_archicad_no_guardo():
    plan = info_proyecto.PlanInfo(actualizar=[("CLIENT_GIVENNAME", "Nombre Cliente", "", "Propietario")],
                                  crear=[("Fecha de emisión", "1-1-2026")])
    finales = [{"projectInfoId": "CLIENT_GIVENNAME", "projectInfoName": "Nombre Cliente", "projectInfoValue": ""}]
    fallos = info_proyecto.comprobar(finales, plan)
    assert set(fallos) == {"Nombre Cliente", "Fecha de emisión"}
    finales[0]["projectInfoValue"] = "Propietario"
    finales.append({"projectInfoId": "autotext-x", "projectInfoName": "Fecha de emisión", "projectInfoValue": "1-1-2026"})
    assert info_proyecto.comprobar(finales, plan) == {}


def test_info_lee_los_errores_por_campo_de_crear():
    respuesta = {"fields": [{"projectInfoId": "autotext-a", "projectInfoName": "A", "projectInfoValue": ""},
                            {"error": {"code": -1, "message": "Failed to create project information field."}}]}
    assert info_proyecto.errores_creacion(respuesta) == ["Failed to create project information field."]


def test_info_no_escribe_en_campos_calculados():
    campos = [{"projectInfoId": i, "projectInfoName": i, "projectInfoValue": ""}
              for i in ("CLIENT_FULLNAME", "CLIENT_GIVENNAME", "CAD_TECHNICIAN_FULLNAME", "CAD_TECHNICIAN_GIVENNAME")]
    plan = info_proyecto.planificar(campos, {"name": "P", "clientName": "Propietario", "author": "E. Escobar"})
    assert {a[0] for a in plan.actualizar} == {"CLIENT_GIVENNAME", "CAD_TECHNICIAN_GIVENNAME"}


def test_crear_campos_va_despues_de_escribir_los_existentes():
    plan = info_proyecto.PlanInfo(actualizar=[("CLIENT_GIVENNAME", "Nombre Cliente", "", "P")], crear=[("Fecha", "x")])
    assert [c for c, _ in info_proyecto.payloads(plan)] == ["SetProjectInfoField", "CreateProjectInfoFields"]


def test_cliente_acepta_errores_por_elemento_en_la_respuesta():
    from bimbridge_ac.cliente import _sin_errores_por_elemento
    r = {"fields": [{"error": {"code": 1, "message": "m"}}, {"projectInfoId": "a"}]}
    assert _sin_errores_por_elemento(r) == {"fields": [{"projectInfoId": "a"}]}


def test_vacio_en_revit_no_borra_lo_de_archicad():
    from bimbridge_ac import info_proyecto
    campos = [{"projectInfoId": "PROJECTNAME", "projectInfoName": "Nombre Proyecto", "projectInfoValue": "Casa López"}]
    plan = info_proyecto.planificar(campos, {"name": "", "clientName": "  "})
    assert not plan.actualizar and not plan.crear
