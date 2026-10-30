"""P21 · Nube de revisión: una polilínea cerrada con festones (anotaciones.festones) en la planta baja, para ver que los
arcos salen hacia fuera. Se borra sola a los 40 s."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from bimbridge_ac import anotaciones, vistas  # noqa: E402

c = cliente()
vistas.abrir_planta(c)
x0, y0 = 20.0, 0.0
cuadro = [(x0, y0), (x0 + 3, y0), (x0 + 3, y0 + 2), (x0, y0 + 2)]
nube = {"arcLength": 0.0127, "curves": [{"type": "line", "start": {"x": a[0], "y": a[1]}, "end": {"x": b[0], "y": b[1]}}
                                         for a, b in zip(cuadro, cuadro[1:] + cuadro[:1])]}
coords, arcos = anotaciones.festones(nube, 50)
r = c.tapir("CreatePolylines", {"polylinesData": [{"coordinates": coords, "arcs": arcos, "floorInd": 0}]})
print(r)
g = r["elements"][0]["elementId"]["guid"]
c.tapir("ChangeSelectionOfElements", {"addElementsToSelection": [{"elementId": {"guid": g}}]})
time.sleep(40)
print(c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": g}}]}))
