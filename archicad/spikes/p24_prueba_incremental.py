"""P24 · Prueba de la reimportación incremental sin tocar el .rvt: copia el paquete exportado a
«<nombre> - prueba incremental.bimbridge» con 3 muros movidos y 1 puerta borrada (el criterio de aceptación de la
Fase 18), y actualiza las huellas del manifiesto para que el paquete siga siendo válido.

    py -3.11 spikes\\p24_prueba_incremental.py "<paquete.bimbridge>"
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

origen = Path(sys.argv[1])
destino = origen.with_name(origen.stem + " - prueba incremental.bimbridge")
if destino.exists():
    shutil.rmtree(destino)
shutil.copytree(origen, destino)
modelo = json.loads((destino / "model.json").read_text(encoding="utf-8"))
anfitriones = {a.get("hostUniqueId") for k in ("doors", "windows", "openings") for a in modelo["elements"].get(k, [])}
libres = [m for m in modelo["elements"]["walls"] if m.get("kind", "Basic") == "Basic" and m["uniqueId"] not in anfitriones
          and m.get("locationCurve", {}).get("start")]
movidos = []
for m, (dx, dy) in zip(libres, ((0, 0.5), (0.5, 0), (-0.5, 0))):
    for p in ("start", "end"):
        m["locationCurve"][p]["x"] += dx
        m["locationCurve"][p]["y"] += dy
    movidos.append(m["uniqueId"])
puerta = modelo["elements"]["doors"].pop(0)
(destino / "model.json").write_text(json.dumps(modelo, ensure_ascii=False), encoding="utf-8")
manifiesto = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
for c in manifiesto.get("contents", []):
    f = destino / c["path"]
    if f.is_file() and "sha256" in c:
        c["sha256"] = hashlib.sha256(f.read_bytes()).hexdigest()
(destino / "manifest.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
print("Paquete:", destino)
print("Muros movidos:", movidos)
print("Puerta quitada:", puerta["uniqueId"], puerta.get("mark"))
