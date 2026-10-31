"""Fase 17 · Vía IFC: muros cortina y barandillas fusionados desde el IFC de Revit (P23)."""
from pathlib import Path

import pytest

from bimbridge_ac import ifc
from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.estado_mapeo import EstadoMapeo

MURO = "344299ef-71ac-4ff8-b700-5c068a8ad0aa-0002921d"
BARANDILLA = "344299ef-71ac-4ff8-b700-5c068a8ad0aa-00029292"
G_MURO, G_PANEL, G_BARANDILLA = "0qGfdlSQnF_BS0N0QAY4At", "0qGfdlSQnF_BS0N0QAY4Aq", "0qGfdlSQnF_BS0N0QAY48u"

# Lo justo del IFC de Revit: el muro cortina agrupa su panel (IfcRelAggregates).
TEXTO_IFC = f"""ISO-10303-21;
DATA;
#46=IFCCURTAINWALL('{G_MURO}',#6,'Muro cortina:Fachada vidrio 1,5 m:168477',$,$,#45,$,'168477');
#82=IFCPLATE('{G_PANEL}',#6,'Panel de sistema:Acristalado:168478',$,$,#81,#75,'168478');
#198=IFCRAILING('{G_BARANDILLA}',#6,'Barandilla:Panel de vidrio:168594',$,$,#86,#197,'168594',.NOTDEFINED.);
#90=IFCRELAGGREGATES('1aBcDeFgHiJkLmNoPqRsTu',#6,$,$,#46,(#82));
ENDSEC;
"""


def _modelo():
    return {"ifcFile": "ifc/elementos.ifc", "elements": {"ifc": [
        {"uniqueId": MURO, "category": "OST_Walls", "typeName": "Fachada vidrio 1,5 m", "route": "H", "ifcGuid": G_MURO},
        {"uniqueId": BARANDILLA, "category": "OST_StairsRailing", "typeName": "Panel de vidrio", "route": "H",
         "ifcGuid": G_BARANDILLA}]}}


@pytest.fixture
def paquete(tmp_path):
    p = tmp_path / "Caso Patron.bimbridge"
    (p / "ifc").mkdir(parents=True)
    (p / "ifc" / "elementos.ifc").write_text(TEXTO_IFC, encoding="utf-8")
    return p


class ArchicadIfc:
    """Fusionar crea un Objeto por elemento IFC con el GlobalId de origen; el muro cortina, con el de su panel."""

    def __init__(self, origen=(G_PANEL, G_BARANDILLA)):
        self.elementos = {"AAAAAAAA-0000-0000-0000-000000000001": None}
        self.origen = origen
        self.llamadas: list[tuple[str, object]] = []
        self.capas = [{"name": "Capa general", "index": 1}, {"name": "A-GLAZ-CURT-OTLN.Modelo IFC", "index": 2}]
        self.capa_de: dict[str, int] = {}
        self._n = 0

    def tapir(self, comando, p=None):
        self.llamadas.append((comando, p))
        if comando == "GetAllElements":
            return {"elements": [{"elementId": {"guid": g}} for g in self.elementos]}
        if comando == "DeleteElements":
            for e in p["elements"]:
                self.elementos.pop(e["elementId"]["guid"], None)
            return {"executionResults": [{"success": True} for _ in p["elements"]]}
        if comando == "IFCFileOperation":
            assert p["method"] == "merge" and Path(p["ifcFilePath"]).exists()
            for externo in self.origen:
                self._n += 1
                self.elementos[f"CCCCCCCC-0000-0000-0000-{self._n:012d}"] = externo
                self.capa_de[f"CCCCCCCC-0000-0000-0000-{self._n:012d}"] = 2
            return {"success": True}
        if comando == "GetIFCIdsOfElements":
            return {"elementIFCIds": [{"elementId": e["elementId"], "ifcId": "x" * 22,
                                       "externalIFCId": self.elementos[e["elementId"]["guid"]]} for e in p["elements"]]}
        if comando == "GetAttributesByType":
            return {"attributes": [{"name": c["name"], "index": c["index"], "attributeId": {"guid": f"L{c['index']}"}}
                                   for c in self.capas]}
        if comando == "SetDetailsOfElements":
            for e in p["elementsWithDetails"]:
                self.capa_de[e["elementId"]["guid"]] = e["details"]["layerIndex"]
            return {"executionResults": [{"success": True} for _ in p["elementsWithDetails"]]}
        return {}

    def comandos(self):
        return [c for c, _ in self.llamadas]


def _config_con_capas(falso):
    config = cargar_configuracion()
    for nombre in {config.capa_para("OST_Walls", "Fachada vidrio 1,5 m")[0],
                   config.capa_para("OST_StairsRailing", "Panel de vidrio")[0]}:
        falso.capas.append({"name": nombre, "index": len(falso.capas) + 1})
    return config


