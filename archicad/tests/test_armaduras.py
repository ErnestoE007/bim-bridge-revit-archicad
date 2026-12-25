"""Armaduras de acero: un IfcReinforcingBar por conjunto de varillas de Revit, probado antes con una muestra y, si
Archicad no lo entiende, facetado o como Forma."""
import json
import math
import shutil

import pytest

from bimbridge_ac import armaduras, importacion
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = armaduras.ETIQUETA


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, config=cargar_configuracion(), carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA]


def _rebars(paquete):
    return json.loads((paquete / "model.json").read_text(encoding="utf-8"))["elements"]["rebars"]


def _cambiar(paquete, cambio):
    ruta = paquete / "model.json"
    modelo = json.loads(ruta.read_text(encoding="utf-8"))
    cambio(modelo["elements"])
    ruta.write_text(json.dumps(modelo, ensure_ascii=False), encoding="utf-8")


def _caja(vertices):
    return tuple(f(v[i] for v in vertices) for i in range(3) for f in (min, max))


def _errores(items):
    return [it["message"] for it in items if it["status"] == "error"]


def test_las_varillas_llegan_a_su_sitio_y_a_su_capa(paquete):
    falso = ArchicadFalso()
    prep, items = _importar(falso, paquete)
    assert _errores(items) == [] and [it["status"] for it in items] == ["created", "created"]
    assert prep.plan_armaduras.describir() == ["Crear 2 conjuntos de varillas (25 varillas) con su forma y su sitio de Revit"]
    assert all(it.get("hint") is None for it in items)
    creadas = falso.muros.varillas.values()
    assert len(creadas) == 2                                  # la muestra con la que se probó ya no está
    for a, b in zip(sorted((_caja(v["vertices"]) for v in creadas), key=lambda c: c[5]),
                    sorted((armaduras.caja(e) for e in _rebars(paquete)), key=lambda c: c[5])):
        assert a == pytest.approx(b, abs=1e-5)
    capas = {h["index"]: h["name"] for h in falso.attrs["Layer"]}
    assert {capas[v["capa"]] for v in creadas} == {"Estructura - Armaduras"}
    assert "21 varillas de 10 mm" in items[1]["message"]


