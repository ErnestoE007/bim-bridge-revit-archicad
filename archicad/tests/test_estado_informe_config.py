"""mapping_state.json, informe y config/."""
import json

import pytest

from bimbridge_ac.configuracion import cargar_configuracion
from bimbridge_ac.errores import ContratoInvalido
from bimbridge_ac.estado_mapeo import EstadoMapeo, huella
from bimbridge_ac.informe import Informe

GUID = "8c2b4f2e-1d3a-4b5c-9e8f-0a1b2c3d4e5f"


def test_huella_estable_e_ignora_ruido(caso_patron):
    muro = caso_patron.model["elements"]["walls"][0]
    h = huella(muro)
    otro = dict(reversed(list(muro.items())))  # mismo contenido, otro orden
    otro["elementId"] = 99999                    # campo volátil
    otro["height"] = muro["height"] + 0.00001    # ruido por debajo de 0,1 mm
    assert huella(otro) == h
    otro["height"] = muro["height"] + 0.01       # 1 cm sí es un cambio
    assert huella(otro) != h


def test_estado_clasifica_y_detecta_eliminados(tmp_path, caso_patron):
    doc = caso_patron.manifest["source"]["documentUniqueId"]
    muros = caso_patron.model["elements"]["walls"]
    e = EstadoMapeo(doc)
    for m in muros[:3]:
        e.registrar(m, GUID, "CreateWalls")
    ruta = tmp_path / "mapping_state.json"
    e.guardar(ruta)

    e2 = EstadoMapeo.cargar(ruta, doc)
    assert e2.guid_de(muros[0]["uniqueId"]) == GUID
    assert e2.clasificar(muros[0]) == "sin_cambios"
    muros[1]["height"] = 2.5
    assert e2.clasificar(muros[1]) == "cambiado"
    assert e2.clasificar(muros[4]) == "nuevo"
    actuales = {m["uniqueId"] for m in muros[:2]}
    assert e2.eliminados(actuales) == [muros[2]["uniqueId"]]


def test_estado_de_otro_proyecto_se_rechaza(tmp_path):
    ruta = tmp_path / "m.json"
    EstadoMapeo("doc-a").guardar(ruta)
    with pytest.raises(ValueError, match="otro proyecto"):
        EstadoMapeo.cargar(ruta, "doc-b")


def test_estado_corrupto_se_rechaza(tmp_path):
    ruta = tmp_path / "m.json"
    ruta.write_text(json.dumps({"schemaVersion": "4.0.0", "documentUniqueId": "x", "updatedAt": "2026-01-01T00:00:00Z",
                                "entries": {"no-es-uniqueid": {}}}), encoding="utf-8")
    with pytest.raises(ContratoInvalido):
        EstadoMapeo.cargar(ruta, "x")


def test_informe_json_y_html(tmp_path):
    inf = Informe("caso_patron.bimbridge", "Caso Patron.rvt", "29.0.0 (3000)", "1.7.1")
    inf.agregar("created", "OST_Walls", "", revit_unique_id="u1", archicad_guid=GUID, command="CreateWalls", route="N")
    inf.agregar("skipped", "OST_Rebar", "Archicad no modela armaduras", hint="Exportarlas por IFC", route="X")
    inf.agregar("error", "OST_Doors", "Tapir: ownerWallId no encontrado", command="CreateDoors")
    assert inf.diferencia(category="OST_Rooms", quantity="area", revit=20.0, archicad=20.05) < 0.5
    inf.diferencia(category="OST_Rooms", quantity="area", revit=20.0, archicad=21.0, causa="Reglas de reducción de área")
    inf.terminar()
    rj, rh = inf.guardar(tmp_path)
    doc = json.loads(rj.read_text(encoding="utf-8"))
    assert doc["summary"] == {"created": 1, "updated": 0, "unchanged": 0, "deleted": 0, "skipped": 1, "errors": 1}
    assert len(doc["quantityDiffs"]) == 1
    h = rh.read_text(encoding="utf-8")
    assert 'role="alert"' in h and "Errores (1)" in h and "Omitido (1)" in h and "Reglas de reducción" in h


def test_informe_exige_motivo_en_omitidos():
    with pytest.raises(ValueError, match="motivo"):
        Informe("x").agregar("skipped", "OST_Rebar")


def test_config_de_ejemplo_carga_y_se_usa(raiz):
    cfg = cargar_configuracion(raiz / "config")
    assert cfg.capa_para("OST_Walls", "Fachada vidrio cortina") == ("Muros - Cortina", False)
    assert cfg.capa_para("OST_Walls", "Tabique 10") == ("Muros - Interiores", False)
    assert cfg.capa_para("OST_Walls", "Ladrillo 25") == ("Muros - Exteriores", False)
    assert cfg.capa_para("OST_Planting", "Árbol") == ("Entorno", False)
    assert cfg.capa_para("OST_Mass", "Volumen") == ("RVT - Sin mapeo", True)
    assert cfg.favorito_para("OST_Walls", "Ladrillo 25", "Muro básico") == ("Muro ladrillo 25", False)
    assert cfg.favorito_para("OST_Walls", "Desconocido", "Muro básico") == ("Muro genérico", True)
    assert cfg.favorito_para("OST_Columns", "x") == (None, False)
    assert cfg.gdl_para("Mesa rectangular", "160 x 80")["libraryPartName"] == "Mesa Rectangular 29"
    assert cfg.gdl_para("Silla oficina", "Estándar") is None
    assert "Resistencia al fuego" in cfg.parametros_para("OST_Walls") and "Marca" in cfg.parametros_para("OST_Walls")


def test_config_invalida_se_rechaza(raiz, tmp_path):
    for f in (raiz / "config").glob("*.json"):
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    capas = json.loads((tmp_path / "layers.json").read_text(encoding="utf-8"))
    capas["rules"][0]["category"] = "Muros"  # no es un BuiltInCategory
    (tmp_path / "layers.json").write_text(json.dumps(capas), encoding="utf-8")
    with pytest.raises(ContratoInvalido, match="category"):
        cargar_configuracion(tmp_path)


def test_generador_es_reproducible(raiz, tmp_path):
    """Regenerar desde vendor/tapir produce exactamente el archivo incluido."""
    import sys
    sys.path.insert(0, str(raiz / "archicad" / "tools"))
    import generar_validadores
    destino = tmp_path / "t.json"
    generar_validadores.main(["--destino", str(destino)])
    incluido = raiz / "archicad" / "bimbridge_ac" / "generado" / "tapir_esquemas.json"
    assert json.loads(destino.read_text(encoding="utf-8")) == json.loads(incluido.read_text(encoding="utf-8"))


def test_con_el_instalador_los_mapeos_son_del_usuario(raiz, tmp_path, monkeypatch):
    import shutil

    from bimbridge_ac.configuracion import carpeta_por_defecto
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    instalada = tmp_path / "BIM Bridge"
    shutil.copytree(raiz / "config", instalada / "config")
    assert carpeta_por_defecto(instalada) == instalada / "config"  # sin la marca del instalador

    (instalada / "instalado.json").write_text("{}", encoding="utf-8")
    suya = tmp_path / "Roaming" / "BimBridge" / "config"
    suya.mkdir(parents=True)
    (suya / "layers.json").write_text("mío", encoding="utf-8")
    assert carpeta_por_defecto(instalada) == suya
    assert (suya / "layers.json").read_text(encoding="utf-8") == "mío"
    assert {f.name for f in suya.iterdir()} == {f.name for f in (raiz / "config").glob("*.json")}
