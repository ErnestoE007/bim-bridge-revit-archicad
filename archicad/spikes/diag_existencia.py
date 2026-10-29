"""Diagnóstico: con la planta baja delante, ¿siguen en Archicad los elementos del mapping_state? Cuenta por tipo cuántos
hay en Archicad y cuántos del estado faltan (posibles borrados) o sobran (posibles duplicados)."""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from bimbridge_ac import vistas  # noqa: E402

carpeta = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge")
estado = json.loads(next((carpeta / "estado").glob("*.mapping_state.json")).read_text(encoding="utf-8"))
c = cliente()
c.validar_respuestas = False
vistas.abrir_planta(c)
tipos = ["Wall", "Door", "Window", "Slab", "Roof", "Column", "Beam", "Stair", "Railing", "Zone", "Object", "Morph", "Mesh", "Opening"]
vivos = {}
for t in tipos:
    gs = {e["elementId"]["guid"].upper() for e in c.tapir("GetElementsByType", {"elementType": t}).get("elements", [])}
    vivos[t] = gs
todos = set().union(*vivos.values())
elems = {k: v for k, v in estado["entries"].items() if v.get("kind") == "element" and v.get("archicadGuid")}
faltan = Counter(v["category"] for v in elems.values() if v["archicadGuid"].upper() not in todos)
print("en Archicad:", {t: len(g) for t, g in vivos.items()})
print("en el estado:", Counter(v["category"] for v in elems.values()))
print("del estado que faltan:", dict(faltan))
