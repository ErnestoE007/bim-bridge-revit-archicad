"""P26 · Cómo entran en Archicad las varillas de acero del paquete (elements.rebars) con cada método de armaduras.py.
Crea unas pocas, mide qué salió (tipo, piso, capa, caja 3D frente a la de Revit, segundos) y las borra. También mira si
la fusión añadió pisos o capas. No guarda el proyecto.

    py -3.11 spikes\\p26_armaduras.py "<paquete.bimbridge>"
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from bimbridge_ac import armaduras, capas, configuracion, vistas  # noqa: E402

paquete = Path(sys.argv[1])
modelo = json.loads((paquete / "model.json").read_text(encoding="utf-8"))
plan = armaduras.planificar(modelo, configuracion.cargar_configuracion())
if not plan.elementos:
    sys.exit("El paquete no trae armaduras (elements.rebars).")
muestra = armaduras._muestra(plan.elementos)
print(f"{len(plan.elementos)} conjuntos, {sum(p.varillas for p in plan.elementos)} varillas; se prueban {len(muestra)}")
c = cliente()
vistas.abrir_planta(c)


def nombres_capas():
    return {int(h["index"]): h["name"] for h in c.tapir("GetAttributesByType", {"attributeType": "Layer"})["attributes"]}


pisos = c.tapir("GetStories")["stories"]
capas_antes = set(nombres_capas().values())
with capas.accesibles(c), tempfile.TemporaryDirectory() as temporal:
    for metodo in armaduras.METODOS:
        inicio = time.time()
        if metodo == "forma":
            guids, fallos = armaduras._crear_formas(c, muestra, pisos)
        else:
            guids, fallos = armaduras._crear_por_ifc(c, muestra, pisos, metodo, Path(temporal)), {}
        print(f"\n== {metodo}: {len(guids)} de {len(muestra)} en {time.time() - inicio:.1f} s", fallos or "")
        problemas = armaduras._medir(c, muestra, guids)
        for p in muestra:
            print(f"   {p.nombre} · {p.varillas} varillas:", problemas.get(p.uid, "en su sitio"))
        creados = [g for lista in guids.values() for g in lista]
        if creados:
            detalles = c.tapir("GetDetailsOfElements", {"elements": [armaduras._id(g) for g in creados]})["detailsOfElements"]
            cab = nombres_capas()
            for d in detalles:
                print("   ", d.get("type"), "piso", d.get("floorIndex"), "capa", cab.get(d.get("layerIndex")))
            quedan = armaduras._borrar(c, creados)
            print("   Borradas" if not quedan else f"   No se pudieron borrar {len(quedan)}")
despues = c.tapir("GetStories")["stories"]
print("\nPisos iguales:", [s["level"] for s in pisos] == [s["level"] for s in despues])
print("Capas nuevas del traductor:", sorted(set(nombres_capas().values()) - capas_antes) or "ninguna")
