"""Prueba de rendimiento · Importa un paquete .bimbridge sin la paleta y mide cada etapa.

Uso (con Archicad 29 abierto y el proyecto de destino ya guardado con nombre):
    py -3.11 medir_importacion.py <paquete.bimbridge>

Hace lo mismo que el botón «Importar» de la paleta (misma vista previa, mismas etapas, mismo informe), pero además
anota cuánto tarda cada etapa, cuántas llamadas a Tapir hace y cuánto tardan, cuánto tiempo se va en validar contra
los esquemas y la memoria de Archicad y de Python. El resultado queda en «<paquete> - medicion.txt» junto al paquete.
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bimbridge_ac import importacion  # noqa: E402
from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402


def memoria_mb(nombre: str) -> int:
    """Memoria de trabajo del proceso más grande con ese nombre (Windows), en MB. 0 si no se puede leer."""
    if sys.platform != "win32":
        return 0
    import subprocess
    salida = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {nombre}", "/FO", "CSV", "/NH"], capture_output=True,
                            text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    valores = []
    for linea in salida.splitlines():
        partes = [p.strip('"') for p in linea.split('","')]
        if len(partes) >= 5:
            valores.append(int("".join(ch for ch in partes[4] if ch.isdigit()) or 0) // 1024)
    return max(valores, default=0)


def memoria_python_mb() -> int:
    if sys.platform != "win32":
        return 0

    class Contadores(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    c = Contadores()
    c.cb = ctypes.sizeof(c)
    ctypes.windll.kernel32.K32GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.PeakWorkingSetSize // (1024 * 1024)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    ruta = Path(argv[0].strip('"'))
    salida = ruta.parent / f"{ruta.stem} - medicion.txt"
    lineas: list[str] = []

    def anotar(texto: str) -> None:
        texto = f"{datetime.now():%H:%M:%S} {texto}"
        print(texto, flush=True)
        lineas.append(texto)
        salida.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    c = ClienteArchicad(timeout=600.0)
    tiempos: dict[str, float] = defaultdict(float)
    cuantas: dict[str, int] = defaultdict(int)
    validacion = {"s": 0.0}
    original_tapir, original_api = c.tapir, c.api
    original_validar = c.validador.validar_entrada

    def validar(comando, parametros):
        t = time.perf_counter()
        try:
            return original_validar(comando, parametros)
        finally:
            validacion["s"] += time.perf_counter() - t

    lentas: list[str] = []

    def tapir(comando, parametros=None):
        t = time.perf_counter()
        try:
            return original_tapir(comando, parametros)
        finally:
            dur = time.perf_counter() - t
            tiempos[comando] += dur
            cuantas[comando] += 1
            if dur > 3:
                listas = {k: len(v) for k, v in (parametros or {}).items() if isinstance(v, list)}
                lentas.append(f"  lenta: {comando} {listas} {dur:.1f} s")

    c.validador.validar_entrada = validar
    c.tapir = tapir
    requisitos = c.comprobar_requisitos()
    anotar(f"Archicad {requisitos['archicad'].get('version')} · Tapir {requisitos['tapir']} · paquete {ruta}")
    anotar(f"model.json: {(ruta / 'model.json').stat().st_size / 1e6:.1f} MB · Archicad {memoria_mb('Archicad.exe')} MB")

    t0 = time.perf_counter()
    prep = importacion.preparar(c, ruta, carpeta_estado=ruta.parent / "estado")
    anotar(f"Vista previa: {time.perf_counter() - t0:.1f} s · Python {memoria_python_mb()} MB · Archicad {memoria_mb('Archicad.exe')} MB")
    for s in prep.secciones:
        anotar(f"  {s.titulo}: {'; '.join(s.lineas[:3])}")

    informe = importacion.nuevo_informe(prep)
    marcas: dict[int, float] = {}

    def avance(i: int, estado: str, texto: str) -> None:
        nombre = importacion.ETAPAS[i] if i < len(importacion.ETAPAS) else str(i)
        if estado == "en curso":
            marcas[i] = time.perf_counter()
            return
        dur = time.perf_counter() - marcas.get(i, time.perf_counter())
        anotar(f"{nombre:<34} {dur:7.1f} s  {estado:<6} {texto} · Archicad {memoria_mb('Archicad.exe')} MB")

    t1 = time.perf_counter()
    importacion.importar(c, prep, informe, avance)
    total = time.perf_counter() - t1
    _, html = informe.guardar(ruta.parent)
    errores = sum(1 for it in informe.items if it["status"] == "error")
    omitidos = sum(1 for it in informe.items if it["status"] == "skipped")
    anotar(f"TOTAL importación: {total:.1f} s ({total / 60:.1f} min) · {errores} errores · {omitidos} omitidos · "
           f"Python pico {memoria_python_mb()} MB · Archicad {memoria_mb('Archicad.exe')} MB")
    anotar(f"Llamadas a Tapir: {sum(cuantas.values())} · validar entradas: {validacion['s']:.1f} s · "
           f"historial guardado: {len(c.historial)} llamadas")
    for comando, s in sorted(tiempos.items(), key=lambda kv: -kv[1])[:15]:
        anotar(f"  {comando:<36} {cuantas[comando]:6} llamadas {s:8.1f} s")
    for linea in lentas[:40]:
        anotar(linea)
    for it in [it for it in informe.items if it["status"] == "error"][:30]:
        anotar(f"  ✗ {it['category']}: {it['message'][:200]}")
    anotar(f"Informe: {html}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main(sys.argv[1:]))
