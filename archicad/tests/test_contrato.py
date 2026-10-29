"""Contrato v4: el Caso Patrón valida y las alteraciones típicas se detectan (Fase 1, criterio 1)."""
import json

import pytest

from bimbridge_ac.contrato import leer_paquete, validar_paquete


def _problemas(resultado):
    return [(a, str(p)) for a, ps in resultado.problemas_por_archivo.items() for p in ps]


def test_caso_patron_valida(caso_patron):
    r = validar_paquete(caso_patron)
    assert r.es_valido, _problemas(r)


def test_caso_patron_cubre_lo_que_pide_el_plan(caso_patron):
    m = caso_patron.model
    e = m["elements"]
    assert sum(lv["isBuildingStory"] for lv in m["levels"]) == 4
    assert any(not lv["isBuildingStory"] for lv in m["levels"])
    assert {w["locationLine"] for w in e["walls"]} == {
        "WallCenterline", "CoreCenterline", "FinishFaceExterior", "FinishFaceInterior", "CoreFaceExterior", "CoreFaceInterior"}
    arcos = [w["locationCurve"]["arcAngle"] for w in e["walls"] if w["locationCurve"]["type"] == "arc"]
    assert any(a > 0 for a in arcos) and any(a < 0 for a in arcos)
    assert {w["kind"] for w in e["walls"]} >= {"Basic", "Stacked", "StackedMember", "Curtain"}
    assert {(d["facingFlipped"], d["handFlipped"]) for d in e["doors"]} == {(False, False), (True, False), (False, True), (True, True)}
    assert any(w["widthSource"] == "geometry" for w in e["windows"])
    assert len(e["rooms"]) == 6 and len(e["familyInstances"]) == 5
    assert {r["kind"] for r in e["roofs"]} == {"footprint", "extrusion"}
    assert [len(s["runs"]) for s in e["stairs"]] == [1, 2]
    assert len(m["designOptions"]) == 2 and m["groups"] and m["links"]
    vistas = json.dumps(caso_patron.archivos["views.json"])
    for t in ("FloorPlan", "Section", "Elevation", "Detail", "DraftingView", "Legend"):
        assert t in vistas
    assert len([k for k in caso_patron.archivos if k.startswith("schedules/")]) == 3
    assert len(caso_patron.archivos["sheets.json"]["sheets"]) == 4


def test_zip_y_carpeta_validan(raiz):
    for ruta in (raiz / "caso_patron" / "caso_patron.bimbridge", raiz / "caso_patron" / "paquete"):
        r = validar_paquete(leer_paquete(ruta))
        assert r.es_valido, _problemas(r)


# --- alteraciones que el contrato debe rechazar ------------------------------------------

def _primero(paquete, lista):
    return paquete.model["elements"][lista][0]


ALTERACIONES = {
    "muro_sin_altura": (lambda p: _primero(p, "walls").pop("height"), "height"),
    "muro_linea_inventada": (lambda p: _primero(p, "walls").update(locationLine="OutsideFace"), "locationLine"),
    "muro_campo_extra": (lambda p: _primero(p, "walls").update(alturaMagica=3), "alturaMagica"),
    "uniqueid_mal_formado": (lambda p: _primero(p, "walls").update(uniqueId="123"), "uniqueId"),
    "arco_sin_signo": (lambda p: [w for w in p.model["elements"]["walls"] if w["locationCurve"]["type"] == "arc"][0]["locationCurve"].update(arcAngle=0), "arcAngle"),
    "puerta_ancho_cero": (lambda p: _primero(p, "doors").update(width=0), "width"),
    "puerta_sin_anfitrion": (lambda p: _primero(p, "doors").pop("hostUniqueId"), "hostUniqueId"),
    "losa_contorno_2_puntos": (lambda p: _primero(p, "floors")["outline"][0].update(points=[{"x": 0, "y": 0}, {"x": 1, "y": 0}]), "points"),
    "cubierta_perimetro_sin_bordes": (lambda p: _primero(p, "roofs").pop("edges"), "edges"),
    "zona_sin_contorno": (lambda p: _primero(p, "rooms").pop("boundary"), "boundary"),
    "unidad_pies": (lambda p: p.manifest["units"].update(length="ft"), "length"),
    "version_esquema_vieja": (lambda p: p.manifest.update(schemaVersion="3.0.0"), "schemaVersion"),
    "fecha_invalida": (lambda p: p.manifest.update(exportedAt="ayer"), "exportedAt"),
    "ruta_desconocida": (lambda p: _primero(p, "walls").update(route="Z"), "route"),
    "tabla_sin_campos": (lambda p: p.archivos["schedules/Tabla de puertas.json"].update(fields=[]), "fields"),
    "seccion_sin_crop": (lambda p: p.archivos["views.json"]["views"][2].pop("cropBox"), "cropBox"),
}


@pytest.mark.parametrize("nombre", ALTERACIONES)
def test_alteracion_rechazada(caso_patron, nombre):
    alterar, pista = ALTERACIONES[nombre]
    alterar(caso_patron)
    r = validar_paquete(caso_patron)
    assert not r.es_valido, f"{nombre} debía rechazarse"
    assert pista in " ".join(t for _, t in _problemas(r)), _problemas(r)


# --- integridad de referencias -------------------------------------------------------------

def test_referencia_a_nivel_inexistente(caso_patron):
    _primero(caso_patron, "walls")["levelUniqueId"] = "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-0000ffff"
    r = validar_paquete(caso_patron)
    assert not r.es_valido
    assert "0000ffff" in str(r.problemas_por_archivo["(referencias)"][0])


def test_uniqueid_repetido(caso_patron):
    muros = caso_patron.model["elements"]["walls"]
    muros[1]["uniqueId"] = muros[0]["uniqueId"]
    r = validar_paquete(caso_patron)
    assert any("repetido" in str(p) for p in r.problemas_por_archivo["(referencias)"])


def test_forma_sin_geometria(caso_patron):
    caso_patron.model["geometries"].pop("muro_cortina")
    r = validar_paquete(caso_patron)
    assert any("muro_cortina" in str(p) for p in r.problemas_por_archivo["(referencias)"])


def test_malla_con_indice_fuera_de_rango(caso_patron):
    caso_patron.model["geometries"]["muro_cortina"]["faces"][0] = [0, 1, 99]
    r = validar_paquete(caso_patron)
    assert any("fuera de rango" in str(p) for p in r.problemas_por_archivo["(referencias)"])


def test_vista_de_hoja_que_no_viene_no_invalida_el_paquete(caso_patron):
    # Se puede exportar planos sin vistas, y las tablas aún no se exportan: lo avisa la etapa de planos.
    caso_patron.archivos["sheets.json"]["sheets"][0]["viewports"][0]["viewUniqueId"] = "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f-0000eeee"
    r = validar_paquete(caso_patron)
    assert r.es_valido


def test_falta_manifest(caso_patron):
    caso_patron.archivos.pop("manifest.json")
    r = validar_paquete(caso_patron)
    assert not r.es_valido and "manifest.json" in r.problemas_por_archivo
