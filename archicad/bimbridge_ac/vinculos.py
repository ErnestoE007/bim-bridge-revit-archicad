"""Fase 17 · Modelos vinculados de Revit → módulos vinculados de Archicad.

Cada vínculo llega como paquete propio dentro del anfitrión (links/<nombre>.bimbridge), con la geometría ya en
coordenadas del anfitrión. Se importa en su propio archivo de Archicad, «<proyecto> - vínculos/<vínculo>.pln», y se
coloca en el proyecto como módulo vinculado en el origen, sin giro, con todos sus pisos.

Lo que mide la prueba P22 (Archicad 29 + Tapir):
- OpenProject cambia de proyecto sin preguntar y DESCARTA lo no guardado: antes de abrir el archivo del vínculo hay
  que guardar el proyecto (SaveProject), y si no tiene archivo (sin título) o es Teamwork, los vínculos no se tocan.
- Una copia del .pln del proyecto da al vínculo los mismos pisos, capas y compuestos; se vacía (DeleteElements) la
  primera vez y luego se importa en ella el paquete del vínculo como cualquier otro.
- CreateHotlinkNodes con el .pln y AllStories, y CreateHotlinkInstances en (0, 0, 0) del piso 0 sin ajustar
  diferencias de nivel: cada elemento queda en su piso y a su cota exactos.
- El módulo nace en la capa por defecto de la herramienta (bloqueada en el Caso Patrón): se pone en su propia capa.
"""
from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import capas, vistas
from .atributos import _clave, leer_cabeceras
from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo

ETIQUETA = "Modelos vinculados"
CAPA = "Revit - Modelos vinculados"
CATEGORIA = "OST_RvtLinks"
COMANDO = "CreateHotlinkInstances"


@dataclass
class VinculoPlan:
    uid: str
    archivo: str
    paquete: Path | None
    destino: Path | None
    accion: str                     # crear | actualizar | sin_cambios | omitir
    motivo: str | None = None
    firma: dict = field(default_factory=dict)
    capas: list[str] = field(default_factory=list)   # capas donde el vínculo deja sus elementos (tras importarlo)

    @property
    def nombre(self) -> str:
        return Path(self.archivo).stem


@dataclass
class PlanVinculos:
    vinculos: list[VinculoPlan] = field(default_factory=list)

    @property
    def pendientes(self) -> list[VinculoPlan]:
        return [v for v in self.vinculos if v.accion not in ("omitir", "sin_cambios")]

    @property
    def sin_cambios(self) -> list[VinculoPlan]:
        return [v for v in self.vinculos if v.accion == "sin_cambios"]

    def describir(self) -> list[str]:
        if not self.pendientes:
            return []
        nuevos = sum(1 for v in self.pendientes if v.accion == "crear")
        lineas = [f"Importar {len(self.pendientes)} modelos vinculados, cada uno en su archivo "
                  f"({self.pendientes[0].destino.parent.name}), y colocarlos como módulo vinculado"
                  + (f" ({nuevos} nuevos)" if nuevos else "")]
        lineas.append("Tu proyecto se guarda antes y después: Archicad tiene que abrir el archivo de cada vínculo.")
        return lineas

    @property
    def avisos(self) -> list[str]:
        return [f"{v.archivo}: {v.motivo}" for v in self.vinculos if v.accion == "omitir"]


def carpeta(proyecto: Path) -> Path:
    """Dónde van los archivos de los vínculos: junto al proyecto, en «<proyecto> - vínculos»."""
    return proyecto.parent / f"{proyecto.stem} - vínculos"


