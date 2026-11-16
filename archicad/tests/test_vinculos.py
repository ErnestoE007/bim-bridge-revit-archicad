"""Fase 17 · Modelos vinculados: cada uno en su .pln junto al proyecto, colocado como módulo vinculado (P22)."""
import json
import shutil

import pytest

from bimbridge_ac import vinculos
from bimbridge_ac.contrato import leer_paquete
from bimbridge_ac.errores import ErrorBimBridge
from bimbridge_ac.estado_mapeo import EstadoMapeo

UID = "0f6a1b2c-3d4e-4f50-8a6b-7c8d9e0f1a2b-0004c1a2"
TRANSFORM = {"origin": {"x": 20, "y": 0, "z": 0}, "basisX": {"x": 1, "y": 0, "z": 0},
             "basisY": {"x": 0, "y": 1, "z": 0}, "basisZ": {"x": 0, "y": 0, "z": 1}}


def _modelo(archivo="links/Estructura vecina.bimbridge"):
    return {"links": [{"uniqueId": UID, "fileName": "Caso Patron - Estructura vecina.rvt", "transform": TRANSFORM,
                       "bimbridgeFile": archivo}]}


@pytest.fixture
def entorno(tmp_path):
    paquete = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    (paquete / "links" / "Estructura vecina.bimbridge").mkdir(parents=True)
    pln = tmp_path / "BIM Bridge" / "Caso Patron.pln"
    pln.write_bytes(b"pln")
    proyecto = {"isUntitled": False, "isTeamwork": False, "projectPath": str(pln), "projectName": "Caso Patron"}
    return paquete, pln, proyecto


class ArchicadVinculos:
    """Lo que hace falta de Archicad para los vínculos: proyecto abierto, guardar, capas y módulos."""

    def __init__(self, pln):
        self.abierto = str(pln)
        self.llamadas: list[tuple[str, object]] = []
        self.capas = [{"name": "Capa general", "index": 1}]
        self.ejemplares: list[str] = []

    def tapir(self, comando, p=None):
        self.llamadas.append((comando, p))
        if comando == "GetProjectInfo":
            return {"projectPath": self.abierto, "isUntitled": False, "isTeamwork": False}
        if comando == "OpenProject":
            self.abierto = p["projectFilePath"]
            return {"success": True}
        if comando == "SaveProject":
            return {"success": True}
        if comando == "GetAllElements":
            return {"elements": [{"elementId": {"guid": "AAAAAAAA-0000-0000-0000-000000000001"}}]}
        if comando == "GetAttributesByType":
            return {"attributes": [{"name": c["name"], "index": c["index"], "attributeId": {"guid": f"L{c['index']}"}}
                                   for c in self.capas]}
        if comando == "GetLayers":
            pedidas = {x["attributeId"]["guid"] for x in p["attributeIds"]}
            return {"layers": [{"name": c["name"], "isHidden": c.get("isHidden", False), "isLocked": False}
                               for c in self.capas if f"L{c['index']}" in pedidas]}
        if comando == "CreateLayers":
            for d in p["layerDataArray"]:
                existente = next((c for c in self.capas if c["name"] == d["name"]), None)
                if existente is None:
                    self.capas.append({"name": d["name"], "index": len(self.capas) + 1})
                elif p.get("overwriteExisting"):
                    existente["isHidden"] = d.get("isHidden", False)
            return {}
        if comando == "GetNavigatorItemTree":
            return {"navigatorItemTree": {"rootItem": {"type": "StoryItem", "prefix": "0", "navigatorItemId": {"guid": "N0"}}}}
        if comando == "GetElementsByType":
            return {"elements": [{"elementId": {"guid": g}} for g in self.ejemplares]}
        if comando == "CreateHotlinkNodes":
            return {"hotlinkNodes": [{"hotlinkNodeId": {"guid": "NODO"}, "existing": False} for _ in p["hotlinkNodes"]]}
        if comando == "CreateHotlinkInstances":
            g = f"BBBBBBBB-0000-0000-0000-00000000000{len(self.ejemplares) + 1}"
            self.ejemplares.append(g)
            return {"elements": [{"elementId": {"guid": g}}]}
        return {}

    def comandos(self):
        return [c for c, _ in self.llamadas]


def test_cada_vinculo_va_en_su_archivo_junto_al_proyecto(entorno):
    paquete, pln, proyecto = entorno
    plan = vinculos.planificar(_modelo(), paquete, proyecto)
    v = plan.pendientes[0]
    assert v.accion == "crear" and v.destino == pln.parent / "Caso Patron - vínculos" / "Caso Patron - Estructura vecina.pln"
    assert "Tu proyecto se guarda antes y después" in plan.describir()[1]


@pytest.mark.parametrize("cambio, motivo", [
    (lambda m, p: m["links"][0].update(bimbridgeFile=None), "no exportó su paquete"),
    (lambda m, p: m["links"][0].update(bimbridgeFile="links/otro.bimbridge"), "Falta su paquete"),
    (lambda m, p: p.update(isUntitled=True, projectPath=None), "Guarda tu proyecto"),
    (lambda m, p: p.update(isTeamwork=True), "Teamwork"),
])
def test_lo_que_no_se_puede_vincular_se_explica(entorno, cambio, motivo):
    paquete, _pln, proyecto = entorno
    modelo = _modelo()
    cambio(modelo, proyecto)
    plan = vinculos.planificar(modelo, paquete, proyecto)
    assert plan.pendientes == [] and motivo in plan.avisos[0]


