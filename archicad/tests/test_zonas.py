"""Fase 10 · Habitaciones → zonas: zona manual con el contorno de Revit (P11), favorito «Zona Genérica», categoría por
departamento; nombre, número y área releídos por propiedades; altura y cota solo avisan."""
import json
import shutil

import pytest

from bimbridge_ac import importacion, zonas
from bimbridge_ac.configuracion import cargar_configuracion
from test_paleta import ArchicadFalso

ETIQUETA = zonas.ETIQUETA


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _importar(falso, paquete):
    prep = importacion.preparar(falso, paquete, carpeta_estado=paquete.parent / "estado")
    informe = importacion.nuevo_informe(prep)
    assert importacion.importar(falso, prep, informe)
    return prep, [it for it in informe.items if it["category"] == ETIQUETA]


def _editar(paquete, cambio):
    modelo = paquete / "model.json"
    doc = json.loads(modelo.read_text(encoding="utf-8"))
    cambio(doc)
    modelo.write_text(json.dumps(doc), encoding="utf-8")


def test_caso_patron_sin_errores(paquete):
    falso = ArchicadFalso()
    _prep, items = _importar(falso, paquete)
    assert [it["message"] for it in items if it["status"] == "error"] == []
    assert sum(1 for it in items if it["status"] == "created") == 6
    datos = sorted((z["datos"] for z in falso.muros.zonas.values()), key=lambda d: d["numberStr"])
    assert [(d["numberStr"], d["name"]) for d in datos][:2] == [("1", "Estar"), ("2", "Cocina")]
    assert {d["favoriteName"] for d in datos} == {"Zona Genérica"} and {d["floorIndex"] for d in datos} == {0}
    estar = datos[0]
    assert estar["geometry"]["polygonCoordinates"][0] == {"x": 0.125, "y": 4.05}
    assert estar["stampPosition"] == pytest.approx({"x": 3.0375, "y": 5.9625})
    # La altura sale del favorito (3,00) y en Revit es 3,20: se avisa, no es error.
    assert "Archicad no deja fijarla" in items[0]["hint"]


def test_area_distinta_es_error(paquete):
    _editar(paquete, lambda doc: doc["elements"]["rooms"][0].update(area=doc["elements"]["rooms"][0]["area"] * 1.02))
    _prep, items = _importar(ArchicadFalso(), paquete)
    errores = [it["message"] for it in items if it["status"] == "error"]
    assert len(errores) == 1 and errores[0].startswith("Mide 22.28 m²") and "-2.0 %" in errores[0]


def test_la_categoria_es_la_del_departamento(paquete):
    """La etapa de atributos crea «Social», «Servicio» y «Privado»; cada zona lleva la de su departamento."""
    falso = ArchicadFalso()
    _importar(falso, paquete)
    categorias = {h["attributeId"]["guid"]: h["name"] for h in falso.attrs["ZoneCategory"]}
    por_nombre = {z["datos"]["name"]: categorias[z["datos"]["categoryAttributeId"]["guid"]] for z in falso.muros.zonas.values()}
    assert por_nombre["Estar"] == "Social" and por_nombre["Cocina"] == "Servicio" and por_nombre["Dormitorio"] == "Privado"


def test_reimportar_no_duplica_y_un_cambio_recrea(paquete):
    falso = ArchicadFalso()
    _importar(falso, paquete)
    antes = set(falso.muros.zonas)
    _prep, items = _importar(falso, paquete)
    assert set(falso.muros.zonas) == antes and {it["status"] for it in items} == {"unchanged"}
    _editar(paquete, lambda doc: doc["elements"]["rooms"][0].update(name="Salón"))
    _prep, items = _importar(falso, paquete)
    assert [it["status"] for it in items].count("updated") == 1
    assert len(falso.muros.zonas) == 6 and any(z["datos"]["name"] == "Salón" for z in falso.muros.zonas.values())


def test_sin_favorito_se_avisa(caso_patron):
    plan = zonas.planificar(caso_patron.model, cargar_configuracion(), [])
    assert all(z.favorito is None for z in plan.zonas)
    assert any("No encuentro el favorito de zona" in a for a in plan.avisos)


def test_la_preparacion_lo_describe(paquete):
    prep = importacion.preparar(ArchicadFalso(), paquete)
    seccion = next(s for s in prep.secciones if s.titulo == ETIQUETA)
    assert seccion.lineas == ["Crear 6 zonas"]
    assert "6 habitaciones" in prep.resumen_manifiesto["Contenido"]
