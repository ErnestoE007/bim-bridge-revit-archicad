"""Fase 6 · Puertas, ventanas y huecos: lado de apertura y bisagra (P7), posición, alféizar y reimportación."""
import copy
import math
import shutil

import pytest

from bimbridge_ac import aberturas, importacion
from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.muros import Linea, linea_desde_archicad
from test_muros import _reescribir
from test_paleta import ArchicadFalso

ETIQUETA = aberturas.ETIQUETA


# --- reglas de P7 ------------------------------------------------------------------------------

@pytest.mark.parametrize("cara, mano, o_side, reflejada", [
    # Muro de prueba (100,0)→(106,0): con oSide falso abre hacia -y; bisagra F,F inicio · T,F fin · F,T fin · T,T inicio.
    ((0, -1), (-1, 0), False, False),
    ((0, 1), (1, 0), True, False),
    ((0, -1), (1, 0), False, True),
    ((0, 1), (-1, 0), True, True),
])
def test_lado_y_bisagra_como_en_p7(cara, mano, o_side, reflejada):
    assert aberturas.lados((1, 0), cara, mano) == (o_side, reflejada)


def test_en_un_arco_la_distancia_es_longitud_de_arco():
    # P7: centerOffset = 1 en un arco de radio 3 cae a 19,1° del inicio.
    linea = linea_desde_archicad((3, 0), (0, 3), math.pi / 2)
    p = (3 * math.cos(1 / 3), 3 * math.sin(1 / 3))
    s = aberturas.situar(linea, p)
    assert s.distancia == pytest.approx(1.0) and math.degrees(1 / 3) == pytest.approx(19.1, abs=0.05)
    assert s.tangente == pytest.approx((-math.sin(1 / 3), math.cos(1 / 3)))


def test_en_un_recto_proyecta_sobre_la_cara_exterior():
    s = aberturas.situar(Linea((12, -0.125), (0, -0.125)), (3, 0))
    assert s.distancia == pytest.approx(9.0) and s.punto == pytest.approx((3, -0.125)) and s.tangente == pytest.approx((-1, 0))


def test_la_revision_detecta_sentido_y_medidas_distintas():
    esperado = {"centerOffset": 3.0, "width": 0.9, "height": 2.1, "sillHeight": 0.0, "oSide": False, "reflected": True}
    assert aberturas.revisar_abertura(esperado, dict(esperado)) == []
    fallos = aberturas.revisar_abertura(esperado, {**esperado, "oSide": True, "reflected": False, "sillHeight": 0.1})
    assert len(fallos) == 3 and any("lado contrario" in f for f in fallos) and any("alféizar" in f for f in fallos)


# --- contra el Archicad simulado -----------------------------------------------------------------

@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA], informe


def _por_uid(falso, items):
    return {it["revitUniqueId"]: falso.muros.aberturas[it["archicadGuid"]] for it in items if it.get("archicadGuid")}


def test_caso_patron_cada_puerta_abre_y_gira_como_en_revit(paquete, caso_patron):
    falso = ArchicadFalso()
    _prep, items, informe = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sum(1 for it in items if it["status"] == "created") == 8
    assert [it["name"] for it in items if it["status"] == "skipped"] == ["Patinillo · 00001039"]

    elementos = caso_patron.model["elements"]
    guid = {it["revitUniqueId"]: it["archicadGuid"] for it in items if it["status"] == "created"}
    for e in elementos["doors"] + elementos["windows"]:
        centro, abre, bisagra = falso.muros.en_planta(guid[e["uniqueId"]])
        cara, mano = e["facingOrientation"], e["handOrientation"]
        assert abre == pytest.approx((cara["x"], cara["y"]), abs=1e-9), e["mark"]
        assert bisagra == pytest.approx((mano["x"], mano["y"]), abs=1e-9), e["mark"]
        # El centro queda sobre la cara exterior, a la altura del de Revit a lo largo del muro.
        desvio = (centro[0] - e["location"]["x"], centro[1] - e["location"]["y"])
        assert abs(desvio[0] * mano["x"] + desvio[1] * mano["y"]) < 1e-6, e["mark"]
        assert math.hypot(*desvio) < 0.3, e["mark"]
        a = falso.muros.aberturas[guid[e["uniqueId"]]]
        assert a["sillHeight"] == pytest.approx(e["sillHeight"]) and a["width"] == pytest.approx(e["width"])

    hueco = next(a for a in falso.muros.aberturas.values() if a["tipo"] == "Opening")
    # Muro este x=12, cara exterior en x=12 y 250 mm de espesor: eje en 11,875; hueco de 5 a 6 m → centro en y=5,5.
    assert hueco["basePoint"] == pytest.approx({"x": 11.875, "y": 5.5, "z": 0.5})
    assert (hueco["width"], hueco["height"]) == pytest.approx((1.0, 2.0))
    capas = {h["index"]: h["name"] for h in falso.attrs["Layer"]}
    assert {capas[a["capa"]] for a in falso.muros.aberturas.values() if a["tipo"] != "Opening"} == {
        "Carpintería - Puertas", "Carpintería - Ventanas"}
    # Archicad no deja cambiar la capa de un hueco: ni se intenta ni se avisa.
    assert hueco["capa"] == 1 and not any(it["hint"] for it in items if it["name"].startswith("Hueco"))
    informe.guardar(paquete.parent)  # valida report.json contra el esquema


