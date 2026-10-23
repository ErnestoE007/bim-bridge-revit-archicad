"""El guion de la Fase 2 de punta a punta contra un Archicad simulado."""
import math

import pytest

import importar_proyecto
from bimbridge_ac.validacion_tapir import ValidadorTapir


class ArchicadFalso:
    """Guarda los pisos como Archicad: SetStories es posicional y borra lo que sobra."""

    def __init__(self, *args, **kwargs):
        self.validador = ValidadorTapir()
        self.pisos = [{"index": 0, "floorId": 1, "dispOnSections": True, "level": 0.0, "name": "Planta baja 0"}]
        self.geo = {"projectLocation": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0, "north": math.pi / 2},
                    "surveyPoint": {}}
        self.campos = [{"projectInfoId": "PROJECTNAME", "projectInfoName": "Nombre del proyecto", "projectInfoValue": ""}]
        self.enviados = []

    def comprobar_requisitos(self):
        return {"archicad": {"version": 29}, "tapir": "1.7.1"}

    def tapir(self, comando, parametros=None):
        self.validador.validar_entrada(comando, parametros)
        self.enviados.append(comando)
        if comando == "GetStories":
            return {"firstStory": self.pisos[0]["index"], "lastStory": self.pisos[-1]["index"], "actStory": 0,
                    "skipNullFloor": False, "stories": [dict(p) for p in self.pisos]}
        if comando == "SetStories":
            self.pisos = [dict(s, floorId=i) for i, s in enumerate(parametros["stories"])]
            return {"success": True}
        if comando == "GetGeoLocation":
            return self.geo
        if comando == "SetGeoLocation":
            self.geo["projectLocation"].update(parametros["projectLocation"])
            return {"success": True}
        if comando == "GetProjectInfoFields":
            return {"fields": [dict(c) for c in self.campos]}
        if comando == "SetProjectInfoField":
            for campo in self.campos:
                if campo["projectInfoId"] == parametros["projectInfoId"]:
                    campo["projectInfoValue"] = parametros["projectInfoValue"]
            return {}
        if comando == "CreateProjectInfoFields":
            # Como Archicad 29 con Tapir 1.7.1: un error por campo dentro de la lista.
            return {"fields": [{"error": {"code": -2130313112, "message": "Failed to create project information field."}}
                               for _ in parametros["projectInfoFields"]]}
        return {}


@pytest.fixture
def archicad(monkeypatch):
    falso = ArchicadFalso()
    monkeypatch.setattr(importar_proyecto, "ClienteArchicad", lambda *a, **k: falso)
    return falso


def test_importa_el_caso_patron_tras_confirmar(archicad, raiz, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("builtins.input", lambda _p: "s")
    paquete = tmp_path / "caso.bimbridge"
    import shutil
    shutil.copytree(raiz / "caso_patron" / "paquete", paquete)
    assert importar_proyecto.main([str(paquete)]) == 0
    assert [p["name"] for p in archicad.pisos] == ["Sótano", "Planta baja", "Planta 1", "Planta 2"]
    assert archicad.geo["projectLocation"]["north"] == pytest.approx(math.radians(102))
    assert "CreateProjectInfoFields" in archicad.enviados
    assert (tmp_path / "report.html").exists()
    salida = capsys.readouterr().out
    assert "Los pisos coinciden" in salida
    # Lo que Archicad rechaza se avisa al final, sin detener lo demás.
    assert "No puedo comprobar" in salida


def test_sin_confirmar_no_cambia_nada(archicad, raiz, monkeypatch, tmp_path):
    monkeypatch.setattr("builtins.input", lambda _p: "n")
    import shutil
    shutil.copytree(raiz / "caso_patron" / "paquete", tmp_path / "caso.bimbridge")
    assert importar_proyecto.main([str(tmp_path / "caso.bimbridge")]) == 0
    assert not {"SetStories", "SetGeoLocation", "SetProjectInfoField"} & set(archicad.enviados)
