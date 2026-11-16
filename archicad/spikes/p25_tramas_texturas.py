"""P25 · Tramas y texturas: ¿crea Archicad 29 una trama vectorial con varias familias de líneas y una superficie con
una imagen propia en la biblioteca incrustada? Se hace en una COPIA del proyecto abierto (en %TEMP%) y al final se
vuelve a abrir el original. Uso: py -3.11 spikes\\p25_tramas_texturas.py"""
from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import zlib
from pathlib import Path

from comun import cliente

c = cliente()
original = c.tapir("GetProjectInfo")["projectPath"]
c.tapir("SaveProject")
copia = Path(tempfile.gettempdir()) / "bimbridge_p25.pln"
shutil.copy2(original, copia)
c.tapir("OpenProject", {"projectFilePath": str(copia)})
salida: dict = {}
try:
    # 1. Cómo describe Archicad tramas conocidas (semántica de frequency/offsetLine/lineLengths y unidades).
    fills = c.tapir("GetAttributesByType", {"attributeType": "Fill"})["attributes"]
    muestra = [f for f in fills if any(w in f["name"] for w in ("Ladrillo", "Diagonal", "Cuadr", "Hormig", "Baldos"))][:6]
    salida["conocidas"] = c.tapir("GetFills", {"attributeIds": [{"attributeId": f["attributeId"]} for f in muestra]})

    # 2. Crear una trama con dos familias (rayado cruzado a 45°, línea discontinua) y releerla.
    datos = {"name": "BB P25 cruzada", "subType": "Vector", "scaleWithPlan": True, "useForWalls": True,
             "useForDraft": True, "useForCover": True, "horizontalSpacing": 1, "verticalSpacing": 1, "angle": 0,
             "bitPattern": "8142241818244281",
             "lineItems": [
                 {"direction": 0.785398, "frequency": 0.2, "offsetLine": 0.0, "offset": {"x": 0, "y": 0}},
                 {"direction": -0.785398, "frequency": 0.2, "offsetLine": 0.05, "offset": {"x": 0.1, "y": 0},
                  "lineLengths": [0.1, 0.05]}]}
    r = c.tapir("CreateFills", {"fillDataArray": [datos]})
    salida["crear_trama"] = r
    ids = [x for x in r.get("attributeIds", []) if "attributeId" in x]
    if ids:
        salida["trama_releida"] = c.tapir("GetFills", {"attributeIds": ids})

    # 3. Imagen PNG 64×64 a cuadros, en la biblioteca incrustada, y una superficie que la usa.
    png = Path(tempfile.gettempdir()) / "bb_p25_textura.png"
    filas = b"".join(b"\x00" + b"".join((b"\xc0\x40\x30" if ((x // 8 + y // 8) % 2) else b"\xe0\xd0\xb0") for x in range(64))
                     for y in range(64))
    def trozo(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0))
                    + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))
    salida["biblioteca"] = c.tapir("AddFilesToEmbeddedLibrary", {"files": [
        {"inputPath": str(png), "outputPath": "BIM Bridge/Texturas/bb_p25_textura.png", "type": "Pict"}]})
    c.tapir("ReloadLibraries")
    r = c.tapir("CreateSurfaces", {"surfaceDataArray": [{
        "name": "BB P25 textura", "materialType": "General", "surfaceColor": {"red": 0.8, "green": 0.6, "blue": 0.4},
        "ambientReflection": 75, "diffuseReflection": 80, "specularReflection": 10,
        "texture": {"name": "bb_p25_textura", "xSize": 0.5, "ySize": 0.25, "rotationAngle": 0}}]})
    salida["crear_superficie"] = r
    ids = [x for x in r.get("attributeIds", []) if "attributeId" in x]
    if ids:
        salida["superficie_releida"] = c.tapir("GetSurfaces", {"attributeIds": ids})
finally:
    c.tapir("OpenProject", {"projectFilePath": original})
destino = Path(__file__).resolve().parents[2] / "docs" / "spikes" / "resultados" / "p25_tramas_texturas.json"
destino.parent.mkdir(parents=True, exist_ok=True)
destino.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(salida, ensure_ascii=False)[:6000])
