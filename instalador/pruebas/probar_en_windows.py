"""Instala de verdad en un Windows limpio (GitHub Actions), comprueba, actualiza y desinstala.

NO ejecutar en un equipo de trabajo: crea un Archicad 29 de mentira y borra lo que instala.
    python instalador/pruebas/probar_en_windows.py salida/BimBridge-x.y.z-instalador.exe
"""
import json
import os
import shutil
import subprocess
import sys
import time
import winreg
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PROGRAMAS = Path(os.environ["ProgramFiles"])
RAIZ = PROGRAMAS / "BIM Bridge"
ARCHICAD = PROGRAMAS / "Graphisoft" / "Archicad 29"
APX = ARCHICAD / "Extensiones ArchiCAD" / "Tapir" / "TapirAddOn_AC29_Win.apx"
ADDINS = {"2025": Path(os.environ["ProgramData"]), "2026": Path(os.environ["ProgramData"]), "2027": PROGRAMAS}
CLAVE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\BimBridge"
CONFIG = Path(os.environ["APPDATA"]) / "BimBridge" / "config"


def comprobar(condicion, que):
    print(("✓ " if condicion else "✗ ") + que, flush=True)
    if not condicion:
        for f in ("instalacion.log", "resumen.txt"):
            if (RAIZ / f).exists():
                print((RAIZ / f).read_text(encoding="utf-16" if f == "resumen.txt" else "utf-8"))
        sys.exit(1)


def ejecutar(*orden, limpio=True, **kw):
    # Sin PATH ni variables de Python: así falla si algo depende de lo que hay instalado en el equipo.
    entorno = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "DOTNET"))}
    if limpio:
        entorno["PATH"] = os.path.join(os.environ["SystemRoot"], "System32")
        entorno["PYTHONHOME"] = r"C:\no\existe"
    return subprocess.run([str(o) for o in orden], env=entorno, timeout=300, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kw)


def manifiesto(v):
    return ADDINS[v] / "Autodesk" / "Revit" / "Addins" / v / "BimBridge.addin"


def comprobar_instalado():
    for v in ADDINS:
        dll = Path(ET.parse(manifiesto(v)).find("AddIn/Assembly").text)
        comprobar(dll == RAIZ / "revit" / v / "BimBridge.Revit.dll" and dll.exists(), f"Revit {v}: complemento registrado")
    comprobar(APX.exists(), "Tapir en la carpeta de complementos de Archicad en español")
    log = (RAIZ / "instalacion.log").read_text(encoding="utf-8")
    comprobar("Tapir 1.7.1 instalado" in log, "lee la versión 1.7.1 del archivo real de Tapir")
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLAVE, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
        comprobar(winreg.QueryValueEx(k, "DisplayName")[0] == "BIM Bridge", "aparece en Aplicaciones instaladas")


def probar_python_incluido():
    python = RAIZ / "python" / "python.exe"
    guion = REPO / "instalador" / "pruebas" / "con_python_incluido.py"
    r = ejecutar(python, guion, RAIZ, REPO / "caso_patron" / "paquete")
    print(r.stdout, r.stderr)
    comprobar(r.returncode == 0, "el Python incluido valida el paquete de prueba completo")

    r = ejecutar(python, RAIZ / "archicad" / "importar_desde_revit.pyc", REPO / "caso_patron" / "paquete")
    comprobar(r.returncode == 1 and "sin conexión con Archicad" in r.stdout, "la importación arranca y dice que Archicad no está abierto")


def main(exe):
    (ARCHICAD / "Extensiones ArchiCAD").mkdir(parents=True)

    falso = Path(os.environ["TEMP"]) / "Archicad.exe"
    shutil.copyfile(Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE", falso)
    abierto = subprocess.Popen([falso, "-n", "600", "127.0.0.1"], stdout=subprocess.DEVNULL)
    time.sleep(2)
    r = ejecutar(exe, "/S")
    comprobar(r.returncode == 2 and not RAIZ.exists(), f"con Archicad abierto no instala nada (código {r.returncode})")
    abierto.kill()
    abierto.wait()

    r = ejecutar(exe, "/S")
    comprobar(r.returncode == 0, f"instala (código {r.returncode})")
    comprobar_instalado()
    probar_python_incluido()

    comprobar((CONFIG / "layers.json").exists(), "los mapeos se copian a la carpeta del usuario")
    mapeo = json.loads((CONFIG / "layers.json").read_text(encoding="utf-8"))
    mapeo["fallbackLayer"] = "Mi capa"
    (CONFIG / "layers.json").write_text(json.dumps(mapeo), encoding="utf-8")
    (RAIZ / "archicad" / "sobrante.pyc").touch()

    r = ejecutar(exe, "/S")
    comprobar(r.returncode == 0, "instala encima de la versión anterior")
    comprobar_instalado()
    comprobar(not (RAIZ / "archicad" / "sobrante.pyc").exists(), "al actualizar no quedan archivos viejos")
    probar_python_incluido()
    comprobar("Mi capa" in (CONFIG / "layers.json").read_text(encoding="utf-8"), "al actualizar se conservan los mapeos del usuario")

    ejecutar(RAIZ / "desinstalar.exe", "/S")  # se copia a la carpeta temporal y termina en segundo plano
    limite = time.time() + 90
    while RAIZ.exists() and time.time() < limite:
        time.sleep(1)
    comprobar(not RAIZ.exists(), "desinstala la carpeta")
    comprobar(not any(manifiesto(v).exists() for v in ADDINS), "desinstala el complemento de Revit")
    comprobar(not APX.parent.exists() and APX.parents[1].exists(), "quita Tapir y deja la carpeta de Archicad")
    comprobar((CONFIG / "layers.json").exists(), "los mapeos del usuario no se borran")


main(Path(sys.argv[1]).resolve())
