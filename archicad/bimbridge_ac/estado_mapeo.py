"""mapping_state.json: UniqueId de Revit → GUID de Archicad, con huella del contenido."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from . import VERSION_ESQUEMA
from .contrato import validar_documento
from .diario import Diario

# Campos que no cambian el resultado en Archicad y no deben disparar una actualización. Los parámetros los
# escribe la etapa de propiedades sin rehacer el elemento, y la opción de diseño la pone la suya (opciones.py).
CAMPOS_VOLATILES = {"elementId", "parameters", "designOptionUniqueId"}

Cambio = Literal["nuevo", "cambiado", "sin_cambios"]


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def huella(elemento: dict) -> str:
    """sha256 de la forma canónica del elemento: claves ordenadas, números redondeados a 0,1 mm."""

    def canon(x: object) -> object:
        if isinstance(x, dict):
            return {k: canon(v) for k, v in sorted(x.items()) if k not in CAMPOS_VOLATILES}
        if isinstance(x, list):
            return [canon(v) for v in x]
        if isinstance(x, float):
            return round(x, 4) + 0.0  # +0.0 convierte -0.0 en 0.0
        return x

    texto = json.dumps(canon(elemento), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@dataclass
class EstadoMapeo:
    document_unique_id: str
    archicad_project: str | None = None
    entradas: dict[str, dict] = field(default_factory=dict)
    actualizado: str = field(default_factory=_ahora)
    diario: Diario | None = None         # lo creado desde la última vez que se guardó

    # --- persistencia -------------------------------------------------------------
    @classmethod
    def cargar(cls, ruta: Path, document_unique_id: str) -> "EstadoMapeo":
        estado = cls._leer(ruta, document_unique_id)
        estado.diario = Diario(ruta.with_suffix(ruta.suffix + ".diario"), estado)
        estado.diario.leer()
        return estado

    @classmethod
    def _leer(cls, ruta: Path, document_unique_id: str) -> "EstadoMapeo":
        if not ruta.exists():
            return cls(document_unique_id)
        doc = json.loads(ruta.read_text(encoding="utf-8"))
        validar_documento("mapping_state.schema.json", doc, str(ruta))
        if doc["documentUniqueId"] != document_unique_id:
            raise ValueError(
                f"{ruta} pertenece a otro proyecto de Revit ({doc['documentUniqueId']}), no a {document_unique_id}"
            )
        return cls(doc["documentUniqueId"], doc.get("archicadProject"), doc["entries"], doc["updatedAt"])

    def a_dict(self) -> dict:
        return {
            "schemaVersion": VERSION_ESQUEMA,
            "documentUniqueId": self.document_unique_id,
            "archicadProject": self.archicad_project,
            "updatedAt": self.actualizado,
            "entries": self.entradas,
        }

    def guardar(self, ruta: Path) -> None:
        self.actualizado = _ahora()
        doc = self.a_dict()
        validar_documento("mapping_state.schema.json", doc, str(ruta))
        tmp = ruta.with_suffix(ruta.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ruta)  # escritura atómica: un corte no deja el archivo a medias
        if self.diario is not None:
            self.diario.vaciar()

    # --- consultas ------------------------------------------------------------------
    def guid_de(self, unique_id: str) -> str | None:
        e = self.entradas.get(unique_id)
        return e["archicadGuid"] if e else None

    def clasificar(self, elemento: dict) -> Cambio:
        e = self.entradas.get(elemento["uniqueId"])
        if e is None:
            return "nuevo"
        return "sin_cambios" if e["contentHash"] == huella(elemento) else "cambiado"

    def eliminados(self, unique_ids_actuales: set[str], tipo: str = "element") -> list[str]:
        """UniqueId que estaban en la importación anterior y ya no vienen de Revit."""
        return sorted(u for u, e in self.entradas.items() if e["kind"] == tipo and u not in unique_ids_actuales)

    def registrar(self, elemento: dict, archicad_guid: str, comando: str, tipo: str = "element",
                  origen: str | None = None, lugar: str | None = None) -> None:
        """`origen`: en las vistas, la sección o la hoja de trabajo de la que sale el clon del Mapa de Vistas.
        `lugar`: en las anotaciones, dónde se dibujó («piso:0» o «db:<GUID>»), para poder borrarla allí."""
        self.entradas[elemento["uniqueId"]] = {
            "archicadGuid": archicad_guid,
            "kind": tipo,
            "category": elemento.get("category", ""),
            "route": elemento.get("route", "N"),
            "command": comando,
            "contentHash": huella(elemento),
            "importedAt": _ahora(),
        }
        if origen:
            self.entradas[elemento["uniqueId"]]["sourceGuid"] = origen
        if lugar:
            self.entradas[elemento["uniqueId"]]["place"] = lugar

    def olvidar(self, unique_id: str) -> None:
        self.entradas.pop(unique_id, None)
