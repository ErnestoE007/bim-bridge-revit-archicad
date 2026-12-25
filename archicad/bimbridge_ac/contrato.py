"""Validación del paquete .bimbridge contra el contrato v4 (carpeta schema/v4).

Dos niveles:
1. Esquema JSON de cada archivo (manifest, model, views, sheets, schedules/*.json).
2. Integridad de referencias: UniqueId únicos y cada referencia apunta a algo que existe.
"""
from __future__ import annotations

import json
import os
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PurePosixPath

from datetime import datetime

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from . import VERSION_ESQUEMA, _compilado, _jsonschema
from .errores import ContratoInvalido, Problema


def _carpeta_esquemas() -> Path:
    if "BIMBRIDGE_SCHEMA_DIR" in os.environ:
        return Path(os.environ["BIMBRIDGE_SCHEMA_DIR"])
    return Path(__file__).resolve().parents[2] / "schema" / "v4"


CARPETA_ESQUEMAS = _carpeta_esquemas()

# Archivo del paquete → esquema que le corresponde.
ESQUEMA_DE = {
    "manifest.json": "manifest.schema.json",
    "model.json": "model.schema.json",
    "views.json": "views.schema.json",
    "sheets.json": "sheets.schema.json",
}


# Comprobador de formatos sin dependencias externas (jsonschema necesita paquetes extra para date-time).
FORMATOS = FormatChecker(formats=())


@FORMATOS.checks("date-time", raises=ValueError)
def _es_fecha_hora(valor: object) -> bool:
    if not isinstance(valor, str):
        return True
    if "T" not in valor or (not valor.endswith("Z") and "+" not in valor[10:] and "-" not in valor[10:]):
        raise ValueError("se esperaba fecha y hora ISO 8601 con zona, p. ej. 2026-10-15T12:00:00+00:00")
    datetime.fromisoformat(valor.replace("Z", "+00:00"))
    return True


@lru_cache(maxsize=1)
def _registro() -> tuple[Registry, dict[str, dict]]:
    esquemas: dict[str, dict] = {}
    recursos = []
    for ruta in sorted(CARPETA_ESQUEMAS.rglob("*.schema.json")):
        esquema = json.loads(ruta.read_text(encoding="utf-8"))
        nombre = ruta.relative_to(CARPETA_ESQUEMAS).as_posix()
        esquemas[nombre] = esquema
        recursos.append((esquema["$id"], Resource.from_contents(esquema)))
    return Registry().with_resources(recursos), esquemas


def validador_de(nombre_esquema: str) -> Draft202012Validator:
    registro, esquemas = _registro()
    if nombre_esquema not in esquemas:
        raise KeyError(f"No existe el esquema {nombre_esquema} en {CARPETA_ESQUEMAS}")
    return Draft202012Validator(esquemas[nombre_esquema], registry=registro, format_checker=FORMATOS)


def _es_fecha_hora_valida(valor: object) -> bool:
    try:
        return _es_fecha_hora(valor)
    except ValueError:
        return False


@lru_cache(maxsize=None)
def _rapido(nombre_esquema: str) -> _compilado.Prueba | None:
    _, esquemas = _registro()
    esquema = esquemas.get(nombre_esquema)
    return None if esquema is None else _compilado.compilar(esquema, documentos=esquemas,
                                                            formatos={"date-time": _es_fecha_hora_valida})


def problemas_de(nombre_esquema: str, documento: object) -> list[Problema]:
    rapido = _rapido(nombre_esquema)
    if rapido is not None and rapido(documento):
        return []
    return _jsonschema.problemas(validador_de(nombre_esquema), documento)


def validar_documento(nombre_esquema: str, documento: object, archivo: str) -> None:
    encontrados = problemas_de(nombre_esquema, documento)
    if encontrados:
        raise ContratoInvalido(archivo, encontrados)


# --- lectura del paquete --------------------------------------------------------

@dataclass
class Paquete:
    """Contenido JSON de un .bimbridge, leído de un zip o de una carpeta."""

    origen: str
    archivos: dict[str, object] = field(default_factory=dict)

    @property
    def manifest(self) -> dict:
        return self.archivos["manifest.json"]  # type: ignore[return-value]

    @property
    def model(self) -> dict:
        return self.archivos["model.json"]  # type: ignore[return-value]


CARPETA_VINCULOS = "links"


def leer_paquete(ruta: Path) -> Paquete:
    paquete = Paquete(str(ruta))
    if ruta.is_dir():
        for f in ruta.rglob("*.json"):
            rel = f.relative_to(ruta).as_posix()
            if rel.startswith(CARPETA_VINCULOS + "/"):
                continue        # los paquetes de los modelos vinculados se leen aparte (vinculos.py)
            paquete.archivos[rel] = json.loads(f.read_text(encoding="utf-8"))
    else:
        with zipfile.ZipFile(ruta) as z:
            for nombre in z.namelist():
                if nombre.endswith(".json"):
                    paquete.archivos[nombre] = json.loads(z.read(nombre).decode("utf-8"))
    return paquete


def carpeta_de_archivos(ruta: Path) -> Path:
    """Carpeta con los archivos que no son JSON del paquete (las imágenes de textures/). De un zip se sacan a una
    carpeta temporal."""
    if ruta.is_dir():
        return ruta
    import tempfile
    destino = Path(tempfile.mkdtemp(prefix="bimbridge_"))
    with zipfile.ZipFile(ruta) as z:
        for nombre in z.namelist():
            if nombre.startswith("textures/") and not nombre.endswith("/"):
                z.extract(nombre, destino)
    return destino