def test_el_ifc_lleva_los_pisos_de_archicad(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    pisos = falso.tapir("GetStories")["stories"]
    texto = falso.muros.fusiones[-1]
    assert texto.count("IFCBUILDINGSTOREY(") == len(pisos)
    assert "FILE_SCHEMA(('IFC2X3'))" in texto and texto.isascii()


def test_reimportar_sin_cambios_no_toca_nada(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes, fusiones = dict(falso.muros.varillas), len(falso.muros.fusiones)
    prep, items = _importar(falso, paquete)
    assert falso.muros.varillas == antes and len(falso.muros.fusiones) == fusiones
    assert not prep.plan_armaduras.hay_cambios and {it["status"] for it in items} == {"unchanged"}


def test_solo_se_rehace_el_conjunto_que_cambio(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = set(falso.muros.varillas)

    def mas_grueso(elementos):
        elementos["rebars"][0]["diameter"] = 0.016
    _cambiar(paquete, mas_grueso)
    prep, items = _importar(falso, paquete)
    assert sorted(it["status"] for it in items) == ["unchanged", "updated"] and _errores(items) == []
    despues = set(falso.muros.varillas)
    assert len(despues) == 2 and len(despues & antes) == 1    # la vieja se fue y la nueva está
    assert prep.plan_armaduras.describir()[0] == "Rehacer 1 conjuntos de varillas que cambiaron en Revit"


def test_lo_borrado_en_revit_se_borra_si_se_marca(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    _cambiar(paquete, lambda elementos: elementos["rebars"].pop())
    prep = importacion.preparar(falso, paquete, config=cargar_configuracion(), carpeta_estado=paquete.parent / "estado")
    assert "1 armaduras" in prep.plan_eliminados.describir()[0]
    prep.plan_eliminados.borrar = True
    assert importacion.importar(falso, prep, importacion.nuevo_informe(prep))
    assert len(falso.muros.varillas) == 1


@pytest.mark.parametrize("entiende, entidad", [(("IFCFACETEDBREP",), "IFCFACETEDBREP("), ((), None)])
def test_si_archicad_no_entiende_el_cuerpo_se_prueba_el_siguiente(paquete, entiende, entidad):
    falso = ArchicadFalso()
    falso.muros.traductor_ifc = entiende
    prep, items = _importar(falso, paquete)
    assert _errores(items) == []
    esperadas = sorted((armaduras.caja(e) for e in _rebars(paquete)), key=lambda c: c[5])
    if entidad:
        assert entidad in falso.muros.fusiones[-1]
        creadas = [v["vertices"] for v in falso.muros.varillas.values()]
        assert all(it["command"] == "IFCFileOperation" for it in items)
    else:
        assert not falso.muros.varillas                       # no quedan restos de las pruebas
        capas = {h["index"]: h["name"] for h in falso.attrs["Layer"]}
        creadas = [f["vertices"] for f in falso.muros.formas.values() if capas[f["capa"]] == "Estructura - Armaduras"]
        assert "han ido como Forma" in next(it["message"] for it in items if it["status"] == "skipped")
        assert not importacion.preparar(falso, paquete, config=cargar_configuracion(),
                                        carpeta_estado=paquete.parent / "estado").plan_armaduras.hay_cambios
    assert len(creadas) == 2
    for a, b in zip(sorted(map(_caja, creadas), key=lambda c: c[5]), esperadas):
        assert a == pytest.approx(b, abs=0.004)               # una varilla de pocas caras es algo más fina en diagonal


def test_si_falla_no_se_borra_lo_de_antes(paquete, monkeypatch):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = set(falso.muros.varillas)
    _cambiar(paquete, lambda elementos: elementos["rebars"][0].update(diameter=0.02))
    falso.muros.traductor_ifc = ()
    monkeypatch.setattr(falso.muros, "_CreateMorphs",
                        lambda p: {"elements": [{"error": {"code": 1, "message": "no"}} for _ in p["morphsData"]]})
    _prep, items = _importar(falso, paquete)
    assert _errores(items) == ["CreateMorphs: no"]
    assert set(falso.muros.varillas) == antes


def test_la_varilla_facetada_es_un_cuerpo_cerrado_con_su_volumen():
    eje = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 1, 1)]
    vertices, caras = armaduras.tubo(eje, 0.01)
    aristas = [(c[i], c[(i + 1) % len(c)]) for c in caras for i in range(len(c))]
    assert len(set(aristas)) == len(aristas) and all((b, a) in set(aristas) for a, b in aristas)
    volumen = 0.0
    for c in caras:
        for i in range(1, len(c) - 1):
            p, q, r = vertices[c[0]], vertices[c[i]], vertices[c[i + 1]]
            volumen += armaduras._escalar(p, armaduras._cruz(q, r)) / 6
    n = armaduras.LADOS
    seccion = n / 2 * 0.01 ** 2 * math.sin(2 * math.pi / n)
    assert volumen == pytest.approx(3 * seccion, rel=1e-6)    # positivo: las caras miran hacia fuera


def test_al_facetar_un_doblez_se_simplifica_sin_apartarse():
    arco = [(0.03 * math.cos(a), 0.03 * math.sin(a), 0.0) for a in (math.pi / 8 * i for i in range(5))]
    eje = [(0.03, -1.0, 0.0), *arco, (-1.0, 0.03, 0.0)]
    corto = armaduras.simplificar(eje)
    assert len(corto) == 5 and corto[0] == eje[0] and corto[-1] == eje[-1]
    vuelta = [(math.cos(a), math.sin(a), 0.0) for a in (math.pi / 4 * i for i in range(9))]     # cerrada: no se hunde
    assert len(armaduras.simplificar(vuelta)) == 9


def test_un_modelo_grande_va_en_varias_tandas_y_si_una_falla_siguen_las_demas(paquete, monkeypatch):
    monkeypatch.setattr(armaduras, "MAX_PUNTOS_IFC", 10)
    falso = ArchicadFalso()
    fusionar = falso.muros._IFCFileOperation

    def falla_la_segunda(p):
        r = fusionar(p) if len(falso.muros.fusiones) != 2 else {"success": False, "error": {"code": 1, "message": "no"}}
        if r["success"] is False:
            falso.muros.fusiones.append("")
        return r
    monkeypatch.setattr(falso.muros, "_IFCFileOperation", falla_la_segunda)
    _prep, items = _importar(falso, paquete)
    assert sorted(it["status"] for it in items) == ["created", "error"]
    assert "no pudo fusionar las armaduras: no" in _errores(items)[0]


def test_los_textos_con_acentos_van_codificados():
    assert armaduras._texto("Ø14 d'acer") == "'\\X2\\00D8\\X0\\14 d''acer'"
    assert len(armaduras.global_id("x")) == 22 and armaduras.global_id("x")[0] in "0123"


@pytest.mark.parametrize("metodo", ["barrido", "facetado"])
def test_un_lector_de_ifc_ajeno_ve_el_mismo_acero(paquete, tmp_path, metodo):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    geom, validar = pytest.importorskip("ifcopenshell.geom"), pytest.importorskip("ifcopenshell.validate")
    planes = [armaduras.ArmaduraPlan(e, "Estructura - Armaduras") for e in _rebars(paquete)]
    archivo = tmp_path / "a.ifc"
    pisos = [{"index": 0, "name": "Planta baja", "level": 0.0}, {"index": 1, "name": "Planta 1", "level": 3.2}]
    archivo.write_text(armaduras.escribir_ifc(planes, pisos, metodo), encoding="ascii")
    modelo = ifcopenshell.open(str(archivo))
    registro = validar.json_logger()
    validar.validate(modelo, registro, express_rules=True)
    assert registro.statements == []
    ajustes = geom.settings()
    ajustes.set("use-world-coords", True)
    barras = modelo.by_type("IfcReinforcingBar")
    assert len(barras) == 2
    for barra, p in zip(barras, planes):
        assert barra.ObjectType == p.elemento["typeName"]
        v = geom.create_shape(ajustes, barra).geometry.verts
        leida = _caja(list(zip(v[::3], v[1::3], v[2::3])))
        assert leida == pytest.approx(armaduras.caja(p.elemento), abs=0.004)
