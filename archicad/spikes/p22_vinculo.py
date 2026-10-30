"""P22 · Modelo vinculado como módulo: copia el .pln abierto, lo abre, deja en él solo dos muros de prueba (piso 0 y
piso 1, en x=30), lo guarda, vuelve al proyecto y lo coloca como módulo vinculado en el origen. Mide dónde quedan
los muros vinculados y si la paleta/Tapir siguen respondiendo tras cambiar de proyecto.

    py -3.11 spikes\\p22_vinculo.py crear
    py -3.11 spikes\\p22_vinculo.py borrar     (quita el ejemplar y vuelve a abrir el proyecto desde el disco)
"""
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import cliente  # noqa: E402
from bimbridge_ac import capas  # noqa: E402

ESTADO = Path(__file__).resolve().parent / "p22_estado.json"


def info(c):
    r = c.tapir("GetProjectInfo")
    print("Proyecto:", r)
    return r


def muros_en_x30(c):
    ids = c.tapir("GetElementsByType", {"elementType": "Wall"})["elements"]
    if not ids:
        return []
    det = c.tapir("GetDetailsOfElements", {"elements": ids})["detailsOfElements"]
    salida = []
    for e, d in zip(ids, det):
        dd = d.get("details", {})
        b = dd.get("begCoordinate", {})
        if abs(b.get("x", 0) - 30) < 0.01:
            salida.append({"guid": e["elementId"]["guid"], "floorIndex": d.get("floorIndex"), "hotlinkId": d.get("hotlinkId"),
                           "beg": b, "z": dd.get("zCoordinate"), "height": dd.get("height")})
    return salida


def crear():
    c = cliente()
    anfitrion = info(c)["projectPath"]
    copia = str(Path(anfitrion).with_name("P22 vinculo.pln"))
    shutil.copy2(anfitrion, copia)
    print("OpenProject copia:", c.tapir("OpenProject", {"projectFilePath": copia}))
    time.sleep(5)
    info(c)
    pisos = c.tapir("GetStories")
    print("Pisos de la copia:", [(s.get("index"), s.get("name"), s.get("level")) for s in pisos.get("stories", [])])
    todos = c.tapir("GetAllElements")["elements"]
    print("Elementos en la copia:", len(todos))
    with capas.accesibles(c):
        if todos:
            print("Borrar:", str(c.tapir("DeleteElements", {"elements": todos}))[:200])
        muros = c.tapir("CreateWalls", {"wallsData": [
            {"begCoordinate": {"x": 30.0, "y": 0.0}, "endCoordinate": {"x": 35.0, "y": 0.0}, "floorIndex": 0,
             "zCoordinate": 0.0, "height": 3.0, "structureType": "Basic", "thickness": 0.3},
            {"begCoordinate": {"x": 30.0, "y": 2.0}, "endCoordinate": {"x": 35.0, "y": 2.0}, "floorIndex": 1,
             "zCoordinate": 0.5, "height": 2.0, "structureType": "Basic", "thickness": 0.3},
        ]})
    print("Muros en la copia:", muros)
    print("En la copia:", muros_en_x30(c))
    print("SaveProject:", c.tapir("SaveProject"))
    print("OpenProject anfitrión:", c.tapir("OpenProject", {"projectFilePath": anfitrion}))
    time.sleep(5)
    info(c)
    nodos = c.tapir("CreateHotlinkNodes", {"hotlinkNodes": [{"sourceLocation": copia, "storyRangeType": "AllStories"}]})
    print("Nodos:", nodos)
    nodo = nodos["hotlinkNodes"][0]["hotlinkNodeId"]
    ej = c.tapir("CreateHotlinkInstances", {"hotlinkInstances": [
        {"hotlinkNodeId": nodo, "origin": {"x": 0.0, "y": 0.0, "z": 0.0}, "floorIndex": 0, "adjustLevelDiffs": False}]})
    print("Ejemplares:", ej)
    print("Hotlinks:", json.dumps(c.tapir("GetHotlinks"), ensure_ascii=False)[:800])
    vinculados = muros_en_x30(c)
    print("Muros vinculados:", json.dumps(vinculados, ensure_ascii=False, indent=1))
    ESTADO.write_text(json.dumps({"anfitrion": anfitrion, "copia": copia, "nodo": nodo, "ejemplares": ej,
                                  "vinculados": vinculados}, ensure_ascii=False, indent=1), encoding="utf-8")


def borrar():
    c = cliente()
    e = json.loads(ESTADO.read_text(encoding="utf-8"))
    ids = [x for x in e["ejemplares"]["elements"] if "elementId" in x]
    print("Borrar ejemplar:", c.tapir("DeleteElements", {"elements": ids}))
    print("Hotlinks:", c.tapir("GetHotlinks"))
    print("Reabrir:", c.tapir("OpenProject", {"projectFilePath": e["anfitrion"]}))
    time.sleep(5)
    print("Hotlinks tras reabrir:", c.tapir("GetHotlinks"))


{"crear": crear, "borrar": borrar}[sys.argv[1]]()
