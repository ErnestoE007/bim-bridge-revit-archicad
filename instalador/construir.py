"""Construye el instalador único de BIM Bridge: salida/BimBridge-<versión>-instalador.exe

    python3.13 instalador/construir.py               todo
    python3.13 instalador/construir.py --sin-exe     solo prepara la carpeta salida/BIM Bridge

Recoge lo que haya en el repositorio (revit/src, archicad/, config/, schema/), así que las mejoras nuevas entran solas.
Hace falta: Python 3.13 (compila los .pyc con el mismo Python que se incluye), el SDK de .NET 10 y NSIS 3.11 o posterior.
Funciona en Windows y en Linux.

Firma: si la variable BIMBRIDGE_FIRMA tiene una orden con %1 (p. ej. `signtool sign /fd sha256 /tr … /td sha256 "%1"`),
se firman las DLL propias, el instalador y el desinstalador.
"""
from __future__ import annotations

import argparse
import compileall
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
SALIDA = RAIZ / "salida"
CARGA = SALIDA / "BIM Bridge"
DESCARGAS = SALIDA / "descargas"
VERSIONES_REVIT = ("2025", "2026", "2027")
# De la biblioteca de Python sobra lo que no usa un programa ya instalado.
SOBRA_DE_PYTHON = ("site-packages", "ensurepip", "idlelib", "lib2to3", "pydoc_data", "test", "tkinter", "turtledemo", "venv")


def ejecutar(*orden: object, **kw) -> None:
    print("›", *orden, flush=True)
    subprocess.run([str(o) for o in orden], check=True, **kw)


def version_producto() -> str:
    csproj = (RAIZ / "revit/src/BimBridge.Revit/BimBridge.Revit.csproj").read_text(encoding="utf-8-sig")
    return re.search(r"<Version>(\d+\.\d+\.\d+)</Version>", csproj)[1]


def descargar(componente: dict) -> Path:
    destino = DESCARGAS / componente["url"].rsplit("/", 1)[1]
    if not destino.exists():
        DESCARGAS.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(componente["url"], timeout=120) as r:
            destino.write_bytes(r.read())
    suma = hashlib.sha256(destino.read_bytes()).hexdigest()
    if suma != componente["sha256"]:
        destino.unlink()
        raise SystemExit(f"{destino.name}: la huella no coincide ({suma}). No se usa.")
    return destino


def firmar(*archivos: Path) -> None:
    orden = os.environ.get("BIMBRIDGE_FIRMA")
    for a in archivos if orden else ():
        subprocess.run(orden.replace("%1", str(a)), shell=True, check=True)


def poner_revit() -> None:
    proyecto = RAIZ / "revit/src/BimBridge.Revit/BimBridge.Revit.csproj"
    for v in VERSIONES_REVIT:
        intermedia = SALIDA / "compilacion" / v
        ejecutar("dotnet", "build", proyecto, "-c", "Release", f"-p:VersionRevit={v}", "-p:DebugType=none",
                 "--artifacts-path", intermedia, "-nologo", "-v", "quiet", "-nodeReuse:false")
        destino = CARGA / "revit" / v
        destino.mkdir(parents=True)
        dlls = list((intermedia / "bin/BimBridge.Revit/release").glob("*.dll"))
        ajenas = [d.name for d in dlls if not d.name.startswith("BimBridge.")]
        if ajenas:
            # Las de Autodesk no se pueden redistribuir y cualquier otra necesita su aviso de licencia.
            raise SystemExit(f"DLL que no son nuestras en la salida de Revit {v}: {ajenas}. Revisa su licencia antes de incluirlas.")
        for d in dlls:
            shutil.copy2(d, destino)
        firmar(*destino.glob("*.dll"))
    shutil.copy2(proyecto.with_name("BimBridge.addin"), CARGA / "revit")


def poner_python(componente: dict) -> None:
    destino = CARGA / "python"
    with zipfile.ZipFile(descargar(componente)) as z:
        for i in z.infolist():
            partes = i.filename.split("/")
            if partes[0] != "tools" or i.is_dir() or partes[1] in ("include", "libs"):
                continue
            if partes[1] == "Lib" and partes[2] in SOBRA_DE_PYTHON:
                continue
            archivo = destino.joinpath(*partes[1:])
            archivo.parent.mkdir(parents=True, exist_ok=True)
            archivo.write_bytes(z.read(i))
    paquetes = destino / "Lib" / "site-packages"
    ejecutar(sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps", "--require-hashes",
             "--only-binary=:all:", "--no-compile", "--platform", "win_amd64", "--implementation", "cp", "--python-version",
             "3.13", "--target", paquetes, "-r", AQUI / "requirements.txt")
    for sobra in (paquetes / "bin", paquetes / "Scripts"):
        shutil.rmtree(sobra, ignore_errors=True)
    # Con este archivo Python no mira variables de entorno, el registro ni otros Python del equipo.
    (destino / "python313._pth").write_text("Lib\nDLLs\nLib\\site-packages\n", encoding="ascii")
    compilar(destino / "Lib", conservar_fuente=True)


