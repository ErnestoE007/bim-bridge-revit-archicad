"""Rehace las superficies «RVT - …» que salían negras en los .pln ya importados, actualiza sus módulos vinculados
y deja abierto el último. Uso: py -3.11 reparar_superficies.py <vínculo.pln>… -- <anfitrión.pln>…"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bimbridge_ac import atributos  # noqa: E402
from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402

c = ClienteArchicad(timeout=600.0)
corte = sys.argv.index("--")
vinculos, anfitriones = sys.argv[1:corte], sys.argv[corte + 1:]
c.tapir("SaveProject")
for ruta in vinculos + anfitriones:
    c.tapir("OpenProject", {"projectFilePath": ruta})
    hechas = atributos.reparar_superficies(c, "RVT - ")
    if ruta in anfitriones:
        nodos = [h["hotlinkNodeId"] for h in c.tapir("GetHotlinks").get("hotlinks", [])]
        if nodos:
            c.tapir("UpdateHotlinks", {"hotlinkNodes": [{"hotlinkNodeId": n} for n in nodos]})
    c.tapir("SaveProject")
    print(f"{Path(ruta).name}: {len(hechas)} superficies reparadas")