def test_guarda_importa_en_la_copia_vuelve_y_coloca_el_modulo_en_el_origen(entorno):
    paquete, pln, proyecto = entorno
    plan = vinculos.planificar(_modelo(), paquete, proyecto)
    falso = ArchicadVinculos(pln)
    estado = EstadoMapeo("doc")
    vistos = []
    resultados = vinculos.aplicar(falso, plan, estado, lambda c, v: vistos.append(c.abierto) or "12 elementos")
    destino = plan.pendientes[0].destino
    assert destino.read_bytes() == b"pln"                   # copia del proyecto
    assert vistos == [str(destino)]                          # se importó con el archivo del vínculo abierto
    cmds = falso.comandos()
    assert cmds.index("SaveProject") < cmds.index("OpenProject")      # guardar antes de cambiar de proyecto
    assert "DeleteElements" in cmds                           # la copia se vacía la primera vez
    assert falso.abierto == str(pln) and cmds[-1] == "SaveProject"
    ej = next(p for c, p in falso.llamadas if c == "CreateHotlinkInstances")["hotlinkInstances"][0]
    assert ej["origin"] == {"x": 0.0, "y": 0.0, "z": 0.0} and ej["floorIndex"] == 0 and ej["adjustLevelDiffs"] is False
    assert ej["layerIndex"] == next(c["index"] for c in falso.capas if c["name"] == vinculos.CAPA)
    nodo = next(p for c, p in falso.llamadas if c == "CreateHotlinkNodes")["hotlinkNodes"][0]
    assert nodo["sourceLocation"] == str(destino) and nodo["storyRangeType"] == "AllStories"
    assert resultados[0].accion == "colocado" and estado.guid_de(UID) == resultados[0].guid

    # Segunda vez: el archivo ya existe (no se copia ni se vacía) y el módulo se relee, sin otro ejemplar.
    plan2 = vinculos.planificar(_modelo(), paquete, proyecto)
    assert plan2.pendientes[0].accion == "actualizar"
    falso.llamadas.clear()
    r2 = vinculos.aplicar(falso, plan2, estado, lambda c, v: "12 elementos")
    cmds = falso.comandos()
    assert "DeleteElements" not in cmds and "CreateHotlinkInstances" not in cmds and "UpdateHotlinks" in cmds
    assert r2[0].accion == "sin_cambios" and len(falso.ejemplares) == 1


def test_si_falla_el_vinculo_vuelve_al_proyecto_y_no_coloca_nada(entorno):
    paquete, pln, proyecto = entorno
    plan = vinculos.planificar(_modelo(), paquete, proyecto)
    falso = ArchicadVinculos(pln)

    def falla(c, v):
        raise ErrorBimBridge("Archicad no respondió")

    r = vinculos.aplicar(falso, plan, None, falla)
    assert falso.abierto == str(pln) and "CreateHotlinkInstances" not in falso.comandos()
    assert "Archicad no respondió" in r[0].errores[0]


def test_leer_el_paquete_no_mezcla_los_de_los_vinculos(entorno):
    paquete, _pln, _proyecto = entorno
    (paquete / "model.json").write_text(json.dumps({"x": 1}), encoding="utf-8")
    (paquete / "links" / "Estructura vecina.bimbridge" / "model.json").write_text("{}", encoding="utf-8")
    assert list(leer_paquete(paquete).archivos) == ["model.json"]


def test_si_el_paquete_del_vinculo_no_cambio_no_se_vuelve_a_abrir(entorno):
    paquete, pln, proyecto = entorno
    (paquete / "links" / "Estructura vecina.bimbridge" / "model.json").write_text('{"a": 1}', encoding="utf-8")
    falso = ArchicadVinculos(pln)
    estado = EstadoMapeo("doc")
    vinculos.aplicar(falso, vinculos.planificar(_modelo(), paquete, proyecto, estado), estado, lambda c, v: "3 elementos")

    plan = vinculos.planificar(_modelo(), paquete, proyecto, estado, set(falso.ejemplares))
    assert plan.pendientes == [] and len(plan.sin_cambios) == 1 and plan.describir() == []
    # Borrado a mano en Archicad: se vuelve a colocar.
    assert vinculos.planificar(_modelo(), paquete, proyecto, estado, set()).pendientes[0].accion == "actualizar"
    (paquete / "links" / "Estructura vecina.bimbridge" / "model.json").write_text('{"a": 2}', encoding="utf-8")
    assert vinculos.planificar(_modelo(), paquete, proyecto, estado, set(falso.ejemplares)).pendientes[0].accion == "actualizar"


def test_las_capas_del_vinculo_ocultas_en_el_anfitrion_se_muestran(entorno):
    """Casa Larrea: «Estructura - Vigas» estaba oculta en la combinación del anfitrión y el módulo llegaba sin vigas."""
    paquete, pln, proyecto = entorno
    plan = vinculos.planificar(_modelo(), paquete, proyecto)
    falso = ArchicadVinculos(pln)
    falso.capas += [{"name": "Estructura - Vigas", "index": 2, "isHidden": True},
                    {"name": "- Oculto", "index": 3, "isHidden": True}]

    def importar(c, v):
        v.capas = ["Estructura - Vigas"]
        return "907 vigas"

    vinculos.aplicar(falso, plan, EstadoMapeo("doc"), importar)
    oculta = {c["name"]: c.get("isHidden", False) for c in falso.capas}
    assert oculta["Estructura - Vigas"] is False
    assert oculta["- Oculto"] is True          # las capas que el vínculo no usa se quedan como el usuario las tenía
