"""Comprobación rápida de JSON Schema: responde solo «cumple» o «no cumple».

`jsonschema` recorre el esquema entero por cada dato y, con un modelo de 20 000 elementos, validar cada llamada costaba
más que el propio trabajo (minutos). Aquí el esquema se convierte una vez en funciones de Python. Si el dato cumple, no
hace falta más; si no cumple, `jsonschema` explica por qué. Solo entiende las palabras clave que usan los esquemas de
Tapir y los de schema/v4: ante cualquier otra, `compilar` devuelve None y se usa `jsonschema`.
"""
from __future__ import annotations

import re
from typing import Callable

Prueba = Callable[[object], bool]

# No restringen nada por sí solas (then y else las lee «if»).
ANOTACIONES = {"description", "title", "default", "examples", "$comment", "$defs", "$schema", "$id", "deprecated", "then", "else"}


class _NoSoportado(Exception):
    pass


def _numero(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


TIPOS: dict[str, Prueba] = {
    "object": lambda x: isinstance(x, dict),
    "array": lambda x: isinstance(x, list),
    "string": lambda x: isinstance(x, str),
    "boolean": lambda x: isinstance(x, bool),
    "null": lambda x: x is None,
    "number": _numero,
    "integer": lambda x: (isinstance(x, int) and not isinstance(x, bool)) or (isinstance(x, float) and x.is_integer()),
}


def _escalar(v: object) -> Prueba:
    """Igualdad como la de jsonschema: 1 y 1.0 son iguales, pero True no es 1."""
    if isinstance(v, (dict, list)):
        raise _NoSoportado("enum o const con listas u objetos")
    return lambda x: isinstance(x, bool) == isinstance(v, bool) and x == v


def compilar(esquema: dict, defs: dict | None = None, documentos: dict[str, dict] | None = None,
             formatos: dict[str, Prueba] | None = None) -> Prueba | None:
    """Función que dice si un dato cumple `esquema`, o None si usa algo que aquí no se entiende.

    Las referencias `#/$defs/…` se buscan en `defs` (o en el propio esquema) y las de otro archivo, en `documentos`.
    Solo se comprueban los formatos de `formatos`; el resto se ignora, como en jsonschema."""
    documentos = dict(documentos or {})
    documentos[""] = {"$defs": defs} if defs is not None else esquema
    try:
        return _Compilador(documentos, formatos or {}).esquema(esquema, "")
    except _NoSoportado:
        return None


class _Compilador:
    def __init__(self, documentos: dict[str, dict], formatos: dict[str, Prueba]):
        self.documentos = documentos
        self.formatos = formatos
        self.hechas: dict[tuple[str, str], Prueba] = {}
        self.en_curso: set[tuple[str, str]] = set()

    def buscar(self, ref: str, doc: str) -> tuple[tuple[str, str], object]:
        archivo, _, resto = ref.partition("#")
        archivo = archivo or doc
        nombre = resto.removeprefix("/$defs/")
        defs = self.documentos.get(archivo, {}).get("$defs") or {}
        if nombre == resto or nombre not in defs:
            raise _NoSoportado(ref)
        return (archivo, nombre), defs[nombre]

    def propiedades_de(self, s: dict, doc: str) -> frozenset[str]:
        """Campos que nombran el esquema y los que reúne con allOf y $ref."""
        nombres = set(s.get("properties", {}))
        if "$ref" in s:
            (archivo, _), destino = self.buscar(s["$ref"], doc)
            nombres |= self.propiedades_de(destino, archivo)
        for parte in s.get("allOf", ()):
            nombres |= self.propiedades_de(parte, doc)
        return frozenset(nombres)

    def esquema(self, s: object, doc: str) -> Prueba:
        if s is True:
            return lambda _x: True
        if s is False:
            return lambda _x: False
        if not isinstance(s, dict):
            raise _NoSoportado(repr(s))
        pruebas = [p for k, v in s.items() if k not in ANOTACIONES and (p := self.palabra(k, v, s, doc)) is not None]
        if not pruebas:
            return lambda _x: True
        if len(pruebas) == 1:
            return pruebas[0]
        pruebas = tuple(pruebas)

        def todas(x: object) -> bool:
            for p in pruebas:
                if not p(x):
                    return False
            return True
        return todas

    def referencia(self, ref: str, doc: str) -> Prueba:
        clave, destino = self.buscar(ref, doc)
        if clave in self.hechas:
            return self.hechas[clave]
        if clave in self.en_curso:                  # definición que se contiene a sí misma: se resuelve al usarla
            return lambda x: self.hechas[clave](x)
        self.en_curso.add(clave)
        self.hechas[clave] = self.esquema(destino, clave[0])
        self.en_curso.discard(clave)
        return self.hechas[clave]

    def _exacta(self, s: object, doc: str) -> Prueba:
        """Para «not», «if» y «oneOf», donde un «no» en la duda no vale: sin unevaluatedProperties dentro."""
        def limpio(x: object, d: str, vistas: set) -> bool:
            if isinstance(x, list):
                return all(limpio(y, d, vistas) for y in x)
            if not isinstance(x, dict):
                return True
            if "unevaluatedProperties" in x:
                return False
            if isinstance(ref := x.get("$ref"), str):
                clave, destino = self.buscar(ref, d)
                if clave not in vistas:
                    vistas.add(clave)
                    if not limpio(destino, clave[0], vistas):
                        return False
            return all(limpio(y, d, vistas) for y in x.values())
        if not limpio(s, doc, set()):
            raise _NoSoportado("unevaluatedProperties dentro de una condición")
        return self.esquema(s, doc)

    def palabra(self, k: str, v: object, s: dict, doc: str) -> Prueba | None:
        if k == "$ref":
            return self.referencia(v, doc)
        if k == "type":
            nombres = [v] if isinstance(v, str) else v
            tipos = tuple(TIPOS[n] for n in nombres)
            return tipos[0] if len(tipos) == 1 else lambda x: any(t(x) for t in tipos)
        if k == "properties":
            campos = tuple((nombre, self.esquema(sub, doc)) for nombre, sub in v.items())

            def propiedades(x: object) -> bool:
                if isinstance(x, dict):
                    for nombre, p in campos:
                        if nombre in x and not p(x[nombre]):
                            return False
                return True
            return propiedades
        if k == "additionalProperties":
            if "patternProperties" in s:
                raise _NoSoportado(k)
            conocidas = frozenset(s.get("properties", {}))
            if v is False:
                return lambda x: not isinstance(x, dict) or x.keys() <= conocidas
            resto = self.esquema(v, doc)
            return lambda x: not isinstance(x, dict) or all(resto(y) for n, y in x.items() if n not in conocidas)
        if k == "required":
            pedidas = frozenset(v)
            return lambda x: not isinstance(x, dict) or pedidas <= x.keys()
        if k == "items":
            if "prefixItems" in s:
                raise _NoSoportado(k)
            cada = self.esquema(v, doc)
            return lambda x: not isinstance(x, list) or all(map(cada, x))
        if k == "enum":
            if all(isinstance(e, str) for e in v):
                valores = frozenset(v)
                return lambda x: isinstance(x, str) and x in valores
            iguales = tuple(_escalar(e) for e in v)
            return lambda x: any(i(x) for i in iguales)
        if k == "const":
            return _escalar(v)
        if k == "format":
            return self.formatos.get(v)
        if k == "unevaluatedProperties":
            if v is not False:
                raise _NoSoportado(k)
            # Los campos que solo nombra un if/then se dan por no conocidos: en la duda, que decida jsonschema.
            todas = self.propiedades_de(s, doc)
            return lambda x: not isinstance(x, dict) or x.keys() <= todas
        if k == "propertyNames":
            nombre_vale = self.esquema(v, doc)
            return lambda x: not isinstance(x, dict) or all(map(nombre_vale, x))
        if k == "allOf":
            partes = tuple(self.esquema(f, doc) for f in v)
            return lambda x: all(f(x) for f in partes)
        if k == "not":
            negada = self._exacta(v, doc)
            return lambda x: not negada(x)
        if k == "if":
            si = self._exacta(v, doc)
            entonces, si_no = self.esquema(s.get("then", True), doc), self.esquema(s.get("else", True), doc)
            return lambda x: entonces(x) if si(x) else si_no(x)
        if k == "oneOf":
            formas = tuple(self._exacta(f, doc) for f in v)
            return lambda x: sum(1 for f in formas if f(x)) == 1
        if k == "anyOf":
            formas = tuple(self.esquema(f, doc) for f in v)
            return lambda x: any(f(x) for f in formas)
        if k == "minItems":
            return lambda x: not isinstance(x, list) or len(x) >= v
        if k == "maxItems":
            return lambda x: not isinstance(x, list) or len(x) <= v
        if k == "minLength":
            return lambda x: not isinstance(x, str) or len(x) >= v
        if k == "pattern":
            patron = re.compile(v)
            return lambda x: not isinstance(x, str) or patron.search(x) is not None
        if k == "minimum":
            return lambda x: not _numero(x) or not x < v
        if k == "maximum":
            return lambda x: not _numero(x) or not x > v
        if k == "exclusiveMinimum":
            return lambda x: not _numero(x) or not x <= v
        raise _NoSoportado(k)
