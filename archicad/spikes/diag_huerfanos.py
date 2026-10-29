"""Diagnóstico: Formas (Morph) y objetos que hay en Archicad y no están en el mapping_state (huérfanos de una creación
que falló a medias). Con «borrar», los borra (con la planta baja delante)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from bimbridge_ac import capas, vistas  # noqa: E402

carpeta = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge")
estado = json.loads(next((carpeta / "estado").glob("*.mapping_state.json")).read_text(encoding="utf-8"))
conocidos = {(e.get("archicadGuid") or "").upper() for e in estado["entries"].values()}
c = cliente()
c.validar_respuestas = False
vistas.abrir_planta(c)
huerfanos = []
for tipo in ("Morph", "Object"):
    for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", []):
        g = e["elementId"]["guid"].upper()
        if g not in conocidos:
            huerfanos.append(g)
print("huérfanos:", huerfanos)
if huerfanos:
    det = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}} for g in huerfanos]})
    for g, d in zip(huerfanos, det.get("detailsOfElements", [])):
        print(g, d.get("type"), "piso", d.get("floorIndex"), "capa", d.get("layerIndex"))
cama = next((v for v in estado["entries"].values() if "0002b427" in json.dumps(v) or False), None)
print("estado cama:", {k: v for k, v in estado["entries"].items() if k.endswith("0002b427")})
if "borrar" in sys.argv[1:] and huerfanos:
    with capas.accesibles(c):  # en capa bloqueada Archicad no los borra
        print(c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in huerfanos]}))
