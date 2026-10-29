"""P19: ¿se puede quitar el título de un Dibujo colocado (titleLibraryPartIndex)? Lee los dibujos de las tablas en los
Planos (report.json), prueba en el primero los valores que se pasen (por defecto 0 y -1) y relee. Guarda en
docs/spikes/resultados/p19_titulo_dibujo.json."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente, RESULTADOS  # noqa: E402

carpeta = Path(r"E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge")
informe = json.loads((carpeta / "report.json").read_text(encoding="utf-8"))
dibujos = {i["name"]: i["archicadGuid"] for i in informe["items"]
           if i.get("command") == "CreateDrawings" and i.get("archicadGuid")}
c = cliente()
c.validar_respuestas = False
salida = {}


def leer(nombre, g):
    d = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}}]})["detailsOfElements"][0]
    t = d.get("details", {}).get("typeSpecificDetails", d)
    res = {k: t.get(k) for k in ("name", "nameType", "titleLibraryPartIndex", "titleElementId", "pos")}
    print(nombre, json.dumps(res, ensure_ascii=False))
    return res


for k, g in dibujos.items():
    salida[k] = {"antes": leer(k, g)}
prueba = next(k for k in dibujos if k.startswith("Tabla - "))
valores = [int(v) for v in sys.argv[1:]] or [0]
for v in valores:
    r = c.tapir("SetDetailsOfElements", {"elementsWithDetails": [
        {"elementId": {"guid": dibujos[prueba]}, "details": {"typeSpecificDetails": {"titleLibraryPartIndex": v}}}]})
    print("set", v, json.dumps(r)[:300])
    salida[prueba][f"tras_{v}"] = {"respuesta": r, "detalle": leer(prueba, dibujos[prueba])}
RESULTADOS.mkdir(parents=True, exist_ok=True)
(RESULTADOS / "p19_titulo_dibujo.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