def test_las_piezas_suben_hasta_el_elemento_de_revit():
    arbol = ifc.padres(TEXTO_IFC)
    assert arbol == {G_PANEL: G_MURO}
    assert ifc.de_quien(G_PANEL, {G_MURO, G_BARANDILLA}, arbol) == G_MURO
    assert ifc.de_quien("otro" * 5 + "ab", {G_MURO}, arbol) is None


def test_fusiona_reparte_y_pone_la_capa_de_bim_bridge(paquete):
    falso = ArchicadIfc()
    config = _config_con_capas(falso)
    plan = ifc.planificar(_modelo(), paquete, config)
    assert plan.hay_cambios and "Fusionar 2 elementos" in plan.describir()[0]
    resultados, avisos = ifc.aplicar(falso, plan)
    assert avisos == [] and all(not r.errores for r in resultados)
    muro, barandilla = resultados
    assert falso.elementos[muro.guid] == G_PANEL and falso.elementos[barandilla.guid] == G_BARANDILLA
    capa_muro = next(c["index"] for c in falso.capas if c["name"] == muro.plan.capa)
    assert falso.capa_de[muro.guid] == capa_muro


def test_reimportar_borra_lo_anterior_y_no_duplica(paquete):
    falso = ArchicadIfc()
    config = _config_con_capas(falso)
    estado = EstadoMapeo("doc")
    resultados, _ = ifc.aplicar(falso, ifc.planificar(_modelo(), paquete, config, estado))
    for r in resultados:
        ifc.registrar(estado, r)
    primeros = {r.guid for r in resultados}

    # Mismo IFC (solo cambia la fecha del historial): no se toca nada.
    archivo = paquete / "ifc" / "elementos.ifc"
    archivo.write_text(TEXTO_IFC.replace("DATA;", "DATA;\n#1=IFCOWNERHISTORY($,$,$,.ADDED.,1793394319,$,$,0);"),
                       encoding="utf-8")
    plan = ifc.planificar(_modelo(), paquete, config, estado, set(falso.elementos))
    assert not plan.hay_cambios and {e.accion for e in plan.elementos} == {"sin_cambios"}
    falso.llamadas.clear()
    resultados, _ = ifc.aplicar(falso, plan)
    assert falso.comandos() == [] and {r.guid for r in resultados} == primeros

    # Cambia algo en el IFC: todo se borra y se fusiona de nuevo.
    archivo.write_text(TEXTO_IFC.replace("168594", "168595"), encoding="utf-8")
    plan = ifc.planificar(_modelo(), paquete, config, estado, set(falso.elementos))
    assert {e.accion for e in plan.elementos} == {"actualizar"}
    assert {g for e in plan.elementos for g in e.previos} == primeros
    assert "2 ya estaban" in plan.describir()[1]
    falso.llamadas.clear()
    resultados, _ = ifc.aplicar(falso, plan)
    assert not primeros & set(falso.elementos) and len(falso.elementos) == 3      # 1 de antes + 2 fusionados
    assert falso.comandos().index("DeleteElements") < falso.comandos().index("IFCFileOperation")


def test_la_forma_de_antes_se_borra_al_pasar_a_ifc(paquete):
    falso = ArchicadIfc()
    config = _config_con_capas(falso)
    estado = EstadoMapeo("doc")
    forma = "DDDDDDDD-0000-0000-0000-000000000001"
    falso.elementos[forma] = None
    estado.registrar({"uniqueId": MURO, "category": "OST_Walls"}, forma, "CreateMorphs")
    plan = ifc.planificar(_modelo(), paquete, config, estado, set(falso.elementos))
    ifc.aplicar(falso, plan)
    assert forma not in falso.elementos


def test_varias_piezas_de_un_mismo_elemento_se_recuerdan(paquete):
    falso = ArchicadIfc(origen=(G_MURO, G_PANEL, G_BARANDILLA))
    config = _config_con_capas(falso)
    estado = EstadoMapeo("doc")
    resultados, _ = ifc.aplicar(falso, ifc.planificar(_modelo(), paquete, config, estado))
    for r in resultados:
        ifc.registrar(estado, r)
    assert len(resultados[0].guids) == 2 and "en 2 piezas" in ifc.describir(resultados[0])
    assert estado.guid_de(MURO + ifc.PARTE + "2") == resultados[0].guids[1]
    plan = ifc.planificar(_modelo(), paquete, config, estado, set(falso.elementos))
    assert len(plan.elementos[0].previos) == 2


def test_lo_que_no_se_sabe_de_quien_es_se_avisa(paquete):
    falso = ArchicadIfc(origen=(G_PANEL, G_BARANDILLA, "zzzzzzzzzzzzzzzzzzzzzz"))
    config = _config_con_capas(falso)
    _resultados, avisos = ifc.aplicar(falso, ifc.planificar(_modelo(), paquete, config))
    assert "1 elementos del IFC no se sabe" in avisos[0]


def test_sin_archivo_ifc_se_explica(tmp_path):
    plan = ifc.planificar(_modelo(), tmp_path, cargar_configuracion())
    assert not plan.hay_cambios and "desmarca «por IFC»" in plan.avisos[0]

