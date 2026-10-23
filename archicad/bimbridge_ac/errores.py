"""Errores del inyector. Ninguno se silencia: todos terminan en el informe."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Problema:
    """Un fallo concreto de validación, con la ruta JSON donde ocurre."""

    ruta: str
    mensaje: str

    def __str__(self) -> str:
        return f"{self.ruta or '(raíz)'}: {self.mensaje}"


class ErrorBimBridge(Exception):
    """Base de los errores propios."""


@dataclass
class PayloadInvalido(ErrorBimBridge):
    """El payload no cumple el esquema de Tapir: no se envía a Archicad."""

    comando: str
    problemas: list[Problema] = field(default_factory=list)

    def __str__(self) -> str:
        lineas = "\n  - ".join(str(p) for p in self.problemas)
        return f"Payload inválido para {self.comando}:\n  - {lineas}"


class ComandoDesconocido(ErrorBimBridge):
    def __init__(self, comando: str, sugerencias: list[str]):
        self.comando = comando
        self.sugerencias = sugerencias
        extra = f" ¿Quisiste decir {', '.join(sugerencias)}?" if sugerencias else ""
        super().__init__(f"Tapir no tiene el comando '{comando}'.{extra}")


@dataclass
class ContratoInvalido(ErrorBimBridge):
    """Un archivo del paquete .bimbridge no cumple el esquema v4."""

    archivo: str
    problemas: list[Problema] = field(default_factory=list)

    def __str__(self) -> str:
        lineas = "\n  - ".join(str(p) for p in self.problemas)
        return f"{self.archivo} no cumple el contrato:\n  - {lineas}"


class ErrorArchicad(ErrorBimBridge):
    """Archicad o Tapir devolvieron un error al ejecutar un comando."""

    def __init__(self, comando: str, mensaje: str, codigo: int | None = None):
        self.comando = comando
        self.codigo = codigo
        super().__init__(f"{comando} falló en Archicad" + (f" (código {codigo})" if codigo is not None else "") + f": {mensaje}")
