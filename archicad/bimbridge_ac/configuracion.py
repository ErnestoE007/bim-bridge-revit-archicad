"""Lectura de la carpeta config/: cada archivo se valida contra su esquema y se usa de verdad."""
from __future__ import annotations

import fnmatch
import json
from dataclasses import dataclass
from pathlib import Path

from .contrato import validar_documento

ARCHIVOS = {
    "layers": "layers.json",
    "type_to_favorite": "type_to_favorite.json",
    "family_to_gdl": "family_to_gdl.json",
    "parameters_whitelist": "parameters_whitelist.json",
    "materials": "materials.json",
}

CARPETA_POR_DEFECTO = Path(__file__).resolve().parents[2] / "config"


@dataclass
class Configuracion:
    layers: dict
    type_to_favorite: dict
    family_to_gdl: dict
    parameters_whitelist: dict
    materials: dict

    # --- consultas que usan las fases siguientes -------------------------------
    def capa_para(self, categoria: str, nombre_tipo: str | None) -> tuple[str, bool]:
        """Devuelve (capa, es_de_respaldo). Primera regla que coincide."""
        for regla in self.layers["rules"]:
            if regla["category"] != categoria:
                continue
            patron = regla.get("typeNamePattern")
            if patron and not fnmatch.fnmatchcase(nombre_tipo or "", patron):
                continue
            return regla["layer"], False
        return self.layers["fallbackLayer"], True

    def favorito_para(self, categoria: str, nombre_tipo: str, familia: str | None = None) -> tuple[str | None, bool]:
        """Devuelve (favorito, es_por_defecto). None si no hay ni mapeo ni favorito por defecto."""
        for m in self.type_to_favorite["mappings"]:
            if m["category"] == categoria and m["typeName"] == nombre_tipo and m.get("familyName", familia) == familia:
                return m["favoriteName"], False
        defecto = self.type_to_favorite["defaults"].get(categoria)
        return defecto, defecto is not None

    def gdl_para(self, familia: str, nombre_tipo: str | None) -> dict | None:
        candidatos = [m for m in self.family_to_gdl["mappings"] if m["familyName"] == familia]
        exacto = [m for m in candidatos if m.get("typeName") == nombre_tipo]
        generico = [m for m in candidatos if "typeName" not in m]
        return (exacto or generico or [None])[0]

    def parametros_para(self, categoria: str) -> list[str]:
        w = self.parameters_whitelist
        return list(dict.fromkeys(w["common"] + w["byCategory"].get(categoria, [])))


def cargar_configuracion(carpeta: Path = CARPETA_POR_DEFECTO) -> Configuracion:
    datos = {}
    for clave, archivo in ARCHIVOS.items():
        ruta = carpeta / archivo
        if not ruta.exists():
            raise FileNotFoundError(f"Falta {ruta}. Copia el de ejemplo de config/ y ajústalo.")
        doc = json.loads(ruta.read_text(encoding="utf-8"))
        validar_documento(f"config/{archivo.replace('.json', '.schema.json')}", doc, str(ruta))
        datos[clave] = doc
    return Configuracion(**datos)
