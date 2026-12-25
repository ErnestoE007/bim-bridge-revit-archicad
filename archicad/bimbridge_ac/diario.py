"""Diario de la importación: qué se va creando en Archicad, escrito al momento junto al estado (`<estado>.diario`).

El estado (mapping_state.json) se guarda al acabar cada etapa. Si la importación se corta a mitad de una (se cierra la
paleta, se apaga el equipo, Archicad deja de contestar), sin el diario se perdería qué elementos ya estaban creados y la
siguiente importación los repetiría. Cada lote de creación deja tres huellas, una por línea JSON:

- ``antes``: lo que ya había de ese tipo en Archicad y no es de Revit (una sola vez por comando).
- ``creando``: los UniqueId del lote que se está pidiendo.
- ``creados``: el GUID que Archicad dio a cada uno, o nada si falló.

Un «creando» sin su «creados» es el lote que estaba en marcha al cortarse: Archicad lo termina aunque ya nadie escuche.
`recuperar` busca esos elementos sin dueño y los adopta. Todo lo recuperado queda como pendiente: la siguiente
importación lo repasa entero en lugar de darlo por bueno.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from .errores import ErrorArchicad

if TYPE_CHECKING:
    from .estado_mapeo import EstadoMapeo

# Lo que GetElementsByType sabe volver a encontrar. Lo dibujado en vistas y Planos no: solo ve la ventana de delante.
TIPO_DE = {"CreateWalls": "Wall", "CreateMorphs": "Morph", "CreateDoors": "Door", "CreateWindows": "Window",
           "CreateOpenings": "Opening", "CreateSlabs": "Slab", "CreateRoofs": "Roof", "CreateColumns": "Column",
           "CreateBeams": "Beam", "CreateStairs": "Stair", "CreateZones": "Zone", "CreateObjects": "Object",
           "CreateMeshes": "Mesh"}


class SinRespuesta(ErrorArchicad):
    """Archicad no contestó: no se sabe si llegó a hacer lo que se le pidió."""


def pendiente(plan, **extra) -> dict:
    """Lo que `EstadoMapeo.registrar` necesita de un plan, dado por no terminado."""
    return {"elemento": {**plan.firma, "pendiente": True}, **extra}


class Diario:
    def __init__(self, ruta: Path, estado: EstadoMapeo):
        self.ruta = ruta
        self.estado = estado
        self.antes: dict[str, list[str]] = {}               # comando → GUID que ya estaban y no son de Revit
        self.abiertos: dict[int, dict] = {}                 # lotes pedidos sin respuesta conocida
        self._numero = 0
        self._antes_escrito: set[str] = set()

    # --- mientras se importa ---------------------------------------------------------
    def creando(self, c, comando: str, registros: list[dict]) -> int:
        if comando in TIPO_DE and comando not in self._antes_escrito:
            if comando not in self.antes:
                self.antes[comando] = sorted(_vivos(c, comando) - self._conocidos())
            self._escribir({"antes": comando, "guids": self.antes[comando]})
            self._antes_escrito.add(comando)
        self._numero += 1
        lote = {"creando": self._numero, "comando": comando, "registros": registros}
        self.abiertos[self._numero] = lote
        self._escribir(lote)
        return self._numero

    def creados(self, numero: int, guids: list[str | None]) -> None:
        self._escribir({"creados": numero, "guids": guids})
        self._cerrar(numero, guids)

    def vaciar(self) -> None:
        """El estado ya está guardado: del diario solo queda lo que sigue sin respuesta."""
        self._antes_escrito.clear()
        if not self.abiertos:
            self.ruta.unlink(missing_ok=True)
            return
        comandos = {x["comando"] for x in self.abiertos.values()} & self.antes.keys()
        lineas = [{"antes": x, "guids": self.antes[x]} for x in sorted(comandos)] + list(self.abiertos.values())
        tmp = self.ruta.with_suffix(self.ruta.suffix + ".tmp")
        tmp.write_text("".join(map(_linea, lineas)), encoding="utf-8")
        tmp.replace(self.ruta)
        self._antes_escrito |= comandos

    # --- después de un corte -----------------------------------------------------------
    def leer(self) -> None:
        """Pasa al estado lo que se creó y no llegó a guardarse."""
        if not self.ruta.exists():
            return
        for texto in self.ruta.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(texto)
            except json.JSONDecodeError:
                # La línea que se estaba escribiendo al cortarse. No se pierde nada: si era «creados», su lote sigue
                # abierto y lo busca `recuperar`; si era «creando», a Archicad aún no se le había pedido.
                continue
            if "antes" in x:
                self.antes[x["antes"]] = x["guids"]
            elif "creando" in x:
                self._numero = max(self._numero, x["creando"])
                self.abiertos[x["creando"]] = x
            else:
                self._cerrar(x["creados"], x["guids"])

    def recuperar(self, c) -> list[str]:
        """Busca los elementos del lote que se cortó y los adopta. Devuelve lo que la persona debe mirar.

        Solo lee de Archicad, y no toca el archivo: si se cierra la vista previa sin importar, no se pierde nada."""
        avisos = []
        por_comando: dict[str, list[dict]] = {}
        for lote in self.abiertos.values():
            por_comando.setdefault(lote["comando"], []).extend(lote["registros"])
        conocidos = self._conocidos()
        for comando, registros in por_comando.items():
            if comando not in TIPO_DE:
                avisos.append(_aviso(comando, len(registros)))
                continue
            sueltos = sorted(_vivos(c, comando) - conocidos - set(self.antes.get(comando, ())))
            if len(sueltos) == len(registros):
                for registro, guid in zip(registros, sueltos):
                    self._registrar(registro, guid, comando)
            elif sueltos:
                # No cuadra (alguien dibujó después del corte, o falló alguno): no se toca nada que pueda ser suyo.
                avisos.append(_aviso(comando, len(sueltos)))
        self.abiertos.clear()
        self.antes.clear()          # la próxima importación vuelve a mirar qué hay
        return avisos

    # --- por dentro --------------------------------------------------------------------
    def _cerrar(self, numero: int, guids: list[str | None]) -> None:
        lote = self.abiertos.pop(numero, None)
        if lote is None:
            return
        for registro, guid in zip(lote["registros"], guids):
            if guid:
                self._registrar(registro, guid, lote["comando"])

    def _registrar(self, registro: dict, guid: str, comando: str) -> None:
        datos = dict(registro)
        if datos.pop("es_origen", False):       # una sección recién creada, aún sin su vista: el GUID es el del corte
            datos["origen"] = guid
        self.estado.registrar(datos.pop("elemento"), guid, comando, **datos)

    def _conocidos(self) -> set[str]:
        return {e["archicadGuid"].upper() for e in self.estado.entradas.values()}

    def _escribir(self, dato: dict) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.ruta.open("a", encoding="utf-8") as f:
            f.write(_linea(dato))


def _linea(dato: dict) -> str:
    return json.dumps(dato, ensure_ascii=False, separators=(",", ":")) + "\n"


def _vivos(c, comando: str) -> set[str]:
    leidos = c.tapir("GetElementsByType", {"elementType": TIPO_DE[comando]}).get("elements", [])
    return {e["elementId"]["guid"].upper() for e in leidos}


NOMBRE = {"Wall": "muros", "Morph": "Formas", "Door": "puertas", "Window": "ventanas", "Opening": "huecos", "Slab": "losas",
          "Roof": "cubiertas", "Column": "pilares", "Beam": "vigas", "Stair": "escaleras", "Zone": "zonas",
          "Object": "objetos", "Mesh": "mallas"}


def _aviso(comando: str, cuantos: int) -> str:
    que = NOMBRE.get(TIPO_DE.get(comando, ""), "elementos dibujados en vistas o Planos")
    return (f"La importación anterior se cortó mientras se creaban {que}: puede haber {cuantos} repetidos "
            "que BIM Bridge no reconoce como suyos.")
