"""Fase 13 · Parámetros de Revit (lista blanca) como propiedades de Archicad y código de montaje como clasificación.

Cómo lo hace Archicad 29 + Tapir 1.7.1 (pruebas P15 y P15b):
- CreatePropertyDefinitions responde «failed to create the property» si no lleva `defaultValue`.
- Una propiedad propia solo admite valor en los elementos cuya clasificación está en su «disponibilidad»: se crea
  disponible para todos los ítems de todos los sistemas, y en cada importación se vuelve a poner esa lista (así
  cubre también los ítems que se hayan añadido después).
- SetPropertyValuesOfElements recibe el valor como texto: los números con punto decimal («12,5» se queda en 12).
  Al releer, los números salen con punto («12.500») y longitudes, áreas y volúmenes con coma y 2 decimales
  («2,75»). Las propiedades Sí/No no aceptan «true» ni «Sí»: los Sí/No de Revit van como texto «Sí»/«No».
- Clasificación: CreateClassificationSystems con sus ítems y SetClassificationsOfElements funcionan.

La etapa va la última: usa el estado de mapeo para saber qué elemento de Archicad salió de cada uno de Revit.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .configuracion import Configuracion
from .estado_mapeo import EstadoMapeo
from .errores import ErrorArchicad
from .muros import _error, _lote

ETIQUETA = "Propiedades y clasificaciones"
SISTEMA = "Revit - Código de montaje"
CODIGO = "Código de montaje"
DESCRIPCION = "Descripción de montaje"
LOTE = 500
GRUPO_POR_DEFECTO = "Revit"
REFORMA = "Estado de reforma"
ESTADOS_REFORMA = ("Existente", "Derribo", "Nuevo")

UNIDAD_A_TIPO = {"m": "length", "m2": "area", "m3": "volume"}


@dataclass
class PropiedadPlan:
    nombre: str
    tipo: str             # string | integer | number | length | area | volume
    guid: str | None = None


@dataclass
class ElementoDatos:
    uid: str
    nombre: str
    valores: dict[str, object]
    codigo: str | None = None
    descripcion: str | None = None


@dataclass
class PlanPropiedades:
    grupo: str = GRUPO_POR_DEFECTO
    propiedades: list[PropiedadPlan] = field(default_factory=list)
    elementos: list[ElementoDatos] = field(default_factory=list)
    codigos: dict[str, str] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    reforma: dict[str, int] = field(default_factory=dict)   # estado de reforma de Revit → nº de elementos

    @property
    def hay_cambios(self) -> bool:
        return bool(self.elementos)

    def describir(self) -> list[str]:
        if not self.elementos:
            return []
        n = sum(len(e.valores) for e in self.elementos)
        lineas = [f"Escribir {n} valores de {len(self.propiedades)} propiedades (grupo «{self.grupo}») "
                  f"en {len(self.elementos)} elementos"]
        clasificados = sum(1 for e in self.elementos if e.codigo)
        if clasificados:
            lineas.append(f"Clasificar {clasificados} elementos por código de montaje ({len(self.codigos)} códigos, "
                          f"sistema «{SISTEMA}»)")
        return lineas


def _tipo(definicion: dict | None, valores: list[object]) -> str:
    if any(isinstance(v, (bool, str)) for v in valores):
        return "string"
    unidad = (definicion or {}).get("unit", "")
    if unidad in UNIDAD_A_TIPO:
        return UNIDAD_A_TIPO[unidad]
    if valores and all(isinstance(v, int) for v in valores):
        return "integer"
    return "number" if valores else "string"


def _nombre(e: dict) -> str:
    return e.get("typeName") or e.get("name") or e["category"].removeprefix("OST_")


def planificar(modelo: dict, config: Configuracion | None = None) -> PlanPropiedades:
    grupo = ((config.parameters_whitelist if config else {}) or {}).get("propertyGroup") or GRUPO_POR_DEFECTO
    plan = PlanPropiedades(grupo=grupo)
    definiciones = {d["name"]: d for d in modelo.get("parameterDefinitions", [])}
    por_nombre: dict[str, list[object]] = {}
    for lista, elementos in (modelo.get("elements") or {}).items():
        if lista == "skipped":
            continue
        for e in elementos:
            valores = {k: v for k, v in (e.get("parameters") or {}).items() if v is not None and v != ""}
            if not valores:
                continue
            codigo = str(valores.get(CODIGO) or "").strip() or None
            desc = str(valores.get(DESCRIPCION) or "").strip() or None
            plan.elementos.append(ElementoDatos(e["uniqueId"], _nombre(e), valores, codigo, desc))
            if codigo:
                plan.codigos.setdefault(codigo, desc or codigo)
            for k, v in valores.items():
                por_nombre.setdefault(k, []).append(v)
            if valores.get(REFORMA) in ESTADOS_REFORMA:
                plan.reforma[valores[REFORMA]] = plan.reforma.get(valores[REFORMA], 0) + 1
    # Archicad no distingue mayúsculas en los nombres de propiedad de un grupo: «Area» (de Revit) y «area» (de una
    # familia) chocaban y la segunda no se creaba (Casa Larrea: 25 puertas sin datos). La segunda pasa a «area (2)».
    alias = _sin_choques(sorted(por_nombre))
    if any(a != n for n, a in alias.items()):
        for e in plan.elementos:
            e.valores = {alias[k]: v for k, v in e.valores.items()}
        plan.avisos += [f"«{n}» se llama «{a}» en Archicad: ya hay otra propiedad «{n}» con otras mayúsculas."
                        for n, a in alias.items() if a != n]
    plan.propiedades = [PropiedadPlan(alias[n], _tipo(definiciones.get(n), vs)) for n, vs in sorted(por_nombre.items())]
    if pasos_reforma(plan):
        plan.avisos.append(pasos_reforma(plan)[0])
    return plan


def _sin_choques(nombres: list[str]) -> dict[str, str]:
    """Nombre de Revit → nombre de la propiedad en Archicad, sin dos iguales salvo por mayúsculas."""
    usados: set[str] = set()
    alias: dict[str, str] = {}
    for n in nombres:
        a, i = n, 2
        while a.casefold() in usados:
            a, i = f"{n} ({i})", i + 1
        usados.add(a.casefold())
        alias[n] = a
    return alias


def pasos_reforma(plan: PlanPropiedades) -> list[str]:
    """Las fases de Revit, en el estado de reforma de Archicad: Tapir no deja ponerlo, así que se explica cómo.

    Solo cuando hay algo que hacer: elementos nuevos o de derribo (si todo es existente, no hay reforma)."""
    if not plan.reforma or set(plan.reforma) == {"Existente"}:
        return []
    cuentas = ", ".join(f"{plan.reforma[e]} {e.lower()}" for e in ESTADOS_REFORMA if e in plan.reforma)
    return [
        f"Fases de Revit: {cuentas}. Archicad no deja poner el estado de reforma desde fuera: cada elemento lleva la "
        f"propiedad «{plan.grupo} · {REFORMA}» para hacerlo a mano.",
        f"Para cada estado: Edición → Buscar y seleccionar…, criterio «{REFORMA}» (grupo {plan.grupo}) es igual a "
        "Derribo (o Nuevo, o Existente), botón + para seleccionar, y con todo seleccionado pon ese mismo estado en "
        "la paleta Reforma (Ventana → Paletas → Reforma). Después el filtro de reforma de cada vista los muestra "
        "como en las fases de Revit.",
    ]


# --- texto de los valores ---------------------------------------------------------------------

def texto(valor: object, tipo: str) -> str:
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if tipo == "integer" and isinstance(valor, (int, float)):
        return str(int(round(valor)))
    if tipo in ("number", "length", "area", "volume") and isinstance(valor, (int, float)):
        return f"{float(valor):.6f}".rstrip("0").rstrip(".")
    return str(valor)


def numero(t: str) -> tuple[float, int] | None:
    """El número que muestra Archicad («2,75», «12.500», «1.200,50») y sus decimales."""
    s = t.strip().replace(" ", "").replace(" ", "")
    if not s:
        return None
    ultimo = max(s.rfind(","), s.rfind("."))
    if ultimo >= 0:
        entero, dec = s[:ultimo].replace(",", "").replace(".", ""), s[ultimo + 1:]
        s, decimales = f"{entero}.{dec}", len(dec)
    else:
        decimales = 0
    try:
        return float(s), decimales
    except ValueError:
        return None


def coincide(valor: object, leido: str, tipo: str) -> bool:
    if tipo in ("string",) or isinstance(valor, (bool, str)):
        return leido.strip() == texto(valor, tipo).strip()
    n = numero(leido)
    if n is None:
        return False
    v, decimales = n
    return math.isclose(v, float(valor), abs_tol=0.5 * 10 ** -decimales + 1e-9)


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    elemento: ElementoDatos
    guid: str | None
    errores: list[str] = field(default_factory=list)
    clasificado: bool = False
    sin_cambios: bool = False       # Archicad ya tenía todos sus valores: no se escribe nada (Fase 18)


def _items(c) -> list[dict]:
    salida = []
    for s in c.api("API.GetAllClassificationSystems")["classificationSystems"]:
        pila = list(c.api("API.GetAllClassificationsInSystem",
                          {"classificationSystemId": s["classificationSystemId"]}).get("classificationItems", []))
        while pila:
            n = pila.pop()
            item = n.get("classificationItem", n)
            salida.append(item)
            pila.extend(item.get("children", []))
    return salida


def _sistema(c) -> dict | None:
    return next((s for s in c.api("API.GetAllClassificationSystems")["classificationSystems"] if s["name"] == SISTEMA), None)


def _preparar_clasificacion(c, plan: PlanPropiedades, avisos: list[str]) -> tuple[dict | None, dict[str, dict]]:
    """Crea el sistema «Revit - Código de montaje» o le añade los códigos que falten. Devuelve sistema e ítems."""
    if not plan.codigos:
        return None, {}
    sistema = _sistema(c)
    if sistema is None:
        c.tapir("CreateClassificationSystems", {"classificationSystemsWithItems": [{
            "classificationSystem": {"name": SISTEMA, "description": "Códigos de montaje (Uniformat) de Revit",
                                     "source": "Revit", "version": "1", "date": "2026-01-01"},
            "classificationItems": [{"id": k, "name": v, "description": v} for k, v in sorted(plan.codigos.items())]}]})
        sistema = _sistema(c)
        if sistema is None:
            avisos.append(f"No se pudo crear el sistema de clasificación «{SISTEMA}».")
            return None, {}

    def leer():
        arbol = c.api("API.GetAllClassificationsInSystem", {"classificationSystemId": sistema["classificationSystemId"]})
        pila, items = list(arbol.get("classificationItems", [])), {}
        while pila:
            item = pila.pop().get("classificationItem")
            items[item["id"]] = item
            pila.extend(item.get("children", []))
        return items

    items = leer()
    faltan = [k for k in sorted(plan.codigos) if k not in items]
    if faltan:
        c.tapir("CreateClassificationItems", {"newClassificationItems": [{
            "classificationSystemId": sistema["classificationSystemId"],
            "classificationItemDetails": {"id": k, "name": plan.codigos[k], "description": plan.codigos[k]}} for k in faltan]})
        items = leer()
    return sistema, items


def _preparar_propiedades(c, plan: PlanPropiedades, avisos: list[str]) -> None:
    """Grupo y definiciones: reutiliza las que ya existen en el grupo y crea las que falten."""
    todo = c.tapir("GetAllProperties")
    grupo = next((g for g in todo.get("propertyGroups", []) if g["name"] == plan.grupo and g.get("isCustom")), None)
    if grupo is None:
        grupo = {"propertyGroupId": c.tapir("CreatePropertyGroups", {"propertyGroups": [{"propertyGroup": {
            "name": plan.grupo, "description": "Parámetros de Revit (BIM Bridge)"}}]})["propertyGroupIds"][0]["propertyGroupId"]}
    gid = grupo["propertyGroupId"]
    existentes = {p["propertyName"]: p for p in todo.get("properties", [])
                  if p.get("propertyType") == "Custom" and p.get("propertyGroupName") == plan.grupo}
    disponibilidad = [{"classificationItemId": i["classificationItemId"]} for i in _items(c)]
    nuevas = []
    for p in plan.propiedades:
        if p.nombre in existentes:
            p.guid = existentes[p.nombre]["propertyId"]["guid"]
            p.tipo = _tipo_existente(existentes[p.nombre], p.tipo)
        else:
            nuevas.append(p)
    defecto = {"string": "", "integer": 0}
    for p, item in zip(nuevas, _lote(c, "CreatePropertyDefinitions", "propertyDefinitions", [
            {"propertyDefinition": {"name": p.nombre, "description": "Parámetro de Revit", "type": p.tipo,
                                    "isEditable": True, "availability": disponibilidad, "group": {"propertyGroupId": gid},
                                    "defaultValue": {"basicDefaultValue": {"type": p.tipo, "status": "normal",
                                                                           "value": defecto.get(p.tipo, 0.0)}}}}
            for p in nuevas], "propertyIds")):
        if (e := _error(item)) is not None:
            avisos.append(f"No se pudo crear la propiedad «{p.nombre}»: {e}")
        else:
            p.guid = item["propertyId"]["guid"]
    viejas = [p for p in plan.propiedades if p.guid and p not in nuevas]
    if viejas:
        for p, item in zip(viejas, _lote(c, "UpdatePropertyDefinitions", "propertyDefinitions", [
                {"propertyId": {"guid": p.guid}, "availability": {"set": disponibilidad}} for p in viejas],
                "executionResults")):
            if (e := _error(item)) is not None:
                avisos.append(f"No se pudo actualizar la disponibilidad de «{p.nombre}»: {e}")


def _tipo_existente(p: dict, propuesto: str) -> str:
    valor, medida = p.get("propertyValueType"), p.get("propertyMeasureType")
    if valor == "String":
        return "string"
    if valor == "Integer":
        return "integer"
    if valor == "Real":
        return {"Length": "length", "Area": "area", "Volume": "volume"}.get(medida, "number")
    return propuesto


def aplicar(c, plan: PlanPropiedades, estado: EstadoMapeo | None) -> tuple[list[Resultado], list[str]]:
    avisos: list[str] = []
    resultados = [Resultado(e, estado.guid_de(e.uid) if estado else None) for e in plan.elementos]
    vivos = [r for r in resultados if r.guid]
    if not vivos:
        return resultados, avisos
    sistema, items = _preparar_clasificacion(c, plan, avisos)
    _preparar_propiedades(c, plan, avisos)
    propiedades = {p.nombre: p for p in plan.propiedades}

    # Reimportación: lo que Archicad ya tiene igual no se vuelve a escribir.
    try:
        previa = comprobar(c, plan, vivos)
    except ErrorArchicad:
        previa = {}
    for r in vivos:
        if previa.get(id(r)) == [] and all(propiedades[k].guid for k in r.elemento.valores):
            r.sin_cambios = True
    vivos = [r for r in vivos if not r.sin_cambios]

    if sistema is not None:
        con_codigo = [r for r in vivos if r.elemento.codigo in items]
        for r, item in zip(con_codigo, _lote(c, "SetClassificationsOfElements", "elementClassifications", [
                {"elementId": {"guid": r.guid}, "classificationId": {
                    "classificationSystemId": sistema["classificationSystemId"],
                    "classificationItemId": items[r.elemento.codigo]["classificationItemId"]}} for r in con_codigo],
                "executionResults")):
            if (e := _error(item)) is not None:
                r.errores.append(f"No se pudo clasificar como {r.elemento.codigo}: {e}")
            else:
                r.clasificado = True

    pares = [(r, propiedades[k], v) for r in vivos for k, v in r.elemento.valores.items() if propiedades[k].guid]
    # Archicad responde a un valor que no admite con {"error": …} sin «success», fuera del esquema publicado de Tapir:
    # sin validar la respuesta, ese valor queda como error suyo y el resto del lote se escribe.
    validar = getattr(c, "validar_respuestas", None)
    if validar is not None:
        c.validar_respuestas = False
    try:
        for inicio in range(0, len(pares), LOTE):
            trozo = pares[inicio:inicio + LOTE]
            for (r, p, _v), item in zip(trozo, _lote(c, "SetPropertyValuesOfElements", "elementPropertyValues", [
                    {"elementId": {"guid": r.guid}, "propertyId": {"guid": p.guid}, "propertyValue": {"value": texto(v, p.tipo)}}
                    for r, p, v in trozo], "executionResults")):
                if (e := _error(item)) is not None:
                    r.errores.append(f"«{p.nombre}»: {e}")
    finally:
        if validar is not None:
            c.validar_respuestas = validar
    for r in vivos:
        sin_definicion = [k for k in r.elemento.valores if not propiedades[k].guid]
        if sin_definicion:
            r.errores.append("Sin propiedad en Archicad: " + ", ".join(sin_definicion))
    return resultados, avisos


def comprobar(c, plan: PlanPropiedades, resultados: list[Resultado]) -> dict[int, list[str]]:
    """Relee cada valor y lo compara con el de Revit."""
    propiedades = {p.nombre: p for p in plan.propiedades if p.guid}
    salida: dict[int, list[str]] = {}
    vivos = [r for r in resultados if r.guid]
    for inicio in range(0, len(vivos), LOTE):
        trozo = vivos[inicio:inicio + LOTE]
        nombres = sorted({k for r in trozo for k in r.elemento.valores if k in propiedades})
        if not nombres:
            continue
        leidos = c.tapir("GetPropertyValuesOfElements", {
            "elements": [{"elementId": {"guid": r.guid}} for r in trozo],
            "properties": [{"propertyId": {"guid": propiedades[n].guid}} for n in nombres]}).get("propertyValuesForElements", [])
        for r, fila in zip(trozo, leidos):
            if (e := _error(fila)) is not None:
                salida[id(r)] = [f"No se pudieron releer sus propiedades: {e}"]
                continue
            fallos = []
            for n, celda in zip(nombres, fila.get("propertyValues", [])):
                if n not in r.elemento.valores:
                    continue
                valor, p = r.elemento.valores[n], propiedades[n]
                if (e := _error(celda)) is not None:
                    fallos.append(f"«{n}» no se puede leer: {e}")
                elif not coincide(valor, celda["propertyValue"]["value"], p.tipo):
                    fallos.append(f"«{n}» vale «{celda['propertyValue']['value']}» y en Revit «{texto(valor, p.tipo)}».")
            salida[id(r)] = fallos
    return salida


def describir(r: Resultado) -> str:
    n = len(r.elemento.valores)
    partes = [f"{n} {'propiedad' if n == 1 else 'propiedades'}"]
    if r.clasificado:
        partes.append(f"clasificado como {r.elemento.codigo}")
    return ", ".join(partes)
