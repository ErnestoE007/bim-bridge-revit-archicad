"""Fase 12 · Terreno: sólidos topográficos (y superficies topográficas antiguas) de Revit como mallas de Archicad.

Cómo se crea la malla (prueba P14, AC29 + Tapir 1.7.1):
- Las z de `polygonCoordinates` y de `sublines` son relativas al piso y a `level`: cota real = cota del piso + level + z.
  Se envía level 0 y z = cota de Revit − cota del piso.
- Un punto de cota suelto se manda como línea de nivel de un solo punto, y Archicad lo guarda tal cual.
- El fondo de la malla con faldón queda a cota del piso + level − skirtLevel: skirtLevel se calcula para que el fondo
  quede a la cota más baja de la cara superior menos el espesor de Revit.

El piso sale de la altura media de la cara superior, como el mobiliario: un terreno que en Revit cuelga del Sótano
pero está alrededor de la cota 0 va a Planta baja. Comprobación: contorno y puntos releídos dentro de ±5 mm.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import losas
from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import pendiente
from .estado_mapeo import EstadoMapeo
from .mobiliario import piso_del_cuerpo
from .muros import _error, _id, _lote, piso_para, pisos_de

ETIQUETA = "Terreno"
LISTA = "topography"
TOLERANCIA = 0.005
ESPESOR_POR_DEFECTO = 1.0


@dataclass
class TerrenoPlan:
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"capa": self.capa, "piso": self.nivel["uniqueId"]}}

    @property
    def puntos_control(self) -> list[dict]:
        return [*self.elemento["boundary"], *self.elemento.get("points", [])]

    @property
    def espesor(self) -> float:
        return float(self.elemento.get("thickness") or ESPESOR_POR_DEFECTO)


@dataclass
class PlanTerreno:
    terrenos: list[TerrenoPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def todos(self) -> list[TerrenoPlan]:
        return self.terrenos

    @property
    def hay_cambios(self) -> bool:
        return any(p.accion != "sin_cambios" for p in self.terrenos)

    def describir(self) -> list[str]:
        lineas = []
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            n = sum(1 for p in self.terrenos if p.accion == accion)
            if n:
                puntos = sum(len(p.puntos_control) for p in self.terrenos if p.accion == accion)
                lineas.append(f"{verbo} {n} {'malla' if n == 1 else 'mallas'} de terreno con {puntos} puntos de cota")
        sin = sum(1 for p in self.terrenos if p.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} ya coinciden")
        return lineas


def _nombre(e: dict) -> str:
    base = "Superficie topográfica" if e["category"] == "OST_Topography" else "Sólido topográfico"
    if e.get("subdivisionOfUniqueId"):
        base = "Subdivisión del terreno"
    return f"{base} «{e['typeName']}»" if e.get("typeName") else base


def _malla_de_puntos(e: dict) -> dict:
    return {"vertices": [*e["boundary"], *e.get("points", [])]}


def _sin_cierre(e: dict) -> dict:
    """Quita el punto de cierre repetido al final del contorno (Archicad cierra el polígono solo)."""
    borde = list(e.get("boundary", []))
    while len(borde) > 3 and abs(float(borde[0]["x"]) - float(borde[-1]["x"])) < 1e-3 \
            and abs(float(borde[0]["y"]) - float(borde[-1]["y"])) < 1e-3:
        borde.pop()
    return {**e, "boundary": borde} if len(borde) != len(e.get("boundary", [])) else e


def leer_vivos(c) -> set[str]:
    return {e["elementId"]["guid"].upper() for e in c.tapir("GetElementsByType", {"elementType": "Mesh"}).get("elements", [])}


def planificar(modelo: dict, config: Configuracion, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanTerreno:
    vivos = vivos or set()
    plan = PlanTerreno()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    plantas = sorted((n for n in niveles.values() if n.get("isBuildingStory")), key=lambda n: float(n["elevation"]))
    elementos = (modelo.get("elements") or {}).get(LISTA, [])
    actuales = set()
    for e in elementos:
        nombre = _nombre(e)
        actuales.add(e["uniqueId"])
        e = _sin_cierre(e)
        if len(e.get("boundary", [])) < 3:
            plan.omitidos.append((e["uniqueId"], nombre, "Su contorno tiene menos de 3 puntos."))
            continue
        nivel = niveles.get(e.get("levelUniqueId", ""))
        donde = piso_del_cuerpo(_malla_de_puntos(e), plantas)
        avisos = []
        if donde is None and nivel is None:
            plan.omitidos.append((e["uniqueId"], nombre, "No tiene nivel y el paquete no trae plantas."))
            continue
        if donde is not None and (nivel is None or donde["uniqueId"] != nivel["uniqueId"]):
            if nivel is not None:
                avisos.append(f"En Revit cuelga del nivel «{nivel['name']}», pero su superficie está en «{donde['name']}»: "
                              "va a ese piso.")
            nivel = donde
        if e["category"] == "OST_Topography" and not e.get("thickness"):
            avisos.append(f"La superficie topográfica antigua no tiene espesor: la malla lleva {ESPESOR_POR_DEFECTO:.2f} m.")
        if e.get("subdivisionOfUniqueId"):
            avisos.append("Es una subdivisión: va como malla propia encima del terreno.")
        capa, _ = config.capa_para(e["category"], e.get("typeName"))
        p = TerrenoPlan(e, nombre, nivel, capa, "crear", avisos=avisos)
        p.accion, p.guid = losas._accion(estado, p.firma, vivos)
        plan.terrenos.append(p)
    categorias = {e["category"] for e in elementos}
    if estado is not None:
        for uid, entrada in estado.entradas.items():
            if entrada["category"] in categorias and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} terrenos importados antes ya no están en Revit: no se borran en Archicad.")
    return plan


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: TerrenoPlan
    guid: str | None
    accion: str
    cota_piso: float = 0.0
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def payload_malla(p: TerrenoPlan, piso_indice: int, cota_piso: float) -> dict:
    def rel(q: dict) -> dict:
        return {"x": float(q["x"]), "y": float(q["y"]), "z": round(float(q["z"]) - cota_piso, 6)}

    zs = [float(q["z"]) for q in p.puntos_control]
    fondo = min(zs) - p.espesor
    datos = {"floorIndex": piso_indice, "level": 0.0, "polygonCoordinates": [rel(q) for q in p.elemento["boundary"]],
             "skirtType": "SolidBodyWithSkirt", "skirtLevel": round(cota_piso - fondo, 6), "ridges": "AllSmooth"}
    if p.elemento.get("points"):
        datos["sublines"] = [{"coordinates": [rel(q)]} for q in p.elemento["points"]]
    return datos


def aplicar(c, plan: PlanTerreno) -> list[Resultado]:
    capas = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Layer",))["Layer"]}
    pisos = pisos_de(c.tapir("GetStories")["stories"])
    resultados = [Resultado(p, p.guid, p.accion, avisos=list(p.avisos)) for p in plan.terrenos]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]
    viejos = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejos, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejos], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]
    datos = []
    for r in pendientes:
        piso, _ = piso_para(r.plan.nivel, 0.0, pisos)
        r.cota_piso = piso.cota
        datos.append(payload_malla(r.plan, piso.indice, piso.cota))
    for r, item in zip(pendientes, _lote(c, "CreateMeshes", "meshesData", datos, "elements", [pendiente(r.plan) for r in pendientes])):
        if (e := _error(item)) is not None:
            r.errores.append(f"CreateMeshes: {e}")
            r.guid = None
        else:
            r.guid = r.plan.guid = item["elementId"]["guid"]
    creados = [r for r in pendientes if r.guid]
    con_capa = [r for r in creados if _clave(r.plan.capa) in capas]
    for r in creados:
        if _clave(r.plan.capa) not in capas:
            r.avisos.append(f"No encuentro la capa «{r.plan.capa}».")
    for r, item in zip(con_capa, _lote(c, "SetDetailsOfElements", "elementsWithDetails",
                                       [{"elementId": {"guid": r.guid}, "details": {"layerIndex": capas[_clave(r.plan.capa)]}}
                                        for r in con_capa], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa «{r.plan.capa}»: {e}")
    return resultados


# --- comprobar ---------------------------------------------------------------------------------

def revisar(p: TerrenoPlan, detalles: dict, cota_piso: float) -> list[str]:
    """Cada punto de Revit (contorno y puntos de cota) tiene que estar en la malla releída a ±5 mm."""
    det = detalles.get("details", detalles)
    base = cota_piso + float(det.get("level") or 0.0)
    leidos = [q for q in det.get("polygonCoordinates", [])]
    for linea in det.get("sublines") or []:
        leidos.extend(linea.get("coordinates", []))
    fallos = []
    peor = 0.0
    for q in p.puntos_control:
        cerca = [l for l in leidos if abs(float(l["x"]) - float(q["x"])) < 0.01 and abs(float(l["y"]) - float(q["y"])) < 0.01]
        if not cerca:
            fallos.append(f"Falta el punto ({float(q['x']):.2f}, {float(q['y']):.2f}) en la malla.")
            continue
        peor = max(peor, min(abs(base + float(l["z"]) - float(q["z"])) for l in cerca))
    if peor > TOLERANCIA:
        fallos.append(f"Las cotas se desvían hasta {peor * 1000:.0f} mm de las de Revit.")
    return fallos


def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    salida: dict[int, list[str]] = {}
    nuevos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    if not nuevos:
        return salida
    detalles = c.tapir("GetDetailsOfElements", {"elements": [_id(r.guid) for r in nuevos]}).get("detailsOfElements", [])
    for r, item in zip(nuevos, detalles):
        if (e := _error(item)) is not None:
            salida[id(r)] = [f"No se pudo releer: {e}"]
            continue
        salida[id(r)] = revisar(r.plan, item, r.cota_piso)
    return salida


def comando_de(_p) -> str:
    return "CreateMeshes"


def describir(r: Resultado) -> str:
    p = r.plan
    zs = [float(q["z"]) for q in p.puntos_control]
    return (f"Malla con {len(p.elemento['boundary'])} puntos de contorno y {len(p.elemento.get('points', []))} puntos de cota, "
            f"cotas de {min(zs):.2f} a {max(zs):.2f} m, espesor {p.espesor:.2f} m, capa «{p.capa}»")
