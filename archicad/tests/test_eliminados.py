"""Fase 18 · Reimportación: borrar lo que se borró en Revit (con casilla), avisar de lo editado a mano y reservar
en Teamwork."""
import shutil

import pytest

from bimbridge_ac import eliminados, importacion
from bimbridge_ac.estado_mapeo import EstadoMapeo
from test_muros import _reescribir
from test_paleta import ArchicadFalso

ETIQUETA = eliminados.ETIQUETA


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete, borrar=False):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    prep.plan_eliminados.borrar = borrar
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, informe


def _quitar_puerta(modelo):
    modelo["elements"]["doors"].pop(0)


def test_lo_borrado_en_revit_solo_se_borra_si_se_marca(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    puertas = sum(1 for a in falso.muros.aberturas.values() if a["tipo"] == "Door")
    _reescribir(paquete, _quitar_puerta)

    prep, informe = _importar(falso, paquete)
    assert [b.categoria for b in prep.plan_eliminados.elementos] == ["OST_Doors"]
    assert "1 puertas" in prep.plan_eliminados.describir()[0]
    # Las etapas de siempre ya no lo avisan por su cuenta.
    assert not prep.plan_aberturas.avisos or not any("ya no están" in a for a in prep.plan_aberturas.avisos)
    omitidos = [it for it in informe.items if it["category"] == ETIQUETA]
    assert [it["status"] for it in omitidos] == ["skipped"] and omitidos[0]["archicadGuid"]
    assert sum(1 for a in falso.muros.aberturas.values() if a["tipo"] == "Door") == puertas

    prep, informe = _importar(falso, paquete, borrar=True)
    assert [it["status"] for it in informe.items if it["category"] == ETIQUETA] == ["deleted"]
    assert sum(1 for a in falso.muros.aberturas.values() if a["tipo"] == "Door") == puertas - 1
    # Ya olvidado: la siguiente importación no lo vuelve a proponer.
    prep, _ = _importar(falso, paquete)
    assert prep.plan_eliminados.elementos == []


def test_lo_que_no_se_exporto_esta_vez_no_se_propone_borrar():
    estado = EstadoMapeo("doc")
    uid = "0f6a1b2c-3d4e-4f50-8a6b-7c8d9e0f1a2b-0004c1a2"
    estado.registrar({"uniqueId": uid, "category": "OST_Doors"}, "AAAAAAAA-0000-0000-0000-000000000001", "CreateDoors")
    modelo = {"elements": {"walls": [{"uniqueId": "x", "category": "OST_Walls"}]}, "exportedCategories": ["OST_Walls"]}
    assert eliminados.planificar(modelo, estado, {"AAAAAAAA-0000-0000-0000-000000000001"}).elementos == []
    modelo["exportedCategories"].append("OST_Doors")
    assert len(eliminados.planificar(modelo, estado, {"AAAAAAAA-0000-0000-0000-000000000001"}).elementos) == 1
    # Borrado a mano en Archicad: no hay nada que borrar.
    assert eliminados.planificar(modelo, estado, set()).elementos == []


def test_tramos_dentro_de_su_escalera_y_piezas_ifc_no_cuentan_como_borrados():
    estado = EstadoMapeo("doc")
    tramo, escalera = "aaaaaaaa-0000-0000-0000-000000000000-00000001", "aaaaaaaa-0000-0000-0000-000000000000-00000002"
    estado.registrar({"uniqueId": tramo, "category": "OST_StairsRun"}, "AAAAAAAA-0000-0000-0000-000000000001", "CreateStairs")
    estado.registrar({"uniqueId": escalera + "#ifc-2", "category": "OST_StairsRailing"},
                     "AAAAAAAA-0000-0000-0000-000000000002", "IFCFileOperation")
    modelo = {"elements": {"stairs": [{"uniqueId": "e", "category": "OST_Stairs", "runs": [{"uniqueId": tramo}]}],
                           "ifc": [{"uniqueId": escalera, "category": "OST_StairsRailing"}]}}
    vivos = {"AAAAAAAA-0000-0000-0000-000000000001", "AAAAAAAA-0000-0000-0000-000000000002"}
    assert eliminados.planificar(modelo, estado, vivos).elementos == []
    modelo["elements"]["stairs"] = []
    modelo["exportedCategories"] = ["OST_Stairs"]
    assert [b.categoria for b in eliminados.planificar(modelo, estado, vivos).elementos] == ["OST_StairsRun"]


def test_lo_editado_a_mano_se_avisa_antes_de_pisarlo(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    estado = next((paquete.parent / "estado").glob("*.json")).read_text(encoding="utf-8")
    assert eliminados.CAMPO_HUELLA in estado

    # Alguien estira a mano el primer muro (su caja 3D cambia) y en Revit ese muro también cambia.
    prep, _ = _importar(falso, paquete)
    assert prep.plan_eliminados.editados == []
    guid = next(iter(falso.muros.muros))
    caja = falso.muros._Get3DBoundingBoxes
    falso.muros._Get3DBoundingBoxes = lambda p: {"boundingBoxes3D": [
        {"boundingBox3D": {"xMin": 0, "xMax": 99, "yMin": 0, "yMax": 1, "zMin": 0, "zMax": 3}}
        if e["elementId"]["guid"] == guid else c for e, c in zip(p["elements"], caja(p)["boundingBoxes3D"])]}

    def alargar_sur(modelo):
        modelo["elements"]["walls"][0]["locationCurve"]["end"]["x"] = 13.0
    _reescribir(paquete, alargar_sur)
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    assert len(prep.plan_eliminados.editados) == 1
    seccion = next(s for s in prep.secciones if s.titulo == ETIQUETA)
    assert "Editado a mano en Archicad" in seccion.avisos[0]


class Teamwork:
    def __init__(self, respuesta):
        self.respuesta = respuesta
        self.llamadas = []

    def tapir(self, comando, p=None):
        self.llamadas.append((comando, p))
        return self.respuesta


def test_teamwork_reserva_antes_de_cambiar():
    t = Teamwork({"executionResults": [{"success": True}, {"success": False}]})
    avisos = eliminados.reservar(t, ["A", "B"])
    assert t.llamadas[0][0] == "ReserveElements" and "1 elementos están reservados por otro" in avisos[0]
    assert eliminados.reservar(Teamwork({"executionResults": [{"success": True}]}), ["A"]) == []
    assert eliminados.reservar(t, []) == []


class Guardable:
    def __init__(self, respuesta):
        self.respuesta = respuesta
        self.llamadas = []

    def tapir(self, comando, p=None):
        self.llamadas.append(comando)
        return self.respuesta


def test_al_acabar_se_guarda_el_proyecto(paquete):
    from bimbridge_ac.informe import Informe
    falso = ArchicadFalso()
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    c = Guardable({"success": True})
    prep.proyecto = {"projectPath": r"E:\BIM Bridge\Caso Patron.pln", "isUntitled": False}
    inf = Informe("x")
    importacion.guardar_proyecto(c, prep, inf)
    assert c.llamadas == ["SaveProject"] and inf.guardado == "Proyecto guardado: Caso Patron.pln"

    prep.proyecto = {"isUntitled": True}
    inf = Informe("x")
    importacion.guardar_proyecto(Guardable({}), prep, inf)
    assert inf.items[0]["status"] == "skipped" and "Guardar como" in inf.items[0]["hint"]

    prep.proyecto = {"projectPath": "a.pln"}
    inf = Informe("x")
    importacion.guardar_proyecto(Guardable({"success": False, "error": {"message": "solo lectura"}}), prep, inf)
    assert inf.items[0]["status"] == "error" and "solo lectura" in inf.items[0]["message"]

    prep.proyecto = {"projectPath": "a.pln", "isTeamwork": True}
    c = Guardable({})
    importacion.guardar_proyecto(c, prep, Informe("x"))
    assert c.llamadas == []


def test_de_las_formas_solo_se_lee_la_caja():
    """GetDetailsOfElements de una Forma trae su malla entera (lentísimo): de las Formas basta la caja."""
    forma, muro = "AAAAAAAA-0000-0000-0000-000000000001", "AAAAAAAA-0000-0000-0000-000000000002"
    pedidos = []

    class Cliente:
        def tapir(self, comando, parametros=None):
            pedidos.append((comando, [e["elementId"]["guid"] for e in parametros["elements"]]))
            if comando == "Get3DBoundingBoxes":
                return {"boundingBoxes3D": [{"boundingBox3D": {"xMin": 0, "xMax": 1}} for _ in parametros["elements"]]}
            return {"detailsOfElements": [{"type": "Wall", "floorIndex": 0, "layerIndex": 1}]}

    salida = eliminados.huellas(Cliente(), [forma, muro], {forma})
    assert pedidos[1] == ("GetDetailsOfElements", [muro])
    assert salida[forma].startswith(eliminados.SOLO_CAJA) and len(salida[forma]) == 64
    assert len(salida[muro]) == 64 and not salida[muro].startswith(eliminados.SOLO_CAJA)

    # Una huella completa de antes no se compara con una «solo caja» de ahora: no cuenta como editada a mano.
    estado = EstadoMapeo("doc")
    uid = "0f6a1b2c-3d4e-4f50-8a6b-7c8d9e0f1a2b-0004c1a2"
    estado.registrar({"uniqueId": uid, "category": "OST_GenericModel"}, forma, "CreateMorphs")
    estado.entradas[uid][eliminados.CAMPO_HUELLA] = "0" * 64
    assert eliminados.editados(Cliente(), estado, {uid: "forma"}) == []