def _nombre_archivo(archivo: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", Path(archivo).stem).strip() or "vinculo"


def planificar(modelo: dict, ruta_paquete: Path, proyecto: dict, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanVinculos:
    """Con `estado` y `vivos`: un vínculo cuyo paquete no cambió y cuyo módulo sigue colocado no se vuelve a abrir
    (Fase 18)."""
    plan = PlanVinculos()
    ruta_proyecto = Path(proyecto["projectPath"]) if proyecto.get("projectPath") else None
    usados: set[str] = set()
    for l in modelo.get("links") or []:
        firma = {"uniqueId": l["uniqueId"], "category": CATEGORIA, "fileName": l["fileName"], "transform": l["transform"]}
        v = VinculoPlan(l["uniqueId"], l["fileName"], None, None, "omitir", firma=firma)
        plan.vinculos.append(v)
        if not l.get("bimbridgeFile"):
            v.motivo = "Revit no exportó su paquete (vínculo no cargado)."
            continue
        v.paquete = ruta_paquete / l["bimbridgeFile"]
        if not v.paquete.exists():
            v.motivo = f"Falta su paquete ({l['bimbridgeFile']}): exporta de nuevo desde Revit."
            continue
        if proyecto.get("isTeamwork"):
            v.motivo = "Los proyectos Teamwork no pueden abrir otro archivo desde BIM Bridge: colócalo a mano."
            continue
        if proyecto.get("isUntitled") or ruta_proyecto is None:
            v.motivo = "Guarda tu proyecto de Archicad con un nombre e importa otra vez: el vínculo va junto a él."
            continue
        base = _nombre_archivo(l["fileName"])
        nombre, i = base, 2
        while nombre.casefold() in usados:
            nombre, i = f"{base} ({i})", i + 1
        usados.add(nombre.casefold())
        v.destino = carpeta(ruta_proyecto) / f"{nombre}.pln"
        v.accion = "actualizar" if v.destino.exists() else "crear"
        modelo_vinculo = v.paquete / "model.json"
        if modelo_vinculo.exists():
            v.firma["paquete"] = hashlib.sha256(modelo_vinculo.read_bytes()).hexdigest()
        guid = estado.guid_de(v.uid) if estado else None
        if (v.accion == "actualizar" and guid and guid.upper() in {g.upper() for g in (vivos or set())}
                and estado.clasificar(v.firma) == "sin_cambios"):
            v.accion = "sin_cambios"
    return plan


@dataclass
class Resultado:
    plan: VinculoPlan
    guid: str | None = None
    texto: str = ""
    errores: list[str] = field(default_factory=list)
    accion: str = ""                # importado | colocado | sin_cambios


def _ok(c, comando: str, parametros: dict | None = None) -> None:
    r = c.tapir(comando, parametros)
    if isinstance(r, dict) and r.get("success") is False:
        raise ErrorBimBridge(f"{comando} no se pudo hacer: {r.get('error', {}).get('message', r)}")


def _vaciar(c) -> None:
    """La copia recién hecha trae los elementos del proyecto: se borran todos (las capas y pisos se quedan)."""
    todos = c.tapir("GetAllElements").get("elements", [])
    if todos:
        with capas.accesibles(c):
            c.tapir("DeleteElements", {"elements": todos})


def _indice_capa(c) -> int:
    cab = leer_cabeceras(c, ("Layer",))["Layer"]
    indices = {_clave(h["name"]): int(h["index"]) for h in cab}
    if _clave(CAPA) not in indices:
        c.tapir("CreateLayers", {"layerDataArray": [{"name": CAPA}]})
        cab = leer_cabeceras(c, ("Layer",))["Layer"]
        indices = {_clave(h["name"]): int(h["index"]) for h in cab}
    return indices[_clave(CAPA)]


def leer_vivos(c) -> set[str]:
    return {e["elementId"]["guid"].upper() for e in c.tapir("GetElementsByType", {"elementType": "Hotlink"}).get("elements", [])}


def aplicar(c, plan: PlanVinculos, estado: EstadoMapeo | None,
            importar_vinculo: Callable[[object, VinculoPlan], str]) -> list[Resultado]:
    """Importa cada vínculo en su archivo y lo coloca en el proyecto. `importar_vinculo(c, v)` importa el paquete del
    vínculo en el proyecto que esté abierto y devuelve un resumen (o lanza ErrorBimBridge)."""
    resultados = [Resultado(v) for v in plan.pendientes]
    if not resultados:
        return resultados
    anfitrion = c.tapir("GetProjectInfo")["projectPath"]
    _ok(c, "SaveProject")       # OpenProject descarta lo no guardado
    for r in resultados:
        v = r.plan
        try:
            if v.accion == "crear":
                v.destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(anfitrion, v.destino)
            _ok(c, "OpenProject", {"projectFilePath": str(v.destino)})
            if v.accion == "crear":
                _vaciar(c)
            r.texto = importar_vinculo(c, v)
            _ok(c, "SaveProject")
            r.accion = "importado"
        except (ErrorBimBridge, OSError) as exc:
            r.errores.append(f"No se pudo importar en {v.destino}: {exc}")
        finally:
            _ok(c, "OpenProject", {"projectFilePath": anfitrion})
    hechos = [r for r in resultados if not r.errores]
    if hechos:
        _colocar(c, hechos, estado)
        _ok(c, "SaveProject")
    return resultados


def mostrar_capas(c, nombres: list[str]) -> list[str]:
    """Las capas del vínculo que la combinación de capas del anfitrión tiene ocultas se muestran: si no, el módulo
    llega sin vigas ni cimentaciones (Casa Larrea, 15-nov-2026: «Estructura - Vigas» y «- Cimentación» ocultas en
    «03 Arquitectura 100»). Devuelve las que se mostraron."""
    if not nombres:
        return []
    buscadas = {_clave(n) for n in nombres}
    cabeceras = [h for h in c.tapir("GetAttributesByType", {"attributeType": "Layer"})["attributes"]
                 if _clave(h["name"]) in buscadas]
    if not cabeceras:
        return []
    leidas = c.tapir("GetLayers", {"attributeIds": [{"attributeId": h["attributeId"]} for h in cabeceras]})["layers"]
    ocultas = [x for x in leidas if "error" not in x and x.get("isHidden")]
    if ocultas:
        c.tapir("CreateLayers", {"overwriteExisting": True, "layerDataArray": [
            capas._datos(x, False, bool(x.get("isLocked"))) for x in ocultas]})
    return [x["name"] for x in ocultas]


def _colocar(c, resultados: list[Resultado], estado: EstadoMapeo | None) -> None:
    vistas.abrir_planta(c)
    vivos = leer_vivos(c)
    with capas.accesibles(c):
        capa = _indice_capa(c)
        nodos = c.tapir("CreateHotlinkNodes", {"hotlinkNodes": [
            {"sourceLocation": str(r.plan.destino), "name": r.plan.destino.name, "storyRangeType": "AllStories"}
            for r in resultados]})["hotlinkNodes"]
        actualizar, nuevos = [], []
        for r, n in zip(resultados, nodos):
            if "error" in n:
                r.errores.append(f"CreateHotlinkNodes: {n['error'].get('message', n['error'])}")
                continue
            previo = estado.guid_de(r.plan.uid) if estado else None
            if previo and previo.upper() in vivos:
                r.guid, r.accion = previo, "sin_cambios"
                actualizar.append(n["hotlinkNodeId"])
            else:
                nuevos.append((r, n["hotlinkNodeId"]))
        if actualizar:
            # El módulo ya colocado se relee de su archivo, recién importado.
            c.tapir("UpdateHotlinks", {"hotlinkNodes": [{"hotlinkNodeId": n} for n in actualizar]})
        if nuevos:
            creados = c.tapir(COMANDO, {"hotlinkInstances": [
                {"hotlinkNodeId": n, "origin": {"x": 0.0, "y": 0.0, "z": 0.0}, "floorIndex": 0,
                 "adjustLevelDiffs": False, "skipNested": True, "layerIndex": capa} for _r, n in nuevos]})["elements"]
            for (r, _n), e in zip(nuevos, creados):
                if "elementId" not in e:
                    r.errores.append(f"{COMANDO}: {e.get('error', {}).get('message', e)}")
                    continue
                r.guid, r.accion = e["elementId"]["guid"], "colocado"
    mostrar_capas(c, sorted({n for r in resultados if r.guid and not r.errores for n in r.plan.capas}))
    if estado is not None:
        for r in resultados:
            if r.guid and not r.errores:
                estado.registrar(r.plan.firma, r.guid, COMANDO)
