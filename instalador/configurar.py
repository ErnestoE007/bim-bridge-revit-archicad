"""Conecta BIM Bridge con Revit y Archicad. Lo ejecuta el instalador con el Python que él mismo trae.

    python configurar.py instalar      registra el complemento en Revit 2025, 2026 y 2027 y pone Tapir en Archicad 29
    python configurar.py desinstalar   deshace solo lo que hizo la instalación

Se ejecuta como administrador. Deja un resumen para la ventana final (resumen.txt, UTF-16) y un registro
(instalacion.log) en la carpeta de BIM Bridge.

La búsqueda de Archicad, de su carpeta de complementos (cambia de nombre según el idioma) y de la versión de un .apx
está adaptada del instalador de Tapir (archicad-addon/Installer/tapir_installer.py, licencia MIT,
Copyright (c) 2024 Enzyme APD).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import traceback
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

VERSIONES_REVIT = ("2025", "2026", "2027")
VERSION_ARCHICAD = "29"
MANIFIESTO = "BimBridge.addin"
APARTADO = ".apartado"
TAPIR_MINIMA = (1, 7, 0)
# Los validadores de Archicad salen de Tapir 1.7.1; las definiciones de la 1.7.3 en adelante ya cambian las respuestas.
TAPIR_SIN_PROBAR = (1, 7, 2)
NOMBRES_COMPLEMENTOS = ("Add-Ons", "Extensões", "Doplnky ArchiCADu", "ArchiCAD-laajennukset", "Extensions", "Kiegészítök",
                        "Kiegészítők", "애드온", "Dodatki", "Расширения ArchiCAD", "Extensiones ArchiCAD", "Add-On'lar")


# --- lo que depende de Windows -------------------------------------------------------------------------------------
class Equipo:
    """Rutas y registro de este equipo. Las pruebas usan uno de mentira."""

    def __init__(self) -> None:
        self.programas = Path(os.environ.get("ProgramW6432") or os.environ["ProgramFiles"])
        self.datos_programas = Path(os.environ["ProgramData"])
        self.usuarios = Path(os.environ.get("PUBLIC", r"C:\Users\Public")).parent

    def carpetas_archicad_registro(self) -> list[Path]:
        import winreg
        carpetas = []
        clave = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
        for sub in _subclaves(winreg.HKEY_LOCAL_MACHINE, clave):
            valores = _valores(winreg.HKEY_LOCAL_MACHINE, f"{clave}\\{sub}")
            nombre, lugar = valores.get("DisplayName"), valores.get("InstallLocation")
            if isinstance(nombre, str) and isinstance(lugar, str) and lugar and es_archicad(nombre):
                carpetas.append(Path(lugar.strip('"')))
        return carpetas

    def tapir_de_los_usuarios(self) -> list[Path]:
        """Tapir añadido a mano en Opciones > Administrador de Complementos, de cada usuario con la sesión abierta.

        Se mira en HKEY_USERS y no en HKEY_CURRENT_USER porque el instalador puede correr con la cuenta de un
        administrador distinto del usuario que abre Archicad.
        """
        import winreg
        rutas = []
        for sid in _subclaves(winreg.HKEY_USERS, ""):
            if sid.lower().endswith("_classes"):
                continue
            base = f"{sid}\\Software\\GRAPHISOFT\\Archicad"
            for sub in _subclaves(winreg.HKEY_USERS, base):
                if not sub.lower().startswith(f"archicad {VERSION_ARCHICAD}."):
                    continue
                valores = _valores(winreg.HKEY_USERS, f"{base}\\{sub}\\Add-On Manager\\Include")
                for nombre, valor in valores.items():
                    if nombre.startswith("#") and isinstance(valor, str):
                        ruta = Path(urllib.parse.unquote(valor.removeprefix("lan.flat:///")))
                        if es_tapir(ruta) and ruta.is_file():
                            rutas.append(ruta)
        return list(dict.fromkeys(rutas))

    def version_tapir(self, ruta: Path) -> tuple[int, ...] | None:
        texto = _version_producto(ruta) or version_por_dentro(ruta.read_bytes())
        numeros = re.findall(r"\d+", texto or "")
        return tuple(int(n) for n in numeros[:3]) or None


def _subclaves(raiz, clave: str) -> list[str]:
    import winreg
    try:
        with winreg.OpenKey(raiz, clave, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:  # no existe o no se puede leer: como si estuviera vacía
        return []


def _valores(raiz, clave: str) -> dict[str, object]:
    import winreg
    try:
        with winreg.OpenKey(raiz, clave, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return {n: v for n, v, _ in (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}
    except OSError:
        return {}


def _version_producto(ruta: Path) -> str | None:
    """ProductVersion del recurso de versión del .apx (que por dentro es una DLL)."""
    import ctypes
    from ctypes import wintypes
    dll = ctypes.WinDLL("version")
    dll.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    dll.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    dll.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
    tam = dll.GetFileVersionInfoSizeW(str(ruta), None)
    if not tam:
        return None
    datos = ctypes.create_string_buffer(tam)
    if not dll.GetFileVersionInfoW(str(ruta), 0, tam, datos):
        return None
    valor, largo = ctypes.c_void_p(), wintypes.UINT()
    if not dll.VerQueryValueW(datos, r"\VarFileInfo\Translation", ctypes.byref(valor), ctypes.byref(largo)) or largo.value < 4:
        return None
    idioma, pagina = (ctypes.c_uint16 * 2).from_address(valor.value)
    if not dll.VerQueryValueW(datos, f"\\StringFileInfo\\{idioma:04X}{pagina:04X}\\ProductVersion", ctypes.byref(valor),
                              ctypes.byref(largo)) or not largo.value:
        return None
    return ctypes.wstring_at(valor.value, largo.value).rstrip("\0")


# --- reglas ---------------------------------------------------------------------------------------------------------
def es_archicad(nombre: str) -> bool:
    return re.search(rf"\barchicad(?:\s+\w+)?\s+{VERSION_ARCHICAD}\b", nombre, re.IGNORECASE) is not None


def es_tapir(ruta: Path) -> bool:
    return re.fullmatch(r"tapiraddon.*\.apx", ruta.name, re.IGNORECASE) is not None


def version_por_dentro(datos: bytes) -> str | None:
    """Antes de la 2.0 los .apx no llevan recurso de versión: solo los textos con la versión de cada comando, y el mayor
    es el de la publicación (comprobado con los archivos de Archicad 29 de la 1.2.9 a la 1.8.0)."""
    textos = re.findall(rb"(?<=\0)1\.\d{1,2}\.\d{1,2}(?=\0)", datos)
    return max(textos, key=lambda x: [int(n) for n in x.split(b".")]).decode() if textos else None


def texto_version(v: tuple[int, ...] | None) -> str:
    return ".".join(map(str, v)) if v else "de versión desconocida"


def huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def carpeta_complementos(archicad: Path) -> Path | None:
    carpetas = sorted(p for p in archicad.iterdir() if p.is_dir())
    conocidos = {unicodedata.normalize("NFC", n).casefold() for n in NOMBRES_COMPLEMENTOS}
    for c in carpetas:
        if unicodedata.normalize("NFC", c.name).casefold() in conocidos:
            return c
    # Idioma que no está en la lista: Graphisoft recomienda reconocerla por este archivo.
    return next((c for c in carpetas if (c / "XReadCfg.txt").exists() or any(c.glob("*/XReadCfg.txt"))), None)


def buscar_archicad(equipo: Equipo) -> list[Path]:
    candidatas = list(equipo.carpetas_archicad_registro())
    for fabricante in equipo.programas.glob("[Gg][Rr][Aa][Pp][Hh][Ii][Ss][Oo][Ff][Tt]*"):
        if fabricante.is_dir():
            candidatas += [p for p in fabricante.iterdir() if p.is_dir() and es_archicad(p.name)]
    unicas = {os.path.normcase(os.path.normpath(c)): c for c in candidatas if c.is_dir()}
    return list(unicas.values())


def carpeta_addins(equipo: Equipo, version: str) -> Path:
    """Complementos para todos los usuarios. Revit 2027 dejó de leer ProgramData y usa Archivos de programa."""
    base = equipo.programas if int(version) >= 2027 else equipo.datos_programas
    return base / "Autodesk" / "Revit" / "Addins" / version


@dataclass
class Resultado:
    bien: list[str] = field(default_factory=list)
    pendiente: list[str] = field(default_factory=list)

    def texto(self) -> str:
        return "\r\n\r\n".join([*self.bien, *(f"FALTA: {p}" for p in self.pendiente)])


# --- Revit ----------------------------------------------------------------------------------------------------------
def registrar_en_revit(raiz: Path, equipo: Equipo, estado: dict, r: Resultado) -> None:
    plantilla = (raiz / "revit" / MANIFIESTO).read_text(encoding="utf-8-sig")
    escritos = []
    for version in VERSIONES_REVIT:
        dll = raiz / "revit" / version / "BimBridge.Revit.dll"
        if not dll.exists():
            raise FileNotFoundError(f"Falta {dll}")
        carpeta = carpeta_addins(equipo, version)
        carpeta.mkdir(parents=True, exist_ok=True)
        texto, veces = re.subn(r"<Assembly>.*?</Assembly>", lambda _: f"<Assembly>{escape(str(dll))}</Assembly>", plantilla)
        if veces != 1:
            raise ValueError(f"{MANIFIESTO} debe tener un solo <Assembly>")
        (carpeta / MANIFIESTO).write_text(texto, encoding="utf-8")
        escritos.append(str(carpeta / MANIFIESTO))
    estado["manifiestos"] = escritos

    # Una copia de desarrollo en la carpeta del usuario tiene el mismo identificador y Revit no carga las dos.
    apartados = estado.setdefault("apartados", [])
    for version in VERSIONES_REVIT:
        for copia in equipo.usuarios.glob(f"*/AppData/Roaming/Autodesk/Revit/Addins/{version}/{MANIFIESTO}"):
            destino = copia.with_name(copia.name + APARTADO)
            copia.replace(destino)
            if str(destino) not in apartados:
                apartados.append(str(destino))
    if apartados:
        r.bien.append("Se desactivó la copia de desarrollo de BIM Bridge que había en Revit (vuelve al desinstalar).")

    presentes = [v for v in VERSIONES_REVIT if (equipo.programas / "Autodesk" / f"Revit {v}" / "Revit.exe").exists()]
    if presentes:
        r.bien.append(f"Revit {' y '.join(presentes)}: la pestaña BIM Bridge aparece al abrir Revit.")
    else:
        r.pendiente.append("No encontré Revit 2025, 2026 ni 2027 en su carpeta habitual. Si lo instalas después, la pestaña BIM Bridge "
                           "aparecerá sola.")


# --- Archicad -------------------------------------------------------------------------------------------------------
def poner_tapir(raiz: Path, equipo: Equipo, estado: dict, r: Resultado) -> None:
    incluido = next((raiz / "tapir").glob("*.apx"))
    nuestra = equipo.version_tapir(incluido)
    puestos = estado.setdefault("tapir", {})
    instalaciones = buscar_archicad(equipo)
    if not instalaciones:
        r.pendiente.append(f"No encontré Archicad {VERSION_ARCHICAD}. Cuando lo instales, vuelve a ejecutar este instalador.")
        return

    del_usuario = equipo.tapir_de_los_usuarios()
    for archicad in instalaciones:
        complementos = carpeta_complementos(archicad)
        if complementos is None:
            r.pendiente.append(f"No encontré la carpeta de complementos de {archicad}. Instala Tapir desde archicad-api.com.")
            continue
        en_carpeta = [p for p in (*complementos.glob("*.apx"), *complementos.glob("*/*.apx")) if es_tapir(p)]
        nuestros = [p for p in en_carpeta if puestos.get(str(p)) == huella(p)]
        ajenos = [p for p in en_carpeta if p not in nuestros]
        # Los de la lista de un usuario pueden estar dentro de la propia carpeta de complementos: no contarlos dos veces.
        normal = {os.path.normcase(os.path.normpath(p)) for p in en_carpeta}
        fuera = [p for p in del_usuario if os.path.normcase(os.path.normpath(p)) not in normal]

        if ajenos or fuera:
            # Ya hay un Tapir que no pusimos: no se toca, y no se pone otro (Archicad no carga el mismo dos veces).
            for p in nuestros:
                _quitar_tapir(p, puestos)
            for p in ajenos + fuera:
                v = equipo.version_tapir(p)
                if v is None or v < TAPIR_MINIMA:
                    r.pendiente.append(f"Archicad {VERSION_ARCHICAD} tiene un Tapir {texto_version(v)} en {p} y hace falta el "
                                       f"{texto_version(TAPIR_MINIMA)} o posterior. Quítalo y vuelve a ejecutar este instalador.")
                elif v >= TAPIR_SIN_PROBAR:
                    r.pendiente.append(f"Archicad {VERSION_ARCHICAD} tiene Tapir {texto_version(v)}, más nuevo que el probado "
                                       f"({texto_version(nuestra)}): la importación puede fallar. Se dejó como estaba.")
                else:
                    r.bien.append(f"Archicad {VERSION_ARCHICAD}: ya tenía Tapir {texto_version(v)}; se dejó como estaba.")
            continue

        destino = complementos / "Tapir" / incluido.name
        for p in nuestros:
            if p != destino:
                _quitar_tapir(p, puestos)
        destino.parent.mkdir(exist_ok=True)
        shutil.copyfile(incluido, destino)
        puestos[str(destino)] = huella(destino)
        r.bien.append(f"Archicad {VERSION_ARCHICAD}: Tapir {texto_version(nuestra)} instalado.")


def _quitar_tapir(ruta: Path, puestos: dict) -> None:
    ruta.unlink()
    puestos.pop(str(ruta), None)
    if not any(ruta.parent.iterdir()):
        ruta.parent.rmdir()


# --- entrada --------------------------------------------------------------------------------------------------------
def leer_estado(raiz: Path) -> dict:
    ruta = raiz / "estado_instalacion.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def guardar_estado(raiz: Path, estado: dict) -> None:
    (raiz / "estado_instalacion.json").write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


def instalar(raiz: Path, equipo: Equipo) -> tuple[Resultado, bool]:
    """Cada parte se intenta aunque falle la otra. Devuelve el resumen y si todo se pudo ejecutar."""
    estado, r, bien = leer_estado(raiz), Resultado(), True
    for nombre, paso in (("Revit", registrar_en_revit), (f"Archicad {VERSION_ARCHICAD}", poner_tapir)):
        try:
            paso(raiz, equipo, estado, r)
        except (OSError, ValueError, StopIteration) as exc:
            bien = False
            r.pendiente.append(f"No se pudo terminar la conexión con {nombre}: {exc}. Ciérralo y vuelve a ejecutar este instalador.")
            anotar(raiz, traceback.format_exc())
        finally:
            guardar_estado(raiz, estado)
    return r, bien


def desinstalar(raiz: Path, equipo: Equipo) -> tuple[Resultado, bool]:
    estado, r, bien = leer_estado(raiz), Resultado(), True

    def intentar(accion, ruta: Path) -> None:
        nonlocal bien
        try:
            accion()
        except OSError as exc:
            bien = False
            r.pendiente.append(f"No se pudo quitar {ruta}: {exc}")

    for m in map(Path, estado.get("manifiestos", [])):
        if m.exists():
            intentar(m.unlink, m)
    puestos = estado.get("tapir", {})
    for ruta, suma in list(puestos.items()):
        p = Path(ruta)
        if not p.exists():
            continue
        if huella(p) == suma:
            intentar(lambda p=p: _quitar_tapir(p, puestos), p)
        else:
            r.bien.append(f"Tapir se actualizó después de instalar BIM Bridge; se dejó en {p}.")
    for a in map(Path, estado.get("apartados", [])):
        original = a.with_name(a.name.removesuffix(APARTADO))
        if a.exists() and not original.exists():
            intentar(lambda a=a, o=original: a.replace(o), a)
    return r, bien


def anotar(raiz: Path, texto: str) -> None:
    with (raiz / "instalacion.log").open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {texto}\n")


def main(argv: list[str]) -> int:
    if argv not in (["instalar"], ["desinstalar"]):
        print(__doc__)
        return 2
    raiz = Path(__file__).resolve().parents[1]
    resultado, bien = (instalar if argv == ["instalar"] else desinstalar)(raiz, Equipo())
    (raiz / "resumen.txt").write_text(resultado.texto(), encoding="utf-16", newline="")
    anotar(raiz, f"{argv[0]}: {'bien' if bien else 'con fallos'}\n{resultado.texto()}")
    return 0 if bien else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
