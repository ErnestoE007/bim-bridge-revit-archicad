"""Validación de cada llamada a Tapir contra su esquema, antes de enviarla.

Los esquemas salen de `generado/tapir_esquemas.json`, creado por
`tools/generar_validadores.py` desde las definiciones de la versión de Tapir instalada.
"""
from __future__ import annotations

import difflib
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from . import _compilado, _jsonschema
from .errores import ComandoDesconocido, PayloadInvalido, Problema

RUTA_ESQUEMAS = Path(__file__).with_name("generado") / "tapir_esquemas.json"


def _corregir(defs: dict) -> None:
    """Donde el esquema publicado de Tapir no dice lo que Tapir devuelve de verdad (medido en su Archicad)."""
    # P16d (Tapir 1.7.1): GetViewSettings devuelve renovationFilterGuid como {"guid": "…"}, no como texto.
    ajustes = defs.get("ViewSettings", {}).get("properties", {})
    if "renovationFilterGuid" in ajustes:
        ajustes["renovationFilterGuid"] = {"anyOf": [
            {"$ref": "#/$defs/Guid"},
            {"type": "object", "properties": {"guid": {"$ref": "#/$defs/Guid"}}, "required": ["guid"]},
        ]}


class ValidadorTapir:
    def __init__(self, ruta: Path = RUTA_ESQUEMAS):
        if not ruta.exists():
            raise FileNotFoundError(
                f"No existe {ruta}. Ejecuta: python archicad/tools/generar_validadores.py"
            )
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        self.version_maxima: str = datos["versionTapirMaxima"]
        self._defs: dict = datos["definiciones"]
        _corregir(self._defs)
        self._comandos: dict = datos["comandos"]
        self._cache: dict[tuple[str, str], Draft202012Validator | None] = {}
        self._rapidos: dict[tuple[str, str], _compilado.Prueba | None] = {}

    @property
    def comandos(self) -> list[str]:
        return sorted(self._comandos)

    def version_de(self, comando: str) -> str:
        return self._info(comando)["version"]

    def _info(self, comando: str) -> dict:
        try:
            return self._comandos[comando]
        except KeyError:
            raise ComandoDesconocido(comando, difflib.get_close_matches(comando, self._comandos, n=3)) from None

    def _validador(self, comando: str, lado: str) -> Draft202012Validator | None:
        clave = (comando, lado)
        if clave not in self._cache:
            esquema = self._info(comando)[lado]
            if esquema is None:
                self._cache[clave] = None
            else:
                completo = dict(esquema)
                completo["$defs"] = self._defs
                self._cache[clave] = Draft202012Validator(completo)
        return self._cache[clave]

    def _cumple(self, comando: str, lado: str, dato: object) -> bool:
        """Comprobación rápida. False también cuando no se sabe: entonces decide jsonschema, que además dice qué falla."""
        clave = (comando, lado)
        if clave not in self._rapidos:
            self._rapidos[clave] = _compilado.compilar(self._info(comando)[lado], self._defs)
        prueba = self._rapidos[clave]
        return prueba is not None and prueba(dato)

    def problemas_entrada(self, comando: str, parametros: object) -> list[Problema]:
        validador = self._validador(comando, "entrada")
        if validador is None:
            if parametros in (None, {}):
                return []
            return [Problema("", f"{comando} no admite parámetros")]
        if parametros is None:
            parametros = {}
        return [] if self._cumple(comando, "entrada", parametros) else _jsonschema.problemas(validador, parametros)

    def validar_entrada(self, comando: str, parametros: object) -> None:
        """Lanza PayloadInvalido si los parámetros no cumplen el esquema de Tapir."""
        encontrados = self.problemas_entrada(comando, parametros)
        if encontrados:
            raise PayloadInvalido(comando, encontrados)

    def problemas_salida(self, comando: str, respuesta: object) -> list[Problema]:
        validador = self._validador(comando, "salida")
        if validador is None or self._cumple(comando, "salida", respuesta):
            return []
        return _jsonschema.problemas(validador, respuesta)

    def comprobar_esquemas(self) -> list[str]:
        """Comprueba que los esquemas son JSON Schema válidos; devuelve los que no lo son.

        Las definiciones comunes se comprueban una sola vez, y cada comando sin ellas.
        """
        malos = []
        try:
            Draft202012Validator.check_schema({"$defs": self._defs})
        except Exception:  # noqa: BLE001 - se informa, no se oculta
            malos.append("(definiciones comunes)")
        for nombre, info in self._comandos.items():
            for lado in ("entrada", "salida"):
                if info[lado] is None:
                    continue
                try:
                    Draft202012Validator.check_schema(info[lado])
                except Exception:  # noqa: BLE001
                    malos.append(f"{nombre}.{lado}")
        return malos


@lru_cache(maxsize=1)
def validador_por_defecto() -> ValidadorTapir:
    return ValidadorTapir()
