"""Abre en Archicad el Plano (o la vista) cuyo nombre contiene el texto dado: py -3.11 archicad/spikes/abrir_plano.py "P18 prueba"."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from p16_vistas import _todos  # noqa: E402

texto = sys.argv[1]
c = cliente()
for mapa in ("LayoutBook", "PublicViewMap"):
    for n in _todos(c.tapir("GetNavigatorItemTree", {"navigatorMapId": mapa})["navigatorItemTree"]):
        if texto in (n.get("name") or "") and n.get("type") not in ("DrawingItem", "FolderItem", "SubSetItem"):
            print(mapa, n["type"], n["name"], c.tapir("ChangeWindow", {"navigatorItemId": n["navigatorItemId"]}))
            raise SystemExit(0)
print("No encontrado")
