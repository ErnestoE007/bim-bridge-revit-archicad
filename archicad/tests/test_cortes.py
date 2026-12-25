"""Una importación cortada a la mitad continúa en la siguiente sin repetir ni perder nada."""
import json
import shutil

import pytest

from bimbridge_ac import importacion
from bimbridge_ac.diario import SinRespuesta
from conftest import RAIZ
from test_paleta import ArchicadFalso

COMANDOS = ["CreateWalls", "CreateMorphs", "CreateDoors", "CreateWindows", "CreateOpenings", "CreateSlabs", "CreateRoofs",
            "CreateColumns", "CreateBeams", "CreateStairs", "CreateZones", "CreateMeshes", "CreateSections",
            "CloneProjectMapItemToViewMap", "CreateTexts", "CreateLineElements", "CreateLayout", "CreateDrawings"]
# Archicad no deja encontrar después lo dibujado en una vista o en un Plano: solo se puede avisar.
SOLO_AVISO = {"CreateSections", "CloneProjectMapItemToViewMap", "CreateTexts", "CreateLineElements", "CreateLayout",
              "CreateDrawings"}


class Corte(BaseException):
    """Como si se cerrara el proceso: no lo atrapa ningún «except Exception»."""


class ArchicadCortado(ArchicadFalso):
    corte = None            # función(comando, momento) que decide si se corta

    def tapir(self, comando, parametros=None):
        if self.corte is not None:
            self.corte(comando, "antes")
        respuesta = super().tapir(comando, parametros)
        if self.corte is not None:
            self.corte(comando, "después")
        return respuesta


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "Caso.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    importacion.importar(falso, prep, informe)
    return informe


def _contenido(falso) -> dict:
    s, n = falso.muros, falso.muros.navegador
    return {"muros": len(s.muros), "formas": len(s.formas), "aberturas": len(s.aberturas), "losas": len(s.losas),
            "cubiertas": len(s.cubiertas), "columnas": len(s.columnas), "vigas": len(s.vigas),
            "escaleras": len(s.escaleras), "zonas": len(s.zonas), "objetos": len(s.objetos), "mallas": len(s.mallas),
            "dibujos": len(n.dibujos), "navegador": len(n.items)}


def _errores(informe):
    # «Información del proyecto»: Archicad 29 no crea esos campos y el simulador lo imita.
    return [i for i in informe.items if i["status"] == "error" and i["category"] != "Información del proyecto"]


@pytest.fixture(scope="module")
def completa(tmp_path_factory):
    destino = tmp_path_factory.mktemp("completa") / "Caso.bimbridge"
    shutil.copytree(RAIZ / "caso_patron" / "paquete", destino)
    falso = ArchicadCortado()
    _importar(falso, destino)
    return _contenido(falso)


def _cortar_en(comando, momento, error=Corte):
    def corte(c, m):
        if c == comando and m == momento:
            raise error()
    return corte


@pytest.mark.parametrize("comando", COMANDOS)
def test_cortada_antes_de_que_archicad_conteste(comando, paquete, completa):
    """Archicad creó el lote, pero el programa ya estaba cerrado: no llegó a saber los GUID."""
    falso = ArchicadCortado()
    falso.corte = _cortar_en(comando, "después")
    with pytest.raises(Corte):
        _importar(falso, paquete)
    falso.corte = None
    informe = _importar(falso, paquete)
    avisos = [i for i in informe.items if i["category"] == "Importación anterior"]
    if comando in SOLO_AVISO:
        assert len(avisos) == 1 and "repetidos" in avisos[0]["message"]
    else:
        assert not avisos
        assert _contenido(falso) == completa
    assert not _errores(informe)
    tercera = _importar(falso, paquete)
    assert {i["status"] for i in tercera.items if i["category"] != "Información del proyecto"} <= {"unchanged", "skipped"}
    assert not [i for i in tercera.items if i["category"] == "Importación anterior"]
    assert not list((paquete.parent / "estado").glob("*.diario"))


@pytest.mark.parametrize("comando", COMANDOS)
def test_cortada_justo_despues_de_crear(comando, paquete, completa):
    """El programa supo los GUID, pero la etapa no terminó: el estado no llegó a guardarse."""
    falso = ArchicadCortado()
    visto = []

    def corte(c, momento):
        if visto and momento == "antes":
            raise Corte
        if c == comando and momento == "después":
            visto.append(c)
    falso.corte = corte
    with pytest.raises(Corte):
        _importar(falso, paquete)
    falso.corte = None
    informe = _importar(falso, paquete)
    assert _contenido(falso) == completa
    assert not _errores(informe)
    if comando not in SOLO_AVISO:      # en las vistas puede quedar pedido el lote siguiente: se avisa por si acaso
        assert not [i for i in informe.items if i["category"] == "Importación anterior"]


def test_si_archicad_deja_de_contestar_la_siguiente_no_repite(paquete, completa):
    """Se agotó el tiempo de espera, pero Archicad sí creó los muros. La importación siguió y guardó su estado."""
    falso = ArchicadCortado()
    falso.corte = _cortar_en("CreateWalls", "después", lambda: SinRespuesta("CreateWalls", "sin conexión"))
    informe = _importar(falso, paquete)
    assert [i for i in _errores(informe) if "CreateWalls" in i["message"]]
    falso.corte = None
    informe = _importar(falso, paquete)
    assert not _errores(informe)
    assert _contenido(falso) == completa


def test_lo_que_dibujo_la_persona_despues_del_corte_no_se_toca(paquete, completa):
    falso = ArchicadCortado()
    muro = {"wallsData": [{"begCoordinate": {"x": 90.0, "y": 0.0}, "endCoordinate": {"x": 95.0, "y": 0.0}, "zCoordinate": 0.0,
                           "floorIndex": 0, "height": 3.0, "thickness": 0.2, "referenceLineLocation": "Outside", "offset": 0.0}]}
    previo = falso.tapir("CreateWalls", muro)["elements"][0]["elementId"]["guid"]        # ya estaba antes de importar
    falso.corte = _cortar_en("CreateWalls", "después")
    with pytest.raises(Corte):
        _importar(falso, paquete)
    falso.corte = None
    nuevo = falso.tapir("CreateWalls", muro)["elements"][0]["elementId"]["guid"]
    antes = {g: json.dumps(falso.muros.muros[g], default=str) for g in (previo, nuevo)}
    informe = _importar(falso, paquete)
    assert {g: json.dumps(falso.muros.muros[g], default=str) for g in antes} == antes
    assert [i for i in informe.items if i["category"] == "Importación anterior" and "muros" in i["message"]]


def test_un_diario_con_la_ultima_linea_a_medias(paquete, completa):
    falso = ArchicadCortado()
    falso.corte = _cortar_en("CreateDoors", "después")
    with pytest.raises(Corte):
        _importar(falso, paquete)
    falso.corte = None
    diario = next((paquete.parent / "estado").glob("*.diario"))
    with diario.open("a", encoding="utf-8") as f:
        f.write('{"creados":1,"gui')
    _importar(falso, paquete)
    assert _contenido(falso) == completa
