"""Fase 8 · Pilares, vigas y cimentaciones: cotas absolutas, giro, inclinación (P9/P9b), anclaje y reimportación."""
import copy
import json
import math
import shutil

import pytest

from bimbridge_ac import estructura, importacion
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = estructura.ETIQUETA


def test_anclaje_de_la_justificacion_de_revit():
    assert estructura.anclaje("Top", "Center") == "TopCenter"
    assert estructura.anclaje("Center", "Center") == "Center"
    assert estructura.anclaje("Center", "Left") == "MiddleLeft"
    assert estructura.anclaje("Bottom", "Right") == "BottomRight"


def test_inclinacion_hacia_x_es_direccion_menos_90(caso_patron):
    plan = estructura.planificar(caso_patron.model, cargar_configuracion(), {}, {})
    inclinado = next(p for p in plan.columnas if p.inclinacion)
    pendiente, direccion = inclinado.inclinacion
    assert pendiente == pytest.approx(math.atan2(3.2, 0.8))
    assert direccion == pytest.approx(-math.pi / 2)      # P9b: 0 lleva la cabeza hacia +y, −90° hacia +x
    assert inclinado.base == pytest.approx((3.0, 6.0, 0.0)) and inclinado.altura == pytest.approx(3.2)


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA], informe


def test_caso_patron_sin_errores(paquete, caso_patron):
    falso = ArchicadFalso()
    _prep, items, _ = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    # 3 pilares, 3 vigas, la zapata aislada (pilar corto) y la corrida (losa)
    assert sum(1 for it in items if it["status"] == "created") == 8
    sim = falso.muros
    assert len(sim.columnas) == 4 and len(sim.vigas) == 3

    elementos = caso_patron.model["elements"]
    guid = {it["revitUniqueId"]: it["archicadGuid"] for it in items}
    girado = sim.columnas[guid[elementos["columns"][0]["uniqueId"]]]["datos"]
    assert girado["axisRotationAngle"] == pytest.approx(math.radians(30)) and girado["coordinates"]["z"] == 0.0
    assert girado["width"] == 0.3 and girado["isWidthAndHeightLinked"] is False and "buildingMaterialId" in girado
    circular = sim.columnas[guid[elementos["columns"][1]["uniqueId"]]]["datos"]
    assert circular["circleBased"] is True and circular["width"] == 0.4
    assert sim.columnas[guid[elementos["columns"][2]["uniqueId"]]]["inclinada"] is True

    v1, _v2, v3 = (sim.vigas[guid[v["uniqueId"]]]["datos"] for v in elementos["beams"])
    # Cota ABSOLUTA de la cara superior (P9): la viga de Planta 1 a 3,2 y la de Planta 2 a 6,4.
    assert (v1["zCoordinate"], v1["floorIndex"], v1["anchorPoint"]) == (3.2, 1, "TopCenter")
    assert (v3["zCoordinate"], v3["floorIndex"]) == (6.4, 2)

    zapata = sim.columnas[guid[elementos["foundations"][0]["uniqueId"]]]["datos"]
    assert zapata["coordinates"]["z"] == pytest.approx(-0.5) and zapata["height"] == pytest.approx(0.5)
    corrida = sim.losas[guid[elementos["foundations"][1]["uniqueId"]]]["datos"]
    assert corrida["level"] == pytest.approx(-0.2) and corrida["referencePlaneLocation"] == "Top"