def test_segunda_importacion_no_duplica_y_un_cambio_recrea_solo_esa(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    _prep, items, _ = _importar(falso, paquete)
    assert {it["status"] for it in items if it["name"] != "Patinillo · 00001039"} == {"unchanged"}
    assert len(falso.muros.aberturas) == 8
    assert "CreateDoors" not in falso.enviados[-20:]

    def ensanchar(modelo):
        modelo["elements"]["doors"][0]["width"] = 1.0
    _reescribir(paquete, ensanchar)
    _prep, items, _ = _importar(falso, paquete)
    assert [it["name"] for it in items if it["status"] == "updated"] == ["Puerta «P1»"]
    assert len(falso.muros.aberturas) == 8
    assert sorted(a["width"] for a in falso.muros.aberturas.values() if a["tipo"] == "Door") == [0.9, 0.9, 0.9, 1.0]


def test_si_el_muro_cambia_sus_puertas_se_recolocan(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)

    def alargar_sur(modelo):
        modelo["elements"]["walls"][0]["locationCurve"]["end"]["x"] = 13.0
    _reescribir(paquete, alargar_sur)
    _prep, items, _ = _importar(falso, paquete)
    assert sorted(it["name"] for it in items if it["status"] == "updated") == ["Puerta «P1»", "Puerta «P2»"]
    assert [it for it in items if it["status"] == "error"] == []


def test_puerta_borrada_a_mano_se_vuelve_a_crear(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    falso.muros.aberturas.pop(next(iter(falso.muros.aberturas)))
    _prep, items, _ = _importar(falso, paquete)
    assert sum(1 for it in items if it["status"] == "created") == 1 and len(falso.muros.aberturas) == 8


def test_sin_muro_en_el_paquete_se_omite_con_su_motivo(caso_patron):
    modelo = copy.deepcopy(caso_patron.model)
    modelo["elements"]["walls"] = [w for w in modelo["elements"]["walls"] if not w["uniqueId"].endswith("00001024")]
    plan = aberturas.planificar(modelo, cargar_configuracion(), {"Door": [], "Window": []})
    motivos = {nombre: motivo for _u, _c, nombre, motivo in plan.omitidos}
    assert "no está en el paquete" in motivos["Puerta «P1»"] and "no está en el paquete" in motivos["Puerta «P2»"]


def test_sin_favoritos_avisa_y_usa_la_herramienta_por_defecto(caso_patron):
    plan = aberturas.planificar(caso_patron.model, cargar_configuracion(), {"Door": [], "Window": []})
    assert all(a.favorito is None for a in plan.aberturas)
    assert any("herramienta por defecto" in a for a in plan.avisos)


def test_paquete_antiguo_sin_orientacion_usa_las_casillas_de_volteo(paquete):
    def quitar(modelo):
        for e in modelo["elements"]["doors"] + modelo["elements"]["windows"]:
            e.pop("facingOrientation"), e.pop("handOrientation")
    _reescribir(paquete, quitar)
    falso = ArchicadFalso()
    prep, items, _ = _importar(falso, paquete)
    assert any("casillas de volteo" in a for a in prep.plan_aberturas.avisos)
    assert [it for it in items if it["status"] == "error"] == []
    # Con las casillas se llega al mismo resultado que con los vectores.
    guid = {it["name"]: it["archicadGuid"] for it in items if it.get("archicadGuid")}
    _centro, abre, bisagra = falso.muros.en_planta(guid["Puerta «P2»"])
    assert abre == pytest.approx((0, 1), abs=1e-9) and bisagra == pytest.approx((-1, 0), abs=1e-9)


def test_puerta_en_muro_curvo_aunque_archicad_lo_guarde_al_reves(paquete):
    # Muro curvo antihorario (9,8)→(6,11) con el exterior hacia el centro: Archicad lo guarda desde la otra cara.
    def puerta_en_arco(modelo):
        curvo = next(w for w in modelo["elements"]["walls"] if w["uniqueId"].endswith("0000102a"))
        curvo["orientation"] = {"x": -0.707107, "y": -0.707107}
        base = modelo["elements"]["doors"][0]
        ang = math.pi / 4
        modelo["elements"]["doors"].append({
            **base, "uniqueId": base["uniqueId"][:-8] + "00009040", "hostUniqueId": curvo["uniqueId"], "mark": "P5",
            "location": {"x": 6 + 3 * math.cos(ang), "y": 8 + 3 * math.sin(ang), "z": 0.0},
            "distanceAlongHost": 3 * ang,
            "facingOrientation": {"x": -math.cos(ang), "y": -math.sin(ang)},
            "handOrientation": {"x": -math.sin(ang), "y": math.cos(ang)}})
    _reescribir(paquete, puerta_en_arco)
    falso = ArchicadFalso()
    _prep, items, _ = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    p5 = next(it for it in items if it["name"] == "Puerta «P5»")
    centro, abre, bisagra = falso.muros.en_planta(p5["archicadGuid"])
    ang = math.pi / 4
    assert math.atan2(centro[1] - 8, centro[0] - 6) == pytest.approx(ang, abs=1e-6)
    assert abre == pytest.approx((-math.cos(ang), -math.sin(ang)), abs=1e-6)
    assert bisagra == pytest.approx((-math.sin(ang), math.cos(ang)), abs=1e-6)


def test_en_un_apilado_va_al_miembro_de_su_altura(caso_patron):
    modelo = caso_patron.model
    apilado = next(w for w in modelo["elements"]["walls"] if w.get("kind") == "Stacked")
    miembros = sorted((w for w in modelo["elements"]["walls"] if w.get("stackedParentUniqueId") == apilado["uniqueId"]),
                      key=lambda w: w.get("baseOffset", 0.0))
    guid = {m["uniqueId"]: f"G{i}" for i, m in enumerate(miembros)}
    puerta = {**modelo["elements"]["doors"][0], "hostUniqueId": apilado["uniqueId"]}
    a = aberturas.AberturaPlan(puerta, "P", "OST_Doors", apilado, "Capa", None, "crear")
    alto = miembros[0].get("baseOffset", 0.0) + miembros[0]["height"]
    z = puerta["sillHeight"] + puerta["height"] / 2
    esperado = "G0" if z <= alto else "G1"
    assert aberturas.muro_anfitrion(a, guid, aberturas.miembros_de_apilados(modelo["elements"]["walls"])) == esperado
    arriba = {**puerta, "sillHeight": alto + 0.2, "height": 0.5}
    a = aberturas.AberturaPlan(arriba, "V", "OST_Windows", apilado, "Capa", None, "crear")
    assert aberturas.muro_anfitrion(a, guid, aberturas.miembros_de_apilados(modelo["elements"]["walls"])) == "G1"


def test_la_preparacion_lo_describe(paquete):
    falso = ArchicadFalso()
    prep = importacion.preparar(falso, paquete)
    seccion = next(s for s in prep.secciones if s.titulo == ETIQUETA)
    assert seccion.lineas == ["Crear 4 puertas", "Crear 3 ventanas", "Crear 1 hueco en muro"]
    assert "4 puertas" in prep.resumen_manifiesto["Contenido"]