def compilar(carpeta: Path, conservar_fuente: bool) -> None:
    """unchecked-hash: el .pyc vale aunque la instalación cambie las fechas, y la carpeta es de solo lectura."""
    from py_compile import PycInvalidationMode
    base = "python" if conservar_fuente else "BIM Bridge"
    if not compileall.compile_dir(carpeta, quiet=1, legacy=not conservar_fuente, stripdir=str(CARGA), prependdir=base,
                                  invalidation_mode=PycInvalidationMode.UNCHECKED_HASH, force=True):
        raise SystemExit(f"No se pudo compilar {carpeta}")
    if not conservar_fuente:
        for f in carpeta.rglob("*.py"):
            f.unlink()


def poner_archicad() -> None:
    destino = CARGA / "archicad"
    ignorar = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(RAIZ / "archicad/bimbridge_ac", destino / "bimbridge_ac", ignore=ignorar)
    shutil.copy2(RAIZ / "archicad/importar_desde_revit.py", destino)
    compilar(destino, conservar_fuente=False)
    (CARGA / "instalador").mkdir()
    shutil.copy2(AQUI / "configurar.py", CARGA / "instalador")
    compilar(CARGA / "instalador", conservar_fuente=False)
    shutil.copytree(RAIZ / "config", CARGA / "config")
    shutil.copytree(RAIZ / "schema", CARGA / "schema")


def poner_licencias(componentes: dict) -> None:
    destino = CARGA / "licencias"
    destino.mkdir()
    shutil.copy2(AQUI / "LICENCIA.txt", CARGA)
    shutil.copy2(AQUI / "AVISOS_DE_TERCEROS.txt", CARGA)
    shutil.copy2(AQUI / "licencias/Tapir.txt", destino)
    shutil.copy2(CARGA / "python/LICENSE.txt", destino / "Python.txt")
    avisos = (AQUI / "AVISOS_DE_TERCEROS.txt").read_text(encoding="utf-8-sig")
    paquetes = CARGA / "python/Lib/site-packages"
    for info in sorted(paquetes.glob("*.dist-info")):
        meta = (info / "METADATA").read_text(encoding="utf-8")
        nombre = re.search(r"^Name: (.+)$", meta, re.M)[1]
        licencia = re.search(r"^License-Expression: (.+)$", meta, re.M)
        if licencia is None or licencia[1] != "MIT":
            raise SystemExit(f"{nombre}: licencia {licencia and licencia[1]}. Revísala antes de incluirla.")
        textos = list((info / "licenses").iterdir())
        if not textos or nombre not in avisos:
            raise SystemExit(f"{nombre}: falta su licencia o su línea en AVISOS_DE_TERCEROS.txt")
        for t in textos:
            shutil.copy2(t, destino / f"{nombre}.txt")
    for c in componentes.values():
        if c["version"] not in avisos:
            raise SystemExit(f"AVISOS_DE_TERCEROS.txt no nombra la versión {c['version']}")


def preparar() -> str:
    if sys.version_info[:2] != (3, 13):
        raise SystemExit("Ejecútalo con Python 3.13: los .pyc tienen que ser del mismo Python que se incluye.")
    componentes = json.loads((AQUI / "componentes.json").read_text(encoding="utf-8"))
    shutil.rmtree(CARGA, ignore_errors=True)
    CARGA.mkdir(parents=True)
    poner_revit()
    poner_python(componentes["python"])
    poner_archicad()
    (CARGA / "tapir").mkdir()
    shutil.copy2(descargar(componentes["tapir"]), CARGA / "tapir" / componentes["tapir"]["archivo"])
    poner_licencias(componentes)
    version = version_producto()
    (CARGA / "instalado.json").write_text(json.dumps({"version": version, "fecha": date.today().isoformat()}), encoding="utf-8")
    return version


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sin-exe", action="store_true")
    ap.add_argument("--makensis", default="makensis")
    ap.add_argument("--amd64", action="store_true", help="instalador de 64 bits (solo con el NSIS de Debian/Ubuntu)")
    a = ap.parse_args(argv)
    version = preparar()
    tam = sum(f.stat().st_size for f in CARGA.rglob("*") if f.is_file())
    print(f"Carpeta lista: {CARGA} ({tam / 1e6:.0f} MB)")
    if a.sin_exe:
        return 0
    exe = SALIDA / f"BimBridge-{version}-instalador.exe"
    opciones = [f"-DVERSION={version}", f"-DCARGA={CARGA}", f"-DSALIDA={exe}", f"-DTAM_KB={tam // 1024}", f"-DBARRA={os.sep}"]
    if a.amd64:
        opciones.append("-DAMD64")
    if os.environ.get("BIMBRIDGE_FIRMA"):
        opciones.append(f"-DFIRMA={os.environ['BIMBRIDGE_FIRMA']}")
    ejecutar(a.makensis, "-V2", "-WX", "-INPUTCHARSET", "UTF8", *opciones, AQUI / "bimbridge.nsi")
    print(f"Instalador: {exe} ({exe.stat().st_size / 1e6:.1f} MB)\nsha256 {hashlib.sha256(exe.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