def test_la_comprobacion_detecta_una_viga_a_otra_altura(paquete):
    falso = ArchicadFalso()
    original = falso.muros._CreateBeams

    def mas_alta(p):
        p = copy.deepcopy(p)
        for d in p["beamsData"]:
            d["zCoordinate"] += 0.3
        return original(p)

    falso.muros._CreateBeams = mas_alta
    _prep, items, _ = _importar(falso, paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert sum(1 for e in errores if "La línea de referencia quedó" in e) == 3
    assert any("altura más alta del cuerpo" in e for e in errores)


def test_la_comprobacion_detecta_una_inclinacion_al_reves(paquete):
    falso = ArchicadFalso()
    original = falso.muros._ModifyColumns

    def al_reves(p):
        p = copy.deepcopy(p)
        for d in p["columnsWithDetails"]:
            d["slantDirectionAngle"] += math.pi
        return original(p)

    falso.muros._ModifyColumns = al_reves
    _prep, items, _ = _importar(falso, paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert "Se inclina hacia otro lado que en Revit." in errores
    assert any("x mínima del cuerpo" in e for e in errores)


def test_la_comprobacion_detecta_un_giro_distinto(paquete):
    falso = ArchicadFalso()
    original = falso.muros._CreateColumns

    def sin_giro(p):
        p = copy.deepcopy(p)
        for d in p["columnsData"]:
            d["axisRotationAngle"] = 0.0
        return original(p)

    falso.muros._CreateColumns = sin_giro
    _prep, items, _ = _importar(falso, paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert errores and all("girada" in e or "del cuerpo" in e for e in errores)


def test_reimportar_no_duplica_y_un_cambio_recrea(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = (set(falso.muros.columnas), set(falso.muros.vigas))
    _prep, items, _ = _importar(falso, paquete)
    assert (set(falso.muros.columnas), set(falso.muros.vigas)) == antes
    assert {it["status"] for it in items} == {"unchanged"}

    modelo = paquete / "model.json"
    doc = json.loads(modelo.read_text(encoding="utf-8"))
    viga = doc["elements"]["beams"][1]
    viga["axis"]["start"]["z"] = viga["axis"]["end"]["z"] = 2.9
    viga["boundingBox"]["min"]["z"], viga["boundingBox"]["max"]["z"] = 2.4, 2.9
    modelo.write_text(json.dumps(doc), encoding="utf-8")
    _prep, items, _ = _importar(falso, paquete)
    assert [it["status"] for it in items].count("updated") == 1
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert len(falso.muros.vigas) == 3
    assert sorted(v["datos"]["zCoordinate"] for v in falso.muros.vigas.values()) == pytest.approx([2.9, 3.2, 6.4])


def test_seccion_de_perfil_sin_cuerpo_se_omite(caso_patron):
    modelo = copy.deepcopy(caso_patron.model)
    modelo["elements"]["beams"][0]["section"] = {"shape": "profile", "profileName": "IPE 200",
                                                  "outline": [{"points": [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 0, "y": 1}]}]}
    plan = estructura.planificar(modelo, cargar_configuracion(), {}, {})
    assert len(plan.vigas) == 2 and plan.omitidos[0][2] == "Sección de perfil sin cuerpo en el paquete."


def test_justificacion_origen_y_desfase_y_se_avisan(caso_patron):
    modelo = copy.deepcopy(caso_patron.model)
    viga = modelo["elements"]["beams"][0]
    viga["zJustification"], viga["yOffset"], viga["zOffset"] = "Origin", 0.05, -0.1
    plan = estructura.planificar(modelo, cargar_configuracion(), {}, {})
    p = next(v for v in plan.vigas if v.elemento["uniqueId"] == viga["uniqueId"])
    assert p.anclaje == "TopCenter" and p.z == pytest.approx(3.1)
    assert any("Origen" in a for a in p.avisos) and any("desfase Y" in a for a in p.avisos)


def test_la_preparacion_lo_describe(paquete):
    prep = importacion.preparar(ArchicadFalso(), paquete)
    seccion = next(s for s in prep.secciones if s.titulo == ETIQUETA)
    assert seccion.lineas == ["Crear 3 pilares", "Crear 3 vigas", "Crear 1 zapata aislada", "Crear 1 cimentación como losa"]
    assert "3 pilares · 3 vigas · 2 cimentaciones" in prep.resumen_manifiesto["Contenido"]


def test_inclinado_con_extremos_perpendiculares_avisa_sin_error(paquete):
    """Revit corta en perpendicular al eje (la caja baja de 0 y pasa de la cabeza); Archicad, en horizontal."""
    modelo = paquete / "model.json"
    doc = json.loads(modelo.read_text(encoding="utf-8"))
    inclinado = next(c for c in doc["elements"]["columns"] if c.get("slanted"))
    # Datos del pilar inclinado del Caso Patrón real (Revit 2026): 300 × 450 girado 90°, la cabeza 0,8 m hacia +x.
    inclinado.update({"rotation": math.pi / 2, "section": {"shape": "rectangular", "width": 0.3, "depth": 0.45},
                      "boundingBox": {"min": {"x": 2.781718, "y": 5.85, "z": -0.054571},
                                      "max": {"x": 4.018282, "y": 6.15, "z": 3.254571}}})
    modelo.write_text(json.dumps(doc), encoding="utf-8")
    falso = ArchicadFalso()
    _prep, items, _ = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    item = next(it for it in items if it["revitUniqueId"] == inclinado["uniqueId"])
    assert "perpendicular al eje" in json.dumps(item, ensure_ascii=False)
    # P9c: la sección gira axisRotationAngle + slantDirectionAngle → 90° = 180° + (−90°)
    datos = falso.muros.columnas[item["archicadGuid"]]["datos"]
    assert abs(math.remainder(datos["axisRotationAngle"] - math.pi, 2 * math.pi)) < 1e-6
    caja = falso.muros.caja_columna(item["archicadGuid"])
    assert (caja["yMin"], caja["yMax"]) == pytest.approx((5.85, 6.15))
