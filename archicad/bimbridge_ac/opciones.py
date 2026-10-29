"""Opciones de diseño de Revit → Opciones de Diseño de Archicad 29.

Cada conjunto de opciones de Revit es un Conjunto de Opciones de Diseño con el mismo nombre; cada opción, una Opción de
Diseño de ese conjunto con el mismo nombre (sin el «<principal>» de Revit). Los elementos que en Revit están en una
opción se mueven a la suya (MoveElementsToDesignOptions); los del modelo principal no se tocan. Se crea además la
combinación «Revit - principales», con la opción principal de cada conjunto activa, para ver el modelo como lo muestra
Revit por defecto.

Archicad no deja borrar conjuntos ni opciones por API: se buscan por nombre y se reutilizan en cada importación.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo

ETIQUETA = "Opciones de diseño"
COMBINACION = "Revit - principales"


@dataclass
class OpcionPlan:
    uid: str
    conjunto: str
    nombre: str
    principal: bool
    elementos: list[str] = field(default_factory=list)      # UniqueId de Revit

    @property
    def titulo(self) -> str:
        return f"{self.conjunto} · {self.nombre}"


@dataclass
class PlanOpciones:
    opciones: list[OpcionPlan] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def describir(self) -> list[str]:
        if not self.opciones:
            return []
        conjuntos = sorted({o.conjunto for o in self.opciones})
        n = sum(len(o.elementos) for o in self.opciones)
        return [f"{len(self.opciones)} opciones de diseño en {len(conjuntos)} conjuntos ({', '.join(conjuntos)}), "
                f"con {n} elementos, y la combinación «{COMBINACION}»"]


@dataclass
class Resultado:
    opcion: OpcionPlan
    guid: str | None = None
    creada: bool = False
    movidos: int = 0
    errores: list[str] = field(default_factory=list)


def planificar(modelo: dict) -> PlanOpciones:
    plan = PlanOpciones()
    por_uid = {o["uniqueId"]: OpcionPlan(o["uniqueId"], o["setName"], o["name"], bool(o.get("isPrimary")))
               for o in modelo.get("designOptions") or []}
    for lista, elementos in (modelo.get("elements") or {}).items():
        if lista == "skipped":
            continue
        for e in elementos:
            opcion = e.get("designOptionUniqueId")
            if not opcion:
                continue
            if opcion in por_uid:
                por_uid[opcion].elementos.append(e["uniqueId"])
            else:
                plan.avisos.append(f"Un elemento ({e.get('typeName') or e['uniqueId']}) está en una opción de diseño "
                                   "que no viene en el paquete: queda en el modelo principal.")
    plan.opciones = sorted(por_uid.values(), key=lambda o: (o.conjunto.lower(), not o.principal, o.nombre.lower()))
    return plan


def _guid(x: dict | None) -> str | None:
    return ((x or {}).get("guid") or "").upper() or None


def _existentes(c) -> dict[tuple[str, str], str]:
    return {(o["ownerSetName"], o["name"]): _guid(o["designOptionId"])
            for o in c.tapir("GetDesignOptions").get("designOptions", [])}


def aplicar(c, plan: PlanOpciones, estado: EstadoMapeo | None) -> list[Resultado]:
    resultados = [Resultado(o) for o in plan.opciones]
    if not resultados:
        return resultados
    conjuntos = {s["name"] for s in c.tapir("GetDesignOptionSets").get("designOptionSets", [])}
    nuevos = sorted({o.conjunto for o in plan.opciones} - conjuntos)
    if nuevos:
        respuesta = c.tapir("CreateDesignOptionSets", {"designOptionSets": nuevos})
        for nombre, r in zip(nuevos, respuesta.get("executionResults", [])):
            if not r.get("success", False):
                for res in resultados:
                    if res.opcion.conjunto == nombre:
                        res.errores.append(f"No se pudo crear el conjunto «{nombre}»: {(r.get('error') or {}).get('message', '')}")

    existentes = _existentes(c)
    faltan = [r for r in resultados if not r.errores and (r.opcion.conjunto, r.opcion.nombre) not in existentes]
    if faltan:
        datos = [{"name": r.opcion.nombre, "id": f"R{len(existentes) + i}", "ownerSetName": r.opcion.conjunto}
                 for i, r in enumerate(faltan, 1)]
        respuesta = c.tapir("CreateDesignOptions", {"designOptions": datos})
        for r, x in zip(faltan, respuesta.get("designOptionIdsOrErrors", [])):
            if "error" in x:
                r.errores.append(f"No se pudo crear la opción: {x['error'].get('message', '')}")
            else:
                r.guid, r.creada = _guid(x["designOptionId"]), True
    for r in resultados:
        if r.guid is None and not r.errores:
            r.guid = existentes.get((r.opcion.conjunto, r.opcion.nombre))
            if r.guid is None:
                r.errores.append("Archicad no devolvió la opción creada.")

    pares, dueños = [], []
    for r in resultados:
        if r.guid is None:
            continue
        for uid in r.opcion.elementos:
            g = estado.guid_de(uid) if estado is not None else None
            if g:
                pares.append({"elementId": {"guid": g}, "designOptionId": {"guid": r.guid}})
                dueños.append(r)
    if pares:
        respuesta = c.tapir("MoveElementsToDesignOptions", {"elementDesignOptionPairs": pares})
        for r, x in zip(dueños, respuesta.get("executionResults", [])):
            if x.get("success", False):
                r.movidos += 1
            else:
                r.errores.append(f"No se pudo mover un elemento a la opción: {(x.get('error') or {}).get('message', '')}")

    principales = [r.guid for r in resultados if r.opcion.principal and r.guid]
    if principales:
        combinaciones = c.tapir("GetDesignOptionCombinations").get("designOptionCombinations", [])
        activas = [{"designOptionId": {"guid": g}} for g in principales]
        actual = next((x for x in combinaciones if x["name"] == COMBINACION), None)
        try:
            if actual is None:
                c.tapir("CreateDesignOptionCombinations",
                        {"designOptionCombinations": [{"name": COMBINACION, "activeDesignOptions": activas}]})
            else:
                c.tapir("SetActiveDesignOptionsInCombinations", {"activeDesignOptionsInCombinations": [
                    {"designOptionCombinationId": actual["designOptionCombinationId"], "activeDesignOptions": activas}]})
        except ErrorBimBridge as exc:
            plan.avisos.append(f"No se pudo preparar la combinación «{COMBINACION}»: {exc}")
    return resultados


def describir(r: Resultado) -> str:
    texto = f"Opción «{r.opcion.nombre}» del conjunto «{r.opcion.conjunto}»"
    if r.opcion.principal:
        texto += " (principal en Revit)"
    return texto + f": {r.movidos} de {len(r.opcion.elementos)} elementos dentro"
