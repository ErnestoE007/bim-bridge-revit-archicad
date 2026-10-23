"""Todo payload de los guiones de la Fase 0 cumple el esquema de Tapir antes de enviarse."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spikes"))

import hola  # noqa: E402
import p1_coordenadas_plano as p1  # noqa: E402
import p2_2d_en_hojas as p2  # noqa: E402
import p4_lado_exterior_muro as p4  # noqa: E402
import p5_morph_cuerpo as p5  # noqa: E402
import p8_losas_cubiertas as p8  # noqa: E402
import p9_columnas_vigas as p9  # noqa: E402
from comun import buscar_nodos  # noqa: E402

G = "8C2B4F2E-1D3A-4B5C-9E8F-0A1B2C3D4E5F"

PAYLOADS = [
    ("ShowAlert", hola.payload_hola()),
    ("CreateLayout", p1.payload_layout()),
    ("CreateDrawings", p1.payload_dibujo(G, G)),
    ("GetLayoutSettings", {"layoutDatabaseIds": [{"databaseId": {"guid": G}}]}),
    ("GetNavigatorItemTree", {"navigatorMapId": "ProjectMap"}),
    ("CreateWorksheets", {"worksheetsData": [{"name": "P2", "referenceId": "P2"}]}),
    ("CreateDetails", {"detailsData": [{"name": "P2", "referenceId": "P2"}]}),
    ("ChangeWindow", {"navigatorItemId": {"guid": G}}),
    ("ChangeWindow", {"windowType": "FloorPlan", "storyIndex": 0}),
    ("GetElementsByType", {"elementType": "Text", "databases": [{"databaseId": {"guid": G}}]}),
    *[(cmd, pl) for cmd, pl in p2.payload_2d("x").items()],
    ("CreateWalls", p4.payload_muros()),
    ("GetDetailsOfElements", {"elements": [{"elementId": {"guid": G}}]}),
    ("CreateMorphs", p5.payload_morph()),
    ("CreateSlabs", p8.payload_losas()),
    ("CreateRoofs", p8.payload_cubiertas()),
    ("CreateColumns", p9.payload_columnas()),
    ("CreateBeams", p9.payload_vigas()),
]


@pytest.mark.parametrize("comando,payload", PAYLOADS, ids=[f"{i}-{c}" for i, (c, _) in enumerate(PAYLOADS)])
def test_payload_de_spike_valido(validador, comando, payload):
    assert validador.problemas_entrada(comando, payload) == []


def test_p4_lado_del_cuerpo():
    assert p4.lado_del_cuerpo([{"x": 0, "y": 0}, {"x": 5, "y": 0}, {"x": 5, "y": 0.3}, {"x": 0, "y": 0.3}], 0) == "izquierda"
    assert p4.lado_del_cuerpo([{"x": 0, "y": 0}, {"x": 5, "y": 0}, {"x": 5, "y": -0.3}, {"x": 0, "y": -0.3}], 0) == "derecha"
    assert p4.lado_del_cuerpo([{"x": 0, "y": -0.15}, {"x": 5, "y": 0.15}], 0) == "centrado"


def test_p5_morph_es_cerrado_y_con_normales_hacia_fuera():
    body = p5.payload_morph()["morphsData"][0]["body"]
    v = [(p["x"], p["y"], p["z"]) for p in body["vertices"]]
    centro = tuple(sum(c) / len(v) for c in zip(*v))
    aristas = {}
    for pol in body["polygons"]:
        a, b, c = (v[i] for i in pol["vertexIds"])
        u = [b[k] - a[k] for k in range(3)]
        w = [c[k] - a[k] for k in range(3)]
        n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
        hacia_fuera = [a[k] - centro[k] for k in range(3)]
        assert sum(n[k] * hacia_fuera[k] for k in range(3)) > 0
        ids = pol["vertexIds"]
        for i in range(3):
            e = tuple(sorted((ids[i], ids[(i + 1) % 3])))
            aristas[e] = aristas.get(e, 0) + 1
    assert set(aristas.values()) == {2}  # cada arista la comparten dos caras: malla cerrada


def test_buscar_nodos_recorre_el_arbol():
    arbol = {"type": "ProjectItem", "children": [
        {"navigatorItem": {"type": "StoryItem", "name": "0", "children": []}},
        {"navigatorItem": {"type": "FolderItem", "children": [{"navigatorItem": {"type": "StoryItem", "name": "1"}}]}},
    ]}
    assert sorted(n["name"] for n in buscar_nodos(arbol, "StoryItem")) == ["0", "1"]