def esquema_para(ruta_en_paquete: str) -> str | None:
    if ruta_en_paquete in ESQUEMA_DE:
        return ESQUEMA_DE[ruta_en_paquete]
    p = PurePosixPath(ruta_en_paquete)
    if p.parts[:1] == ("schedules",) and p.suffix == ".json":
        return "schedule.schema.json"
    return None


# --- integridad de referencias -------------------------------------------------

CAMPOS_REFERENCIA = {
    "typeUniqueId", "levelUniqueId", "topLevelUniqueId", "hostUniqueId", "stackedParentUniqueId",
    "designOptionUniqueId", "groupUniqueId", "materialUniqueId", "upperLimitUniqueId",
    "subdivisionOfUniqueId", "hostWallUniqueId", "viewUniqueId", "scheduleUniqueId",
    "taggedUniqueId", "parentRoomUniqueId",
}
LISTAS_REFERENCIA = {"memberUniqueIds", "referenceUniqueIds"}


def _recorrer(nodo: object, ruta: str):
    if isinstance(nodo, dict):
        yield ruta, nodo
        for k, v in nodo.items():
            yield from _recorrer(v, f"{ruta}.{k}" if ruta else k)
    elif isinstance(nodo, list):
        for i, v in enumerate(nodo):
            yield from _recorrer(v, f"{ruta}[{i}]")


def verificar_referencias(paquete: Paquete) -> list[Problema]:
    definidos: dict[str, str] = {}
    problemas: list[Problema] = []
    for archivo, doc in paquete.archivos.items():
        for ruta, nodo in _recorrer(doc, ""):
            uid = nodo.get("uniqueId")
            if isinstance(uid, str):
                donde = f"{archivo}:{ruta}"
                if uid in definidos:
                    problemas.append(Problema(donde, f"UniqueId repetido {uid} (ya está en {definidos[uid]})"))
                else:
                    definidos[uid] = donde

    for archivo, doc in paquete.archivos.items():
        for ruta, nodo in _recorrer(doc, ""):
            if ".annotations[" in ruta:
                # Una etiqueta puede señalar algo que no se exporta (un elemento vinculado, una categoría sin
                # traducción): la importación la deja suelta y lo avisa, el paquete sigue siendo válido.
                continue
            if archivo == "sheets.json":
                # Una hoja puede llevar vistas o tablas que no se exportaron (las tablas aún no se exportan): la
                # etapa de planos lo avisa en cada una, el paquete sigue siendo válido.
                continue
            for campo, valor in nodo.items():
                valores = []
                if campo in CAMPOS_REFERENCIA and isinstance(valor, str):
                    valores = [valor]
                elif campo in LISTAS_REFERENCIA and isinstance(valor, list):
                    valores = [v for v in valor if isinstance(v, str)]
                for v in valores:
                    if v not in definidos:
                        problemas.append(Problema(f"{archivo}:{ruta}.{campo}", f"apunta a {v}, que no está en el paquete"))

    # Formas (ruta G) necesitan su geometría.
    modelo = paquete.archivos.get("model.json")
    if isinstance(modelo, dict):
        geometrias = modelo.get("geometries", {})
        for ruta, nodo in _recorrer(modelo, ""):
            clave = nodo.get("geometryKey")
            if isinstance(clave, str) and clave not in geometrias:
                problemas.append(Problema(f"model.json:{ruta}.geometryKey", f"no existe la geometría '{clave}'"))
        for clave, malla in geometrias.items():
            n = len(malla.get("vertices", []))
            for i, cara in enumerate(malla.get("faces", [])):
                if any(idx >= n for idx in cara):
                    problemas.append(Problema(f"model.json:geometries.{clave}.faces[{i}]", f"índice de vértice fuera de rango (hay {n})"))
                    break
    return problemas


# --- validación completa -------------------------------------------------------

@dataclass
class ResultadoValidacion:
    problemas_por_archivo: dict[str, list[Problema]] = field(default_factory=dict)

    @property
    def es_valido(self) -> bool:
        return not any(self.problemas_por_archivo.values())

    def lanzar_si_invalido(self) -> None:
        for archivo, problemas in self.problemas_por_archivo.items():
            if problemas:
                raise ContratoInvalido(archivo, problemas)


def validar_paquete(paquete: Paquete) -> ResultadoValidacion:
    resultado = ResultadoValidacion()
    for obligatorio in ("manifest.json", "model.json"):
        if obligatorio not in paquete.archivos:
            resultado.problemas_por_archivo[obligatorio] = [Problema("", "falta en el paquete")]
    if not resultado.es_valido:
        return resultado

    mayor = str(paquete.manifest.get("schemaVersion", "")).split(".")[0]
    if mayor != VERSION_ESQUEMA.split(".")[0]:
        resultado.problemas_por_archivo["manifest.json"] = [
            Problema("schemaVersion", f"el paquete es v{paquete.manifest.get('schemaVersion')}; este inyector lee v{VERSION_ESQUEMA}")
        ]
        return resultado

    for archivo, doc in paquete.archivos.items():
        esquema = esquema_para(archivo)
        if esquema is None:
            continue
        resultado.problemas_por_archivo[archivo] = problemas_de(esquema, doc)

    if resultado.es_valido:
        resultado.problemas_por_archivo["(referencias)"] = verificar_referencias(paquete)
    return resultado
