"""Diagnóstico: relee los dibujos que BIM Bridge colocó en los Planos (según el mapping_state) y lo guarda en
docs/spikes/resultados/diag_planos.json. Con «mover», además los mueve a donde dice Revit y relee."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente, RESULTADOS  # noqa: E402

carpeta = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge")
informe = json.loads((carpeta / "report.json").read_text(encoding="utf-8"))
dibujos = {i["name"]: i for i in informe["items"] if i.get("command") == "CreateDrawings" and i.get("archicadGuid")}
c = cliente()
salida = {"dibujos": {}}
guids = [v["archicadGuid"] for v in dibujos.values()]
det = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})
for (k, v), d in zip(dibujos.items(), det.get("detailsOfElements", [])):
    salida["dibujos"][k] = {"entrada": v, "detalle": d}
    print(k, json.dumps(d.get("details", d), ensure_ascii=False)[:400])
RESULTADOS.mkdir(parents=True, exist_ok=True)
(RESULTADOS / "diag_planos.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")

if "borrar" in sys.argv[1:]:
    # Borra esos dibujos: Archicad solo deja borrarlos con su Plano delante, así que se prueba en cada Plano.
    planos = [i["archicadGuid"] for i in informe["items"] if i.get("command") == "CreateLayout" and i.get("archicadGuid")]
    for plano in planos:
        c.tapir("ChangeWindow", {"windowType": "Layout", "databaseId": {"guid": plano}})
        r = c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})
        print("borrar en", plano, json.dumps(r)[:300])
    det = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})
    print("quedan:", json.dumps(det)[:600])
    from bimbridge_ac import vistas
    vistas.abrir_planta(c)
