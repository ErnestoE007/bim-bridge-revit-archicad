"""P12b · Colocar un objeto GDL como lo hace la importación: CreateObjects + A/B/ZZYZX + medir + MoveElements.
Se prueba con «Sofá 01» (origen en una esquina) girado 45° en x ≥ 180, se comprueba la caja y se borra."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import ejecutar, guardar  # noqa: E402

from bimbridge_ac import mobiliario  # noqa: E402


def caja_girada(sx, sy, sz, cx, cy, giro):
    c, s = math.cos(giro), math.sin(giro)
    vs = []
    for z in (0, sz):
        for x in (-sx / 2, sx / 2):
            for y in (-sy / 2, sy / 2):
                vs.append({"x": cx + x * c - y * s, "y": cy + x * s + y * c, "z": z})
    return {"vertices": vs, "faces": [[0, 1, 2]]}


def principal(c):
    casos = []
    for nombre, parte, giro in (("sofá 45°", "Sofá 01", math.pi / 4), ("silla 180°", "Silla 01", math.pi)):
        malla = caja_girada(2.1, 0.9, 0.8, 182.0 + len(casos) * 6, 3.0, giro)
        e = {"uniqueId": f"prueba-{len(casos)}", "category": "OST_Furniture", "location": {"x": 182.0 + len(casos) * 6, "y": 3.0, "z": 0.0},
             "rotation": giro, "mirrored": False, "size": {"x": 2.1, "y": 0.9, "z": 0.8}}
        p = mobiliario.ObjetoPlan(e, nombre, {"elevation": 0.0}, "Mobiliario", parte, malla, "crear")
        r = mobiliario.Resultado(p, None, "crear")
        item = c.tapir("CreateObjects", {"objectsData": [mobiliario.payload_objeto(p, 0)]})["elements"][0]
        r.guid = item["elementId"]["guid"]
        mobiliario._ajustar_objetos(c, [r])
        caja = c.tapir("Get3DBoundingBoxes", {"elements": [{"elementId": {"guid": r.guid}}]})["boundingBoxes3D"][0]
        fallos, avisos = mobiliario.revisar(p, mobiliario._caja_leida(caja))
        print(f"{nombre}: esperada {[round(v, 3) for v in p.caja]}\n   leída  {[round(v, 3) for v in mobiliario._caja_leida(caja)]}"
              f"\n   fallos {fallos} avisos {avisos + r.avisos}")
        casos.append({"nombre": nombre, "fallos": fallos, "avisos": avisos + r.avisos, "caja": caja})
        c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": r.guid}}]})
    guardar("P12b", "; ".join(f"{x['nombre']}: {'ok' if not x['fallos'] else 'fallo'}" for x in casos), {"casos": casos}, [])


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
