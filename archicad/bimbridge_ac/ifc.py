"""Fase 17 · Vía IFC: muros cortina y barandillas que Revit exporta en ifc/elementos.ifc se fusionan en el proyecto.

Lo que mide la prueba P23 (Archicad 29 + Tapir):
- IFCFileOperation «merge» crea un Objeto por elemento IFC (el muro cortina con sus paneles y montantes dentro), en
  su piso y en capas nuevas que inventa el traductor: se mueven a la capa de BIM Bridge para su categoría.
- GetIFCIdsOfElements da el GlobalId de origen (externalIFCId). Para el muro cortina no es el suyo sino el de un
  panel (IfcRelAggregates en el IFC): se sube por esa relación hasta el elemento que exportó Revit.
- Con la base de coordenadas por defecto el IFC llegaba girado y desplazado; Revit lo exporta ahora con la base que
  coincide con el origen elegido (ExportadorIfc.BaseIfc).
- Volver a fusionar crea otro elemento: al reimportar se borra antes lo fusionado la vez anterior.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo

ETIQUETA = "Elementos por IFC"
LISTA = "ifc"
COMANDO = "IFCFileOperation"
PARTE = "#ifc-"                 # uid#ifc-2, uid#ifc-3…: las piezas de más que Archicad saque de un mismo elemento

_ENTIDAD = re.compile(r"^#(\d+)\s*=\s*(IFC\w+)\s*\(\s*'([0-9A-Za-z_$]{22})'", re.MULTILINE)
_AGREGA = re.compile(r"=\s*IFCREL(?:AGGREGATES|NESTS)\s*\([^#]*#\d+\s*,[^,]*,[^,]*,\s*#(\d+)\s*,\s*\(([^)]*)\)")


@dataclass
class ElementoIfcPlan:
    elemento: dict
    capa: str
    previos: list[str] = field(default_factory=list)      # GUID de lo fusionado (o la Forma) de la vez anterior
    huella_ifc: str = ""                                  # del contenido del IFC (sin fechas): si no cambia, no se fusiona
    accion: str = "crear"                                 # crear | actualizar | sin_cambios

    @property
    def firma(self) -> dict:
        return {**self.elemento, "ifcData": self.huella_ifc}

    @property
    def uid(self) -> str:
        return self.elemento["uniqueId"]

    @property
    def nombre(self) -> str:
        return f"{self.elemento.get('typeName') or self.elemento['category']}"


@dataclass
class PlanIfc:
    archivo: Path | None = None
    elementos: list[ElementoIfcPlan] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def hay_cambios(self) -> bool:
        return bool(self.archivo and any(e.accion != "sin_cambios" for e in self.elementos))

    def describir(self) -> list[str]:
        if not self.hay_cambios:
            return []
        lineas = [f"Fusionar {len(self.elementos)} elementos desde el IFC de Revit ({self.archivo.name}): "
                  "muros cortina y barandillas como objetos IFC"]
        previos = sum(1 for e in self.elementos if e.previos)
        if previos:
            lineas.append(f"{previos} ya estaban: se borran y se fusionan de nuevo")
        return lineas


def _partes(estado: EstadoMapeo, uid: str) -> list[str]:
    return sorted(k for k in estado.entradas if k.startswith(uid + PARTE))


def huella_archivo(texto: str) -> str:
    """Huella de lo que dice el IFC, sin la cabecera ni el historial de propietario (llevan la fecha de exportación)."""
    datos = texto[texto.find("DATA;"):] if "DATA;" in texto else texto
    lineas = [l for l in datos.splitlines() if "IFCOWNERHISTORY" not in l]
    return hashlib.sha256("\n".join(lineas).encode("utf-8")).hexdigest()


def planificar(modelo: dict, ruta_paquete: Path, config: Configuracion, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanIfc:
    elementos = (modelo.get("elements") or {}).get(LISTA) or []
    plan = PlanIfc()
    if not elementos:
        return plan
    archivo = ruta_paquete / modelo["ifcFile"] if modelo.get("ifcFile") else None
    if archivo is None or not archivo.exists():
        plan.avisos.append("Revit no pudo exportar el IFC de muros cortina y barandillas: "
                           "exporta de nuevo o desmarca «por IFC» en el paso 3.")
        return plan
    plan.archivo = archivo
    huella = huella_archivo(archivo.read_text(encoding="utf-8", errors="replace"))
    vivos = {g.upper() for g in (vivos or set())}
    for e in elementos:
        capa, _ = config.capa_para(e["category"], e.get("typeName"))
        p = ElementoIfcPlan(e, capa, huella_ifc=huella)
        if estado is not None:
            guids = [estado.guid_de(e["uniqueId"])] + [estado.guid_de(k) for k in _partes(estado, e["uniqueId"])]
            p.previos = [g for g in guids if g and g.upper() in vivos]
            entrada = estado.entradas.get(e["uniqueId"])
            if p.previos and len(p.previos) == len([g for g in guids if g]) and entrada \
                    and entrada["command"] == COMANDO and estado.clasificar(p.firma) == "sin_cambios":
                p.accion = "sin_cambios"
            elif p.previos:
                p.accion = "actualizar"
        plan.elementos.append(p)
    if plan.hay_cambios:
        # El IFC se fusiona entero: si algo cambió, todo lo de antes se borra y se fusiona de nuevo.
        for p in plan.elementos:
            if p.accion == "sin_cambios":
                p.accion = "actualizar"
    return plan


def padres(texto_ifc: str) -> dict[str, str]:
    """GlobalId de cada pieza → GlobalId del elemento que la agrupa (IfcRelAggregates / IfcRelNests)."""
    guid = {m.group(1): m.group(3) for m in _ENTIDAD.finditer(texto_ifc)}
    resultado = {}
    for m in _AGREGA.finditer(texto_ifc):
        padre = guid.get(m.group(1))
        for hijo in re.findall(r"#(\d+)", m.group(2)):
            if padre and hijo in guid:
                resultado[guid[hijo]] = padre
    return resultado


def de_quien(ifc_id: str | None, buscados: set[str], arbol: dict[str, str]) -> str | None:
    """Sube por las piezas hasta un GlobalId exportado por Revit."""
    vistos = set()
    while ifc_id and ifc_id not in vistos:
        if ifc_id in buscados:
            return ifc_id
        vistos.add(ifc_id)
        ifc_id = arbol.get(ifc_id)
    return None


@dataclass
class Resultado:
    plan: ElementoIfcPlan
    guids: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def guid(self) -> str | None:
        return self.guids[0] if self.guids else None


def _todos(c) -> set[str]:
    return {e["elementId"]["guid"].upper() for e in c.tapir("GetAllElements").get("elements", [])}


def leer_vivos(c) -> set[str]:
    """Lo fusionado son Objetos y lo de antes pudo ser una Forma: se mira todo lo que hay."""
    return _todos(c)


def aplicar(c, plan: PlanIfc) -> tuple[list[Resultado], list[str]]:
    """Borra lo de la vez anterior, fusiona el IFC y reparte lo nuevo entre los elementos de Revit.
    Devuelve los resultados y los avisos generales (piezas que no se sabe de quién son)."""
    resultados = [Resultado(p) for p in plan.elementos]
    if not plan.hay_cambios:
        for r in resultados:
            r.guids = list(r.plan.previos)
        return resultados, []
    viejos = [g for p in plan.elementos for g in p.previos]
    if viejos:
        c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in viejos]})
    antes = _todos(c)
    r = c.tapir(COMANDO, {"method": "merge", "ifcFilePath": str(plan.archivo)})
    if isinstance(r, dict) and r.get("success") is False:
        raise ErrorBimBridge(f"Archicad no pudo fusionar el IFC: {r.get('error', {}).get('message', r)}")
    nuevos = [g for g in (e["elementId"]["guid"] for e in c.tapir("GetAllElements").get("elements", []))
              if g.upper() not in antes]
    if not nuevos:
        for res in resultados:
            res.errores.append("Archicad fusionó el IFC pero no creó ningún elemento.")
        return resultados, []

    arbol = padres(plan.archivo.read_text(encoding="utf-8", errors="replace"))
    por_guid_ifc = {p.elemento["ifcGuid"]: res for p, res in zip(plan.elementos, resultados)}
    ids = c.tapir("GetIFCIdsOfElements", {"elements": [{"elementId": {"guid": g}} for g in nuevos]})["elementIFCIds"]
    sueltos = []
    for g, item in zip(nuevos, ids):
        dueno = de_quien(item.get("externalIFCId"), set(por_guid_ifc), arbol)
        if dueno is None:
            sueltos.append(g)
        else:
            por_guid_ifc[dueno].guids.append(g)
    for res in resultados:
        if not res.guids:
            res.errores.append("No está en el IFC fusionado (Archicad no lo creó).")

    capas = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Layer",))["Layer"]}
    cambios = []
    for res in resultados:
        if res.guids and _clave(res.plan.capa) not in capas:
            res.avisos.append(f"No encuentro la capa «{res.plan.capa}»: se queda en la del IFC.")
            continue
        cambios += [(res, g) for g in res.guids]
    if cambios:
        respuesta = c.tapir("SetDetailsOfElements", {"elementsWithDetails": [
            {"elementId": {"guid": g}, "details": {"layerIndex": capas[_clave(res.plan.capa)]}} for res, g in cambios]})
        for (res, _g), item in zip(cambios, respuesta.get("executionResults", [])):
            if item.get("success") is False:
                res.avisos.append(f"No se pudo poner la capa «{res.plan.capa}»: {item.get('error', {}).get('message')}")
    avisos = []
    if sueltos:
        avisos.append(f"{len(sueltos)} elementos del IFC no se sabe de qué elemento de Revit salen: "
                      "se quedan en la capa que les dio Archicad.")
    return resultados, avisos


def olvidar(estado: EstadoMapeo, uid: str) -> None:
    for k in [uid] + _partes(estado, uid):
        estado.olvidar(k)


def registrar(estado: EstadoMapeo, res: Resultado) -> None:
    """El primer elemento lleva los parámetros de Revit; las piezas de más se recuerdan para borrarlas al repetir."""
    uid = res.plan.uid
    olvidar(estado, uid)
    for i, g in enumerate(res.guids):
        clave = uid if i == 0 else f"{uid}{PARTE}{i + 1}"
        estado.registrar({**res.plan.firma, "uniqueId": clave}, g, COMANDO)


def describir(res: Resultado) -> str:
    piezas = f" en {len(res.guids)} piezas" if len(res.guids) > 1 else ""
    return f"Objeto IFC{piezas}, capa «{res.plan.capa}»"
