"""Fase 9 · Escaleras y barandillas de Revit en Archicad.

Cómo se colocan (prueba P10, AC29 + Tapir 1.7.1):
- CreateStairs recibe `baseLinePoints` como el borde IZQUIERDO del tramo al subir: el tramo se dibuja a su derecha,
  con el ancho `flightWidth`, y sube desde el primer punto. `zCoordinate` es la cota absoluta de la base.
- Con una polilínea en U, Archicad reparte los peldaños a su manera (7 + 2 + 7 en vez de 9 + descanso + 9): por eso
  cada tramo recto de Revit es una escalera recta de Archicad y cada descanso una losa con su contorno.
- CreateStairs no respeta `treadDepth` (P10b): Archicad calcula la huella a partir de la contrahuella con sus propias
  reglas. Si la línea de paso releída no coincide con la de Revit, los tramos y descansos de esa escalera se borran y
  la escalera va como Forma con su cuerpo exacto (Revit lo manda de respaldo en `geometryKey`). La siguiente
  importación ya va directa a Forma.
- GetDetailsOfElements no lee escaleras: el número de contrahuellas, la longitud de la línea de paso y la altura se
  releen con GetPropertyValuesOfElements (propiedades de Archicad, que llegan como texto con coma decimal).

Las barandillas viajan como Forma con su cuerpo exacto (Tapir no crea barandillas). Una escalera con tramos curvos
o compensados viaja entera como Forma.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import losas, muros
from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import pendiente
from .estado_mapeo import EstadoMapeo
from .losas import Bucle
from .muros import Estructura, FormaPlan, Piso, _error, _id, _lote, piso_para, pisos_de

ETIQUETA = "Escaleras y barandillas"
CATEGORIAS = ("OST_Stairs", "OST_StairsRun", "OST_StairsLandings", "OST_StairsRailing")
TOLERANCIA = 0.001
TOLERANCIA_CAJA = 0.01      # metros: caja y medidas que Archicad da con dos decimales

# Propiedades de Archicad (GUID fijos, valen en cualquier idioma)
CONTRAHUELLAS = "4FFCB82F-1D60-4262-85B9-EC6FEC785D40"     # Número de Contrahuellas (total)
LINEA_DE_PASO = "C58C7FC2-CBFC-4998-93D1-0A40A0D0681E"     # Longitud Línea de Paso
ALTURA = "7CAB47B5-D80B-4E2F-AB2B-71CF0BB57856"            # Altura
PROPIEDADES = (CONTRAHUELLAS, LINEA_DE_PASO, ALTURA)

Punto = tuple[float, float]


# --- plan --------------------------------------------------------------------------------------

@dataclass
class TramoPlan:
    """Un tramo recto de Revit → una escalera recta de Archicad."""
    elemento: dict           # el tramo del paquete, con los datos de su escalera
    nombre: str
    nivel: dict
    capa: str
    inicio: Punto            # eje del tramo (centro del ancho), abajo
    fin: Punto               # arriba
    ancho: float
    contrahuellas: int
    z0: float
    z1: float
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    categoria = "OST_StairsRun"

    @property
    def largo(self) -> float:
        return math.dist(self.inicio, self.fin)

    @property
    def huella(self) -> float:
        if self.contrahuellas > 1:
            return self.largo / (self.contrahuellas - 1)
        return float(self.elemento["actualTreadDepth"])

    @property
    def borde_izquierdo(self) -> tuple[Punto, Punto]:
        """La línea base de Archicad (P10): el borde izquierdo al subir."""
        dx, dy = self.fin[0] - self.inicio[0], self.fin[1] - self.inicio[1]
        nx, ny = -dy / self.largo * self.ancho / 2, dx / self.largo * self.ancho / 2
        return (self.inicio[0] + nx, self.inicio[1] + ny), (self.fin[0] + nx, self.fin[1] + ny)

    @property
    def huella_en_planta(self) -> tuple[float, float, float, float]:
        """(x mín, x máx, y mín, y máx) del rectángulo que ocupa el tramo."""
        (a, b) = self.borde_izquierdo
        dx, dy = self.fin[0] - self.inicio[0], self.fin[1] - self.inicio[1]
        nx, ny = dy / self.largo * self.ancho, -dx / self.largo * self.ancho
        xs = (a[0], b[0], a[0] + nx, b[0] + nx)
        ys = (a[1], b[1], a[1] + ny, b[1] + ny)
        return min(xs), max(xs), min(ys), max(ys)

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"capa": self.capa}}


@dataclass
class DescansoPlan:
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    estructura: Estructura
    contorno: list[Bucle]
    cota: float              # cara superior
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    categoria = "OST_StairsLandings"

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"estructura": self.estructura.describir(), "capa": self.capa}}


@dataclass
class PlanEscaleras:
    tramos: list[TramoPlan] = field(default_factory=list)
    descansos: list[DescansoPlan] = field(default_factory=list)
    formas: list[FormaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)    # (UniqueId, nombre, motivo)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    respaldos: dict[str, FormaPlan] = field(default_factory=dict)   # UniqueId de la escalera → su cuerpo

    @property
    def todos(self) -> list:
        return [*self.tramos, *self.descansos, *self.formas]

    @property
    def hay_cambios(self) -> bool:
        return any(p.accion != "sin_cambios" for p in self.todos)

    def describir(self) -> list[str]:
        lineas = []
        barandillas = [f for f in self.formas if f.elemento["category"] == "OST_StairsRailing"]
        escaleras = [f for f in self.formas if f.elemento["category"] != "OST_StairsRailing"]
        grupos = (("tramo de escalera", "tramos de escalera", self.tramos),
                  ("descanso como losa", "descansos como losa", self.descansos),
                  ("barandilla como Forma", "barandillas como Forma", barandillas),
                  ("escalera como Forma (tramos curvos o compensados)", "escaleras como Forma (tramos curvos o compensados)",
                   escaleras))
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            for singular, plural, lista in grupos:
                n = sum(1 for p in lista if p.accion == accion)
                if n:
                    lineas.append(f"{verbo} {n} {singular if n == 1 else plural}")
        sin = sum(1 for p in self.todos if p.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} ya coinciden")
        return lineas


def _nombre(e: dict, base: str) -> str:
    if e.get("mark"):
        return f"{base} «{e['mark']}»"
    sufijo = f"id {e['elementId']}" if e.get("elementId") is not None else e["uniqueId"][-8:]
    tipo = e.get("typeName")
    return f"{base} {tipo} · {sufijo}" if tipo else f"{base} · {sufijo}"


def _accion(estado: EstadoMapeo | None, firma: dict, vivos: set[str]) -> tuple[str, str | None]:
    return losas._accion(estado, firma, vivos)


def _forma(e: dict, nombre: str, nivel: dict, capa: str, geometrias: dict, plan: PlanEscaleras,
           estado: EstadoMapeo | None, vivos: set[str]) -> None:
    malla = geometrias.get(e.get("geometryKey", ""))
    if malla is None:
        plan.omitidos.append((e["uniqueId"], nombre, "Llega como Forma pero el paquete no trae su cuerpo."))
        return
    forma = FormaPlan(e, nombre, malla, nivel, capa, "crear")
    forma.accion, forma.guid = _accion(estado, forma.firma, vivos)
    plan.formas.append(forma)


def _tramos(e: dict, nombre: str, nivel: dict, capa: str) -> list[TramoPlan] | str:
    """Los tramos rectos de una escalera, o el motivo por el que no se puede crear nativa."""
    salida = []
    datos = {k: e[k] for k in ("actualRiserHeight", "actualTreadDepth") if k in e}
    for i, t in enumerate(e["runs"], 1):
        if len(t["path"]) != 2:
            return f"El tramo {i} no es recto."
        (x0, y0), (x1, y1) = ((float(p["x"]), float(p["y"])) for p in t["path"])
        if math.hypot(x1 - x0, y1 - y0) <= TOLERANCIA:
            return f"El tramo {i} no tiene largo en planta."
        z0, z1 = float(t["baseElevation"]), float(t["topElevation"])
        if z1 - z0 <= TOLERANCIA:
            return f"El tramo {i} no sube."
        elemento = {**t, **datos, "category": "OST_StairsRun", "stairUniqueId": e["uniqueId"],
                    "levelUniqueId": e["levelUniqueId"], "typeUniqueId": e.get("typeUniqueId")}
        n = f"{nombre} · tramo {i}" if len(e["runs"]) > 1 else nombre
        salida.append(TramoPlan(elemento, n, nivel, capa, (x0, y0), (x1, y1), float(t["width"]), int(t["riserCount"]),
                                z0, z1, "crear"))
    return salida


def planificar(modelo: dict, config: Configuracion, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanEscaleras:
    """`vivos`: GUID (mayúsculas) de las escaleras, losas y formas que hay hoy en Archicad."""
    vivos = vivos or set()
    plan = PlanEscaleras()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    geometrias = modelo.get("geometries") or {}
    elementos = modelo.get("elements") or {}
    actuales: set[str] = set()

    for e in elementos.get("stairs", []):
        nombre = _nombre(e, "Escalera")
        nivel = niveles.get(e.get("levelUniqueId", ""))
        actuales.add(e["uniqueId"])
        if nivel is None:
            plan.omitidos.append((e["uniqueId"], nombre, "Su nivel no está en el paquete."))
            continue
        capa, _ = config.capa_para("OST_Stairs", e.get("typeName"))
        if e.get("route", "N") == "G":
            _forma(e, nombre, nivel, capa, geometrias, plan, estado, vivos)
            continue
        entrada = estado.entradas.get(e["uniqueId"]) if estado is not None else None
        if entrada is not None and entrada["command"] == "CreateMorphs" and e.get("geometryKey") in geometrias:
            # Ya cayó a Forma en una importación anterior porque Archicad no respetó la huella.
            _forma(e, nombre, nivel, capa, geometrias, plan, estado, vivos)
            continue
        tramos = _tramos(e, nombre, nivel, capa)
        if isinstance(tramos, str):
            if e.get("geometryKey") in geometrias:
                _forma(e, nombre, nivel, capa, geometrias, plan, estado, vivos)
                plan.avisos.append(f"{nombre}: {tramos} Va como Forma con su cuerpo exacto.")
            else:
                plan.omitidos.append((e["uniqueId"], nombre, f"{tramos} No se puede crear como escalera de Archicad."))
            continue
        if (malla := geometrias.get(e.get("geometryKey", ""))) is not None:
            plan.respaldos[e["uniqueId"]] = FormaPlan(e, nombre, malla, nivel, capa, "crear")
        for t in tramos:
            t.accion, t.guid = _accion(estado, t.firma, vivos)
            actuales.add(t.elemento["uniqueId"])
            plan.tramos.append(t)
        for i, d in enumerate(e.get("landings", []), 1):
            elemento = {**d, "category": "OST_StairsLandings", "stairUniqueId": e["uniqueId"],
                        "levelUniqueId": e["levelUniqueId"]}
            n = f"{nombre} · descanso {i}" if len(e["landings"]) > 1 else f"{nombre} · descanso"
            p = DescansoPlan(elemento, n, nivel, capa, Estructura("basico", None, float(d["thickness"])),
                             [Bucle.del_contrato(d["outline"])], float(d["elevation"]), "crear")
            p.accion, p.guid = _accion(estado, p.firma, vivos)
            actuales.add(d["uniqueId"])
            plan.descansos.append(p)

    for e in elementos.get("railings", []):
        nombre = _nombre(e, "Barandilla")
        nivel = niveles.get(e.get("levelUniqueId", ""))
        actuales.add(e["uniqueId"])
        if nivel is None:
            plan.omitidos.append((e["uniqueId"], nombre, "Su nivel no está en el paquete."))
            continue
        capa, _ = config.capa_para("OST_StairsRailing", e.get("typeName"))
        _forma(e, nombre, nivel, capa, geometrias, plan, estado, vivos)

    if estado is not None:
        for uid, entrada in estado.entradas.items():
            if entrada["category"] in CATEGORIAS and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} tramos, descansos o barandillas importados antes ya no están en "
                           "Revit: no se borran en Archicad.")
    return plan


# --- payloads ----------------------------------------------------------------------------------

def payload_tramo(p: TramoPlan, piso: Piso, _tabla: dict, _avisos: list[str]) -> dict:
    a, b = p.borde_izquierdo
    altura = p.z1 - p.z0
    return {"baseLinePoints": [losas._xy(a), losas._xy(b)], "zCoordinate": round(p.z0, 6), "floorIndex": piso.indice,
            "totalHeight": round(altura, 6), "flightWidth": round(p.ancho, 6), "stepNum": p.contrahuellas,
            "riserHeight": round(altura / p.contrahuellas, 6), "treadDepth": round(p.huella, 6)}


def payload_descanso(p: DescansoPlan, piso: Piso, compuestos: dict[str, str], avisos: list[str]) -> dict:
    coords, arcos = p.contorno[0].payload()
    d = {"floorIndex": piso.indice, "level": round(p.cota, 6), "referencePlaneLocation": "Top",
         "polygonCoordinates": coords, **losas._estructura_payload(p.estructura, compuestos, avisos)}
    if arcos:
        d["polygonArcs"] = arcos
    if len(p.contorno) > 1:
        d["holes"] = losas._huecos_payload(p.contorno[1:])
    return d


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: TramoPlan | DescansoPlan | FormaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    piso: Piso | None = None


def leer_vivos(c) -> set[str]:
    vivos = set()
    for tipo in ("Stair", "Slab", "Morph"):
        for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", []):
            vivos.add(e["elementId"]["guid"].upper())
    return vivos


def aplicar(c, plan: PlanEscaleras) -> list[Resultado]:
    cab = leer_cabeceras(c, ("Layer", "Composite"))
    compuestos = {_clave(h["name"]): h["attributeId"]["guid"] for h in cab["Composite"]}
    capas = {_clave(h["name"]): int(h["index"]) for h in cab["Layer"]}
    stories = c.tapir("GetStories")["stories"]
    pisos = pisos_de(stories)
    resultados = [Resultado(p, p.guid, p.accion, avisos=list(p.avisos)) for p in [*plan.tramos, *plan.descansos]]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]

    # Cambiar es borrar y volver a crear: nada de lo importado depende de una escalera o de un descanso.
    viejas = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejas, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]

    formas = list(plan.formas)
    for comando, clave, tipo, hacer in (("CreateStairs", "stairsData", TramoPlan, payload_tramo),
                                        ("CreateSlabs", "slabsData", DescansoPlan, payload_descanso)):
        if tipo is DescansoPlan:
            caidas = _caer_a_forma(c, plan, resultados)
            resultados = [r for r in resultados if r.plan.elemento.get("stairUniqueId") not in caidas]
            pendientes = [r for r in pendientes if r.plan.elemento.get("stairUniqueId") not in caidas]
            formas += caidas.values()
        grupo = [r for r in pendientes if isinstance(r.plan, tipo)]
        datos = []
        for r in grupo:
            cota = r.plan.z0 if isinstance(r.plan, TramoPlan) else r.plan.cota
            r.piso, _ = piso_para(r.plan.nivel, cota - float(r.plan.nivel["elevation"]), pisos)
            datos.append(hacer(r.plan, r.piso, compuestos, r.avisos))
        for r, item in zip(grupo, _lote(c, comando, clave, datos, "elements", [pendiente(r.plan) for r in grupo])):
            if (e := _error(item)) is not None:
                r.errores.append(f"{comando}: {e}")
                r.guid = None
            else:
                r.guid = item["elementId"]["guid"]
                r.plan.guid = r.guid

    creados = [r for r in pendientes if r.guid and not r.errores]
    con_capa = [r for r in creados if _clave(r.plan.capa) in capas]
    for r in creados:
        if _clave(r.plan.capa) not in capas:
            r.avisos.append(f"No encuentro la capa «{r.plan.capa}»: se queda en la capa por defecto.")
    for r, item in zip(con_capa, _lote(c, "SetDetailsOfElements", "elementsWithDetails",
                                       [{"elementId": {"guid": r.guid}, "details": {"layerIndex": capas[_clave(r.plan.capa)]}}
                                        for r in con_capa], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa «{r.plan.capa}»: {e}")

    for f in muros._aplicar_formas(c, formas, stories, capas):
        resultados.append(Resultado(f.plan, f.guid, f.accion, f.errores, [*f.plan.avisos, *f.avisos]))
    return resultados


def _caer_a_forma(c, plan: PlanEscaleras, resultados: list[Resultado]) -> dict[str, FormaPlan]:
    """Escaleras cuya línea de paso no coincide con Revit (Archicad cambió la huella) y que traen su cuerpo: se
    borran sus tramos recién creados (y no se crean sus descansos) y van como Forma. Clave: UniqueId de la escalera."""
    nuevos = [r for r in resultados if isinstance(r.plan, TramoPlan) and r.guid and not r.errores
              and r.accion != "sin_cambios" and r.plan.elemento["stairUniqueId"] in plan.respaldos]
    if not nuevos:
        return {}
    caidas: dict[str, FormaPlan] = {}
    for r, v in zip(nuevos, _propiedades(c, [_id(r.guid) for r in nuevos])):
        p = r.plan
        largo = v.get(LINEA_DE_PASO)
        uid = p.elemento["stairUniqueId"]
        if largo is None or _cerca(largo, p.largo, TOLERANCIA_CAJA) or uid in caidas:
            continue
        huella = largo / (p.contrahuellas - 1) if p.contrahuellas > 1 else largo
        forma = plan.respaldos[uid]
        forma.accion = "crear"
        forma.avisos[:] = [f"Archicad no deja fijar la huella desde fuera: con contrahuellas de "
                        f"{(p.z1 - p.z0) / p.contrahuellas * 100:.1f} cm la calcula en {huella * 100:.1f} cm (en Revit "
                        f"{p.huella * 100:.1f} cm). Va como Forma con su cuerpo exacto, sin peldaños editables."]
        caidas[uid] = forma
    # También los tramos y descansos que ya estaban de una importación anterior: la Forma los lleva dentro.
    borrar = [r for r in resultados if r.guid and r.plan.elemento["stairUniqueId"] in caidas]
    if borrar:
        _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in borrar], "executionResults")
    return caidas


# --- comprobar ---------------------------------------------------------------------------------

def _cerca(a: float, b: float, tolerancia: float = TOLERANCIA) -> bool:
    return abs(float(a) - float(b)) <= tolerancia


def _numero(texto: str) -> float | None:
    """Valor de una propiedad de Archicad («4,48», «17», «3,00 m»): el número del principio."""
    limpio = texto.strip().replace(" ", " ").split(" ")[0].replace(",", ".")
    try:
        return float(limpio)
    except ValueError:
        return None


def revisar_tramo(p: TramoPlan, valores: dict[str, float | None], caja: dict | None) -> list[str]:
    fallos = []
    n = valores.get(CONTRAHUELLAS)
    if n is not None and round(n) != p.contrahuellas:
        fallos.append(f"Tiene {round(n)} contrahuellas y en Revit {p.contrahuellas}.")
    largo = valores.get(LINEA_DE_PASO)
    if largo is not None and not _cerca(largo, p.largo, TOLERANCIA_CAJA):
        fallos.append(f"La línea de paso mide {largo:.2f} m y en Revit {p.largo:.2f} m.")
    altura = valores.get(ALTURA)
    if altura is not None and not _cerca(altura, p.z1 - p.z0, TOLERANCIA_CAJA):
        fallos.append(f"Sube {altura:.2f} m y en Revit {p.z1 - p.z0:.2f} m.")
    if caja is not None:
        x0, x1, y0, y1 = p.huella_en_planta
        for nombre, a, b in (("x mínima", caja["xMin"], x0), ("x máxima", caja["xMax"], x1),
                             ("y mínima", caja["yMin"], y0), ("y máxima", caja["yMax"], y1),
                             ("altura más alta", caja["zMax"], p.z1)):
            if not _cerca(a, b, TOLERANCIA_CAJA):
                fallos.append(f"La {nombre} del cuerpo quedó en {float(a):.3f} m y en Revit está en {b:.3f} m.")
    return fallos


def revisar_descanso(p: DescansoPlan, d: dict) -> list[str]:
    fallos = []
    if not _cerca(d["zCoordinate"], p.cota):
        fallos.append(f"La cara superior quedó a {float(d['zCoordinate']):.3f} m y en Revit está a {p.cota:.3f} m.")
    if not _cerca(d["thickness"], p.estructura.espesor):
        fallos.append(f"El espesor es {float(d['thickness']) * 1000:.0f} mm y en Revit {p.estructura.espesor * 1000:.0f} mm.")
    return fallos


def _propiedades(c, ids: list[dict]) -> list[dict[str, float | None]]:
    respuesta = c.tapir("GetPropertyValuesOfElements",
                        {"elements": ids, "properties": [{"propertyId": {"guid": g}} for g in PROPIEDADES]})
    salida = []
    for item in respuesta.get("propertyValuesForElements", []):
        valores: dict[str, float | None] = {}
        if _error(item) is None:
            for g, v in zip(PROPIEDADES, item["propertyValues"]):
                valores[g] = None if _error(v) is not None else _numero(v["propertyValue"]["value"])
        salida.append(valores)
    return salida


def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    """Relee lo creado: contrahuellas, línea de paso, altura y caja de cada tramo; cota y espesor de cada descanso;
    la caja de cada Forma. Clave: id() del resultado."""
    salida: dict[int, list[str]] = {}
    nuevos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    tramos = [r for r in nuevos if isinstance(r.plan, TramoPlan)]
    if tramos:
        ids = [_id(r.guid) for r in tramos]
        cajas = c.tapir("Get3DBoundingBoxes", {"elements": ids}).get("boundingBoxes3D", [])
        valores = _propiedades(c, ids)
        for r, b, v in zip(tramos, cajas, valores):
            salida[id(r)] = revisar_tramo(r.plan, v, None if _error(b) else b["boundingBox3D"])
    descansos = [r for r in nuevos if isinstance(r.plan, DescansoPlan)]
    if descansos:
        detalles = c.tapir("GetDetailsOfElements", {"elements": [_id(r.guid) for r in descansos]}).get("detailsOfElements", [])
        for r, det in zip(descansos, detalles):
            e = _error(det)
            salida[id(r)] = [f"No se pudo releer: {e}"] if e is not None else revisar_descanso(r.plan, det["details"])
    formas = [muros.Resultado(r.plan, r.guid, r.accion) for r in nuevos if isinstance(r.plan, FormaPlan)]
    if formas:
        revision = muros.comprobar(c, formas)
        por_plan = {id(f.plan): revision.get(id(f), ([], None)) for f in formas}
        for r in nuevos:
            if isinstance(r.plan, FormaPlan):
                salida[id(r)] = por_plan[id(r.plan)][0]
    return salida


def comando_de(p) -> str:
    if isinstance(p, FormaPlan):
        return "CreateMorphs"
    if isinstance(p, DescansoPlan):
        return "CreateSlabs"
    return "CreateStairs"


def describir(r: Resultado) -> str:
    p = r.plan
    if isinstance(p, FormaPlan):
        if p.elemento["category"] == "OST_StairsRailing":
            altura = p.elemento.get("height")
            return "Barandilla como Forma (cuerpo exacto)" + (f", {float(altura):.2f} m de alto" if altura else "")
        return "Escalera como Forma (cuerpo exacto)"
    if isinstance(p, DescansoPlan):
        return (f"Descanso como losa, {losas.area_neta(p.contorno):.2f} m², {p.estructura.describir()}, cara superior a "
                f"{p.cota:.2f} m, capa «{p.capa}»")
    return (f"Tramo recto de {p.contrahuellas} contrahuellas de {(p.z1 - p.z0) / p.contrahuellas * 100:.1f} cm y huella "
            f"de {p.huella * 100:.1f} cm, {p.ancho:.2f} m de ancho, de {p.z0:.2f} a {p.z1:.2f} m, capa «{p.capa}»")
