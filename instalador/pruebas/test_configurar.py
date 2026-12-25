"""Reglas del instalador con un equipo de mentira (sin registro de Windows)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import configurar  # noqa: E402

INCLUIDO = b"MZ tapir 1.7.1"
VERSIONES = {INCLUIDO: (1, 7, 1), b"MZ viejo": (1, 5, 0), b"MZ nuevo": (3, 1, 0), b"MZ 1.7.2": (1, 7, 2), b"MZ 1.7.0": (1, 7, 0)}


class EquipoFalso(configurar.Equipo):
    def __init__(self, base: Path) -> None:
        self.programas, self.datos_programas, self.usuarios = base / "Archivos", base / "ProgramData", base / "Users"
        self.registro: list[Path] = []
        self.de_usuarios: list[Path] = []

    def carpetas_archicad_registro(self):
        return self.registro

    def tapir_de_los_usuarios(self):
        return self.de_usuarios

    def version_tapir(self, ruta):
        return VERSIONES[ruta.read_bytes()]


@pytest.fixture
def equipo(tmp_path):
    return EquipoFalso(tmp_path)


@pytest.fixture
def raiz(tmp_path):
    r = tmp_path / "Archivos" / "BIM Bridge & Cía"
    for v in configurar.VERSIONES_REVIT:
        (r / "revit" / v).mkdir(parents=True)
        (r / "revit" / v / "BimBridge.Revit.dll").touch()
    addin = Path(__file__).resolve().parents[2] / "revit/src/BimBridge.Revit/BimBridge.addin"
    (r / "revit" / "BimBridge.addin").write_bytes(addin.read_bytes())
    (r / "tapir").mkdir()
    (r / "tapir" / "TapirAddOn_AC29_Win.apx").write_bytes(INCLUIDO)
    return r


def archicad(equipo, carpeta="Add-Ons", nombre="Archicad 29"):
    c = equipo.programas / "Graphisoft" / nombre / carpeta
    c.mkdir(parents=True)
    return c


def poner(ruta: Path, contenido: bytes) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    return ruta


def test_registra_las_tres_versiones_de_revit_y_lo_deshace(raiz, equipo):
    import xml.etree.ElementTree as ET
    configurar.instalar(raiz, equipo)
    rutas = [equipo.datos_programas / "Autodesk/Revit/Addins/2025/BimBridge.addin",
             equipo.datos_programas / "Autodesk/Revit/Addins/2026/BimBridge.addin",
             equipo.programas / "Autodesk/Revit/Addins/2027/BimBridge.addin"]
    for ruta, v in zip(rutas, configurar.VERSIONES_REVIT):
        assert ET.parse(ruta).find("AddIn/Assembly").text == str(raiz / "revit" / v / "BimBridge.Revit.dll")
    r, bien = configurar.desinstalar(raiz, equipo)
    assert bien and not any(p.exists() for p in rutas)


def test_aparta_la_copia_de_desarrollo_y_la_devuelve(raiz, equipo):
    copia = poner(equipo.usuarios / "ana/AppData/Roaming/Autodesk/Revit/Addins/2026/BimBridge.addin", b"dev")
    configurar.instalar(raiz, equipo)
    configurar.instalar(raiz, equipo)
    assert not copia.exists()
    configurar.desinstalar(raiz, equipo)
    assert copia.read_bytes() == b"dev"


@pytest.mark.parametrize("carpeta", ["Add-Ons", "Extensiones ArchiCAD", "애드온"])
def test_pone_tapir_y_lo_quita(raiz, equipo, carpeta):
    c = archicad(equipo, carpeta)
    r, bien = configurar.instalar(raiz, equipo)
    apx = c / "Tapir" / "TapirAddOn_AC29_Win.apx"
    assert bien and apx.read_bytes() == INCLUIDO and "Tapir 1.7.1 instalado" in r.texto()
    configurar.instalar(raiz, equipo)  # actualizar encima no se confunde con un Tapir ajeno
    assert [p for p in c.rglob("*.apx")] == [apx]
    configurar.desinstalar(raiz, equipo)
    assert c.exists() and not (c / "Tapir").exists()


def test_archicad_en_otra_carpeta_se_encuentra_por_el_registro(raiz, equipo, tmp_path):
    c = tmp_path / "D" / "AC" / "Add-Ons"
    c.mkdir(parents=True)
    equipo.registro = [c.parent]
    configurar.instalar(raiz, equipo)
    assert (c / "Tapir" / "TapirAddOn_AC29_Win.apx").exists()


def test_otras_versiones_de_archicad_no_se_tocan(raiz, equipo):
    c = archicad(equipo, nombre="Archicad 30")
    r, _ = configurar.instalar(raiz, equipo)
    assert not list(c.iterdir()) and any("No encontré Archicad 29" in p for p in r.pendiente)


def test_tapir_del_usuario_se_respeta(raiz, equipo, tmp_path):
    c = archicad(equipo)
    equipo.de_usuarios = [poner(tmp_path / "Descargas/TapirAddOn_AC29_Win.apx", b"MZ 1.7.0")]
    r, _ = configurar.instalar(raiz, equipo)
    assert not list(c.iterdir()) and any("ya tenía Tapir 1.7.0" in b for b in r.bien)
    configurar.desinstalar(raiz, equipo)
    assert equipo.de_usuarios[0].exists()


@pytest.mark.parametrize("contenido, aviso", [(b"MZ viejo", "hace falta el 1.7.0"), (b"MZ nuevo", "más nuevo que el probado"),
                                              (b"MZ 1.7.2", "más nuevo que el probado")])
def test_tapir_ajeno_de_otra_version_se_avisa_y_no_se_toca(raiz, equipo, contenido, aviso):
    ajeno = poner(archicad(equipo) / "TapirAddOn_AC29_Win.apx", contenido)
    r, _ = configurar.instalar(raiz, equipo)
    assert ajeno.read_bytes() == contenido and any(aviso in p for p in r.pendiente)
    assert len(list(ajeno.parent.rglob("*.apx"))) == 1


def test_tapir_en_la_carpeta_y_en_la_lista_cuenta_una_vez(raiz, equipo):
    c = archicad(equipo)
    configurar.instalar(raiz, equipo)
    equipo.de_usuarios = [c / "Tapir" / "TapirAddOn_AC29_Win.apx"]
    configurar.instalar(raiz, equipo)
    assert (c / "Tapir" / "TapirAddOn_AC29_Win.apx").exists()


def test_si_tapir_se_actualizo_despues_no_se_borra(raiz, equipo):
    c = archicad(equipo)
    configurar.instalar(raiz, equipo)
    apx = poner(c / "Tapir" / "TapirAddOn_AC29_Win.apx", b"MZ nuevo")
    configurar.desinstalar(raiz, equipo)
    assert apx.exists()


def test_un_fallo_con_archicad_no_impide_revit(raiz, equipo, monkeypatch):
    archicad(equipo)
    monkeypatch.setattr(configurar.shutil, "copyfile", lambda *a: (_ for _ in ()).throw(PermissionError("en uso")))
    r, bien = configurar.instalar(raiz, equipo)
    assert not bien and any("Archicad 29: en uso" in p for p in r.pendiente)
    assert (equipo.datos_programas / "Autodesk/Revit/Addins/2026/BimBridge.addin").exists()


@pytest.mark.parametrize("nombre, es", [("Archicad 29", True), ("ARCHICAD 29 SPA", True), ("Archicad 29.1.0", True),
                                        ("Archicad 30", False), ("BIMx 29", False), ("Archicad 290", False)])
def test_reconoce_archicad_29(nombre, es):
    assert configurar.es_archicad(nombre) is es


def test_version_de_un_tapir_sin_recurso_de_version():
    assert configurar.version_por_dentro(b"MZ\x001.0.2\x001.7.1\x001.5.10\x00otra 1.9.9") == "1.7.1"
    assert configurar.version_por_dentro(b"MZ") is None
