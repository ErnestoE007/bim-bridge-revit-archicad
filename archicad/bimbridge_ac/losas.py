"""Fase 7 · Losas, cielos rasos y cubiertas nativos de Archicad a partir de los de Revit.

Cómo se coloca cada uno (prueba P8, AC29 + Tapir 1.7.1):
- CreateSlabs y CreateRoofs reciben `level` como cota ABSOLUTA del plano de referencia; Tapir calcula el
  desfase respecto al piso que se le da en `floorIndex`.
- Losa: referencia arriba (suelos de Revit, cuya cota es la de la cara superior) o abajo (cielos rasos, cuya
  cota es la de la cara inferior). Los arcos del contorno van con su signo (antihorario positivo); un arco que
  cierra el bucle (del último punto al primero) se manda con `endIndex` = número de puntos, que es el índice
  del punto de cierre que Tapir añade.
- Cubierta por perímetro con todos los bordes a la misma pendiente: multiplano, con el plano inferior a la
  cota base sobre el contorno de Revit (el boceto de Revit ya es la línea del alero) y alero 0.
- Cubierta con un solo borde con pendiente: de un agua, con la línea de giro sobre ese borde y orientada para
  que suba hacia el interior (Archicad sube a la izquierda de inicio→fin).
- Archicad corta los aleros perpendiculares al faldón y Revit a plomo: la cara superior coincide, pero la
  inferior empieza t·sen(α) más adentro. La comprobación de la caja 3D lo descuenta.

Lo demás (losas con pendiente o puntos editados, cubiertas por extrusión o con pendientes distintas) llega como
Forma con el cuerpo exacto (ruta G).

Huecos: los del boceto de Revit, los huecos de suelo/cubierta alojados en el elemento y los patinillos que lo
atraviesan (si su centro cae dentro y su altura cruza el espesor). Un hueco que repite otro ya puesto (misma
caja ±1 mm) no se duplica.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import muros
from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import pendiente
from .estado_mapeo import EstadoMapeo, huella
from .muros import Estructura, FormaPlan, Piso, _error, _id, _lote, piso_para, pisos_de

ETIQUETA = "Losas, cielos rasos y cubiertas"
CATEGORIAS = ("OST_Floors", "OST_Ceilings", "OST_Roofs")
NOMBRE = {"OST_Floors": "Losa", "OST_Ceilings": "Cielo raso", "OST_Roofs": "Cubierta"}
TOLERANCIA = 0.001
TOLERANCIA_CAJA = 0.01     # metros: caja 3D de una cubierta contra la de Revit
ALTURA_NIVEL_MINIMA = 10.0  # levelHeight de la cubierta multiplano: por encima de la cumbrera

Punto = tuple[float, float]


# --- geometría en planta ----------------------------------------------------------------------

@dataclass
class Bucle:
    """Contorno cerrado sin repetir el primer punto. arcos: (inicio, fin, ángulo con signo)."""
    puntos: list[Punto]
    arcos: list[tuple[int, int, float]] = field(default_factory=list)

    @classmethod
    def del_contrato(cls, b: dict) -> "Bucle":
        return cls([(float(p["x"]), float(p["y"])) for p in b["points"]],
                   [(int(a["begIndex"]), int(a["endIndex"]), float(a["arcAngle"])) for a in b.get("arcs", [])])

    @classmethod
    def de_archicad(cls, puntos: list[dict], arcos: list[dict] | None) -> "Bucle":
        """Tapir devuelve el punto de cierre repetido; un arco que acaba en él pasa a acabar en el 0."""
        ps = [(float(p["x"]), float(p["y"])) for p in puntos]
        if len(ps) > 1 and math.dist(ps[0], ps[-1]) < 1e-9:
            ps.pop()
        n = len(ps)
        return cls(ps, [(int(a["begIndex"]) % n, int(a["endIndex"]) % n, float(a["arcAngle"])) for a in arcos or []])

    def area_firmada(self) -> float:
        """Positiva si va en sentido antihorario; los arcos suman o restan su segmento circular."""
        n = len(self.puntos)
        area = sum(self.puntos[i][0] * self.puntos[(i + 1) % n][1] - self.puntos[(i + 1) % n][0] * self.puntos[i][1]
                   for i in range(n)) / 2
        for i, j, angulo in self.arcos:
            cuerda = math.dist(self.puntos[i], self.puntos[j])
            barrido = abs(angulo)
            radio = cuerda / (2 * math.sin(barrido / 2))
            area += math.copysign(radio * radio / 2 * (barrido - math.sin(barrido)), angulo)
        return area

    def discretizado(self, pasos: int = 16) -> list[Punto]:
        """Polígono con los arcos partidos en tramos rectos (para saber si un punto cae dentro)."""
        arcos = {i: (j, a) for i, j, a in self.arcos}
        salida = []
        for i, p in enumerate(self.puntos):
            salida.append(p)
            if i in arcos:
                j, angulo = arcos[i]
                linea = muros.linea_desde_archicad(p, self.puntos[j], angulo)
                c = linea.centro
                a0 = math.atan2(p[1] - c[1], p[0] - c[0])
                for k in range(1, pasos):
                    t = a0 + angulo * k / pasos
                    salida.append((c[0] + linea.radio * math.cos(t), c[1] + linea.radio * math.sin(t)))
        return salida

    def contiene(self, p: Punto) -> bool:
        poli = self.discretizado()
        dentro = False
        for k in range(len(poli)):
            (x1, y1), (x2, y2) = poli[k], poli[(k + 1) % len(poli)]
            if (y1 > p[1]) != (y2 > p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
                dentro = not dentro
        return dentro

    def caja(self) -> tuple[float, float, float, float]:
        poli = self.discretizado()
        xs, ys = [p[0] for p in poli], [p[1] for p in poli]
        return min(xs), min(ys), max(xs), max(ys)

    def centro(self) -> Punto:
        x0, y0, x1, y1 = self.caja()
        return ((x0 + x1) / 2, (y0 + y1) / 2)

    def mismo_que(self, otro: "Bucle") -> bool:
        return all(abs(a - b) <= TOLERANCIA for a, b in zip(self.caja(), otro.caja()))

    def payload(self) -> tuple[list[dict], list[dict]]:
        """(polygonCoordinates, polygonArcs) de Tapir."""
        n = len(self.puntos)
        coords = [_xy(p) for p in self.puntos]
        arcos = [{"begIndex": i, "endIndex": n if j == 0 and i == n - 1 else j, "arcAngle": round(a, 9)}
                 for i, j, a in self.arcos]
        return coords, arcos


def _xy(p: Punto) -> dict:
    return {"x": round(p[0], 6), "y": round(p[1], 6)}


def area_neta(contorno: list[Bucle]) -> float:
    return abs(contorno[0].area_firmada()) - sum(abs(h.area_firmada()) for h in contorno[1:])


def bucle_de_curvas(curvas: list[dict]) -> tuple[Bucle, list[int], list[bool]]:
    """Encadena las curvas de los bordes de una cubierta. Devuelve el bucle, el borde de origen de cada tramo y
    si ese borde se recorrió al revés. Lanza ValueError si no cierran."""
    def pt(d):
        return (float(d["x"]), float(d["y"]))

    pendientes = list(range(len(curvas)))
    orden: list[tuple[int, bool]] = [(pendientes.pop(0), False)]

    def fin(k, invertido):
        c = curvas[k]
        return pt(c["start"] if invertido else c["end"])

    while pendientes:
        f = fin(*orden[-1])
        siguiente = next(((k, False) for k in pendientes if math.dist(pt(curvas[k]["start"]), f) < 1e-4), None) \
            or next(((k, True) for k in pendientes if math.dist(pt(curvas[k]["end"]), f) < 1e-4), None)
        if siguiente is None:
            raise ValueError("los bordes de la cubierta no cierran")
        orden.append(siguiente)
        pendientes.remove(siguiente[0])
    if math.dist(fin(*orden[-1]), pt(curvas[orden[0][0]]["end" if orden[0][1] else "start"])) > 1e-4:
        raise ValueError("los bordes de la cubierta no cierran")
    puntos, arcos = [], []
    for i, (k, invertido) in enumerate(orden):
        c = curvas[k]
        puntos.append(pt(c["end"] if invertido else c["start"]))
        if c["type"] == "arc":
            arcos.append((i, (i + 1) % len(orden), -c["arcAngle"] if invertido else c["arcAngle"]))
    return Bucle(puntos, arcos), [k for k, _ in orden], [inv for _, inv in orden]


# --- plan --------------------------------------------------------------------------------------

@dataclass
class LosaPlan:
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    estructura: Estructura
    contorno: list[Bucle]               # exterior + huecos (los del boceto y los añadidos)
    huecos_añadidos: list[dict]         # elementos de hueco o patinillo que se restan
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def categoria(self) -> str:
        return self.elemento["category"]

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"estructura": self.estructura.describir(), "capa": self.capa,
                                             "huecos": [huella(h) for h in self.huecos_añadidos]}}


@dataclass
class CubiertaPlan:
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    estructura: Estructura
    poligono: Bucle
    pendiente: float
    giro: tuple[Punto, Punto] | None    # de un agua: línea de giro, sube a su izquierda
    huecos: list[Bucle]
    huecos_añadidos: list[dict]
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    categoria = "OST_Roofs"

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"estructura": self.estructura.describir(), "capa": self.capa,
                                             "huecos": [huella(h) for h in self.huecos_añadidos]}}


@dataclass
class PlanLosas:
    losas: list[LosaPlan] = field(default_factory=list)
    cubiertas: list[CubiertaPlan] = field(default_factory=list)
    formas: list[FormaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)    # (UniqueId, nombre, motivo)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def todos(self) -> list:
        return [*self.losas, *self.cubiertas, *self.formas]

    @property
    def hay_cambios(self) -> bool:
        return any(p.accion != "sin_cambios" for p in self.todos)

    def describir(self) -> list[str]:
        lineas = []
        grupos = (("losa", "losas", [p for p in self.losas if p.categoria == "OST_Floors"]),
                  ("cielo raso", "cielos rasos", [p for p in self.losas if p.categoria == "OST_Ceilings"]),
                  ("cubierta", "cubiertas", self.cubiertas))
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            for singular, plural, lista in grupos:
                n = sum(1 for p in lista if p.accion == accion)
                if n:
                    lineas.append(f"{verbo} {n} {singular if n == 1 else plural}")
            n = sum(1 for p in self.formas if p.accion == accion)
            if n:
                lineas.append(f"{verbo} {n} como Forma (con pendiente o forma libre: cuerpo exacto, no editable como losa o cubierta)")
        sin = sum(1 for p in self.todos if p.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} ya coinciden")
        return lineas


def _nombre(e: dict) -> str:
    base = NOMBRE.get(e["category"], e["category"])
    tipo = e.get("typeName")
    if e.get("mark"):
        return f"{base} «{e['mark']}»"
    sufijo = f"id {e['elementId']}" if e.get("elementId") is not None else e["uniqueId"][-8:]
    return f"{base} {tipo} · {sufijo}" if tipo else f"{base} · {sufijo}"


def _accion(estado: EstadoMapeo | None, firma: dict, vivos: set[str]) -> tuple[str, str | None]:
    if estado is None:
        return "crear", None
    guid = estado.guid_de(firma["uniqueId"])
    if guid is None or guid.upper() not in vivos:
        return "crear", None
    return ("sin_cambios" if estado.clasificar(firma) == "sin_cambios" else "actualizar"), guid


def _estructura(e: dict, compuesto_de: dict[str, str]) -> Estructura:
    compuesto = compuesto_de.get(e.get("typeUniqueId", ""))
    return Estructura("compuesto", compuesto, e["thickness"]) if compuesto else Estructura("basico", None, e["thickness"])


def _cota(nivel: dict, desfase: float) -> float:
    return float(nivel["elevation"]) + float(desfase)


def _franja_losa(e: dict, nivel: dict) -> tuple[float, float]:
    """(z inferior, z superior) del espesor de una losa o cielo raso."""
    z = _cota(nivel, e["offset"])
    return (z - e["thickness"], z) if e["referenceFace"] == "top" else (z, z + e["thickness"])


SEPARADOR_PARTE = "#parte"


def separar_islas(bucles: list[Bucle]) -> list[list[Bucle]]:
    """Bucles de un boceto de Revit → [exterior, huecos…] por cada parte suelta. Un bucle es hueco si está dentro de
    un número impar de bucles (dentro de una parte); si no, es el exterior de otra parte. Va primero la parte mayor."""
    def dentro(b: Bucle, otro: Bucle) -> bool:
        (x0, y0, x1, y1), (a0, b0, a1, b1) = b.caja(), otro.caja()
        en_caja = x0 >= a0 - TOLERANCIA and y0 >= b0 - TOLERANCIA and x1 <= a1 + TOLERANCIA and y1 <= b1 + TOLERANCIA
        return otro is not b and en_caja and otro.contiene(b.centro())

    exteriores = [b for b in bucles if sum(dentro(b, o) for o in bucles) % 2 == 0]
    if len(exteriores) <= 1:
        return [bucles]
    exteriores.sort(key=lambda b: -abs(b.area_firmada()))
    islas = [[x] for x in exteriores]
    for b in bucles:
        if b in exteriores:
            continue
        madre = min((x for x in exteriores if dentro(b, x)), key=lambda x: abs(x.area_firmada()), default=None)
        if madre is not None:
            islas[exteriores.index(madre)].append(b)
    return islas


def _huecos_para(e: dict, exterior: Bucle, existentes: list[Bucle], aberturas: list[dict],
                 franja: tuple[float, float] | None) -> tuple[list[Bucle], list[dict]]:
    """Huecos que hay que añadir a este elemento: los alojados en él y los patinillos que lo atraviesan."""
    nuevos, origen = [], []
    for a in aberturas:
        alojado = a.get("hostUniqueId") == e["uniqueId"] and a["category"] in ("OST_FloorOpening", "OST_RoofOpening")
        patinillo = a["category"] == "OST_ShaftOpening" and not a.get("hostUniqueId") and franja is not None
        if not (alojado or patinillo):
            continue
        if patinillo:
            abajo, arriba = a.get("bottomElevation"), a.get("topElevation")
            if abajo is None or arriba is None or not (abajo < franja[1] - TOLERANCIA and arriba > franja[0] + TOLERANCIA):
                continue
        b = Bucle.del_contrato(a["boundary"])
        if not exterior.contiene(b.centro()):
            continue
        if any(b.mismo_que(h) for h in existentes + nuevos):
            continue
        nuevos.append(b)
        origen.append(a)
    return nuevos, origen


def planificar(modelo: dict, config: Configuracion, compuesto_de: dict[str, str],
               estado: EstadoMapeo | None = None, vivos: set[str] | None = None) -> PlanLosas:
    """`compuesto_de`: tipo de Revit → compuesto (etapa de atributos). `vivos`: GUID (mayúsculas) de las losas,
    cubiertas y formas que hay hoy en Archicad."""
    vivos = vivos or set()
    plan = PlanLosas()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    geometrias = modelo.get("geometries") or {}
    elementos = modelo.get("elements") or {}
    aberturas = elementos.get("openings", [])

    for e in [*elementos.get("floors", []), *elementos.get("ceilings", []), *elementos.get("roofs", [])]:
        nombre = _nombre(e)
        uid = e["uniqueId"]
        nivel = niveles.get(e.get("levelUniqueId", ""))
        if nivel is None:
            plan.omitidos.append((uid, nombre, "Su nivel no está en el paquete."))
            continue
        capa, _ = config.capa_para(e["category"], e.get("typeName"))

        if e.get("route", "N") == "G":
            malla = geometrias.get(e.get("geometryKey", ""))
            if malla is None:
                plan.omitidos.append((uid, nombre, "Llega como Forma pero el paquete no trae su cuerpo."))
                continue
            forma = FormaPlan(e, nombre, malla, nivel, capa, "crear")
            forma.accion, forma.guid = _accion(estado, forma.firma, vivos)
            plan.formas.append(forma)
            continue
        if e.get("route", "N") != "N":
            plan.omitidos.append((uid, nombre, f"Ruta {e['route']}: no se crea."))
            continue

        estructura = _estructura(e, compuesto_de)
        if e["category"] == "OST_Roofs":
            cubierta = _planificar_cubierta(e, nombre, nivel, capa, estructura, aberturas, plan)
            if cubierta is not None:
                cubierta.accion, cubierta.guid = _accion(estado, cubierta.firma, vivos)
                plan.cubiertas.append(cubierta)
            continue

        islas = separar_islas([Bucle.del_contrato(b) for b in e["outline"]])
        for i, contorno in enumerate(islas):
            parte, nombre_parte = e, nombre
            if len(islas) > 1:
                # Una losa de Revit con varias partes sueltas: Archicad solo admite un contorno por losa, y los demás
                # bucles iban como huecos fuera de ella («Failed to create new Slab»). Cada parte es una losa.
                parte = {k: v for k, v in e.items() if k != "area"}
                if i > 0:
                    parte["uniqueId"] = f"{uid}{SEPARADOR_PARTE}{i + 1}"
                nombre_parte = f"{nombre} (parte {i + 1} de {len(islas)})"
            nuevos, origen = _huecos_para(e, contorno[0], contorno[1:], aberturas, _franja_losa(e, nivel))
            losa = LosaPlan(parte, nombre_parte, nivel, capa, estructura, contorno + nuevos, origen, "crear")
            losa.accion, losa.guid = _accion(estado, losa.firma, vivos)
            plan.losas.append(losa)
        if len(islas) > 1:
            plan.avisos.append(f"{nombre}: en Revit es una sola losa con {len(islas)} partes separadas; en Archicad "
                               f"son {len(islas)} losas (los parámetros van en la primera).")

    if estado is not None:
        actuales = {e["uniqueId"] for k in ("floors", "ceilings", "roofs") for e in elementos.get(k, [])}
        actuales |= {p.elemento["uniqueId"] for p in plan.losas}
        for uid, entrada in estado.entradas.items():
            if entrada["category"] in CATEGORIAS and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    for p in [*plan.losas, *plan.cubiertas]:
        for a in p.avisos:
            plan.avisos.append(f"{p.nombre}: {a}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} losas o cubiertas importadas antes ya no están en Revit: "
                           "no se borran en Archicad.")
    return plan


def _planificar_cubierta(e: dict, nombre: str, nivel: dict, capa: str, estructura: Estructura,
                         aberturas: list[dict], plan: PlanLosas) -> CubiertaPlan | None:
    bordes = e.get("edges") or []
    try:
        poligono, origen, invertidos = bucle_de_curvas([b["curve"] for b in bordes])
    except ValueError as exc:
        plan.omitidos.append((e["uniqueId"], nombre, f"No se puede dibujar: {exc}."))
        return None
    con_pendiente = [i for i, b in enumerate(bordes) if b.get("definesSlope") and (b.get("slopeAngle") or 0) > 0]
    if not con_pendiente:
        plan.omitidos.append((e["uniqueId"], nombre, "Ningún borde define pendiente: debería ser una losa."))
        return None
    avisos = []
    if any(abs(b.get("overhang") or 0.0) > TOLERANCIA for b in bordes):
        avisos.append("Revit tiene alero en los bordes: el contorno del boceto ya es la línea del alero, así que en "
                      "Archicad va con alero 0 sobre ese contorno.")
    giro = None
    if len(con_pendiente) == 1:
        k = con_pendiente[0]
        tramo = origen.index(k)
        n = len(poligono.puntos)
        a, b = poligono.puntos[tramo], poligono.puntos[(tramo + 1) % n]
        # En un bucle antihorario el interior queda a la izquierda de cada tramo.
        giro = (a, b) if poligono.area_firmada() > 0 else (b, a)
        pendiente = float(bordes[k]["slopeAngle"])
    else:
        pendientes = {round(float(bordes[i]["slopeAngle"]), 4) for i in con_pendiente}
        if len(con_pendiente) != len(bordes) or len(pendientes) != 1:
            plan.omitidos.append((e["uniqueId"], nombre, "Pendientes distintas por borde y sin cuerpo en el paquete."))
            return None
        pendiente = float(bordes[con_pendiente[0]]["slopeAngle"])
    huecos = [Bucle.del_contrato(h) for h in e.get("holes", [])]
    nuevos, de_aberturas = _huecos_para(e, poligono, huecos, aberturas, None)
    return CubiertaPlan(e, nombre, nivel, capa, estructura, poligono, pendiente, giro, huecos + nuevos, de_aberturas,
                        "crear", avisos=avisos)


# --- payloads ----------------------------------------------------------------------------------

def _estructura_payload(est: Estructura, compuestos: dict[str, str], problemas: list[str]) -> dict:
    if est.tipo == "compuesto" and _clave(est.nombre) in compuestos:
        return {"structureType": "Composite", "compositeId": {"guid": compuestos[_clave(est.nombre)]}}
    if est.tipo == "compuesto":
        problemas.append(f"No encuentro el compuesto «{est.nombre}» en Archicad: va como básica del mismo espesor.")
    return {"structureType": "Basic", "thickness": round(est.espesor, 6)}


def _huecos_payload(huecos: list[Bucle]) -> list[dict]:
    salida = []
    for h in huecos:
        coords, arcos = h.payload()
        d = {"polygonOutline": coords}
        if arcos:
            d["polygonArcs"] = arcos
        salida.append(d)
    return salida


def payload_losa(p: LosaPlan, piso: Piso, compuestos: dict[str, str], problemas: list[str]) -> dict:
    e = p.elemento
    coords, arcos = p.contorno[0].payload()
    d = {"floorIndex": piso.indice, "level": round(_cota(p.nivel, e["offset"]), 6),
         "referencePlaneLocation": "Top" if e["referenceFace"] == "top" else "Bottom",
         "polygonCoordinates": coords, **_estructura_payload(p.estructura, compuestos, problemas)}
    if arcos:
        d["polygonArcs"] = arcos
    if len(p.contorno) > 1:
        d["holes"] = _huecos_payload(p.contorno[1:])
    return d


def altura_nivel(p: CubiertaPlan) -> float:
    x0, y0, x1, y1 = p.poligono.caja()
    return max(ALTURA_NIVEL_MINIMA, round(max(x1 - x0, y1 - y0) * math.tan(p.pendiente) + 1.0, 3))


def payload_cubierta(p: CubiertaPlan, piso: Piso, compuestos: dict[str, str], problemas: list[str]) -> dict:
    coords, arcos = p.poligono.payload()
    d = {"floorIndex": piso.indice, "level": round(_cota(p.nivel, p.elemento["baseOffset"]), 6),
         "polygonCoordinates": coords, **_estructura_payload(p.estructura, compuestos, problemas)}
    if arcos:
        d["polygonArcs"] = arcos
    if p.huecos:
        d["holes"] = _huecos_payload(p.huecos)
    if p.giro is None:
        d["eavesOverhang"] = 0.0
        d["levels"] = [{"levelHeight": altura_nivel(p), "levelAngle": round(p.pendiente, 9)}]
    else:
        d["pivotLine"] = {"begCoordinate": _xy(p.giro[0]), "endCoordinate": _xy(p.giro[1])}
        d["angle"] = round(p.pendiente, 9)
    return d


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: LosaPlan | CubiertaPlan | FormaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    piso: Piso | None = None


def leer_vivos(c) -> set[str]:
    vivos = set()
    for tipo in ("Slab", "Roof", "Morph"):
        for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", []):
            vivos.add(e["elementId"]["guid"].upper())
    return vivos


def aplicar(c, plan: PlanLosas) -> list[Resultado]:
    cab = leer_cabeceras(c, ("Layer", "Composite"))
    compuestos = {_clave(h["name"]): h["attributeId"]["guid"] for h in cab["Composite"]}
    capas = {_clave(h["name"]): int(h["index"]) for h in cab["Layer"]}
    stories = c.tapir("GetStories")["stories"]
    pisos = pisos_de(stories)
    resultados = [Resultado(p, p.guid, p.accion, avisos=list(p.avisos)) for p in [*plan.losas, *plan.cubiertas]]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]

    # Cambiar es borrar y volver a crear: nada de lo importado hasta ahora depende de una losa o una cubierta.
    viejas = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejas, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]

    for comando, clave, tipo, hacer in (("CreateSlabs", "slabsData", LosaPlan, payload_losa),
                                        ("CreateRoofs", "roofsData", CubiertaPlan, payload_cubierta)):
        grupo = [r for r in pendientes if isinstance(r.plan, tipo)]
        datos = []
        for r in grupo:
            desfase = r.plan.elemento["offset"] if tipo is LosaPlan else r.plan.elemento["baseOffset"]
            r.piso, _ = piso_para(r.plan.nivel, desfase, pisos)
            datos.append(hacer(r.plan, r.piso, compuestos, r.avisos))
        for r, item in zip(grupo, _lote(c, comando, clave, datos, "elements", [pendiente(r.plan) for r in grupo])):
            if (e := _error(item)) is not None:
                r.errores.append(f"{comando}: {e}")
                r.guid = None
            else:
                r.guid = item["elementId"]["guid"]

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

    for f in muros._aplicar_formas(c, plan.formas, stories, capas):
        resultados.append(Resultado(f.plan, f.guid, f.accion, f.errores, f.avisos))
    return resultados


# --- comprobar ---------------------------------------------------------------------------------

@dataclass
class Medida:
    area_revit: float
    area_archicad: float


def revisar_losa(p: LosaPlan, d: dict) -> tuple[list[str], Medida]:
    fallos = []
    z = _cota(p.nivel, p.elemento["offset"])
    if abs(float(d["zCoordinate"]) - z) > TOLERANCIA:
        cara = "superior" if p.elemento["referenceFace"] == "top" else "inferior"
        fallos.append(f"La cara {cara} quedó a {float(d['zCoordinate']):.3f} m y en Revit está a {z:.3f} m.")
    if abs(float(d["thickness"]) - p.estructura.espesor) > TOLERANCIA:
        origen = f"el compuesto «{p.estructura.nombre}»" if p.estructura.tipo == "compuesto" else "Archicad"
        fallos.append(f"El espesor es {float(d['thickness']) * 1000:.0f} mm ({origen}) y en Revit "
                      f"{p.estructura.espesor * 1000:.0f} mm.")
    leido = [Bucle.de_archicad(d["polygonOutline"], d.get("polygonArcs"))]
    leido += [Bucle.de_archicad(h.get("polygonOutline") or h.get("polygonCoordinates"), h.get("polygonArcs"))
              for h in d.get("holes") or []]
    esperada = p.elemento.get("area")
    if esperada is None:
        esperada = area_neta(p.contorno)
    if len(leido) != len(p.contorno):
        fallos.append(f"Quedó con {len(leido) - 1} huecos y debía tener {len(p.contorno) - 1}.")
    return fallos, Medida(float(esperada), area_neta(leido))


def caja_esperada(p: CubiertaPlan) -> tuple[float, float, float, float, float, float] | None:
    """La caja de Revit con el corte del alero de Archicad: perpendicular al faldón en lugar de a plomo."""
    caja = p.elemento.get("boundingBox")
    if not caja:
        return None
    x0, y0, z0 = caja["min"]["x"], caja["min"]["y"], caja["min"]["z"]
    x1, y1, z1 = caja["max"]["x"], caja["max"]["y"], caja["max"]["z"]
    t, a = p.estructura.espesor, p.pendiente
    z0 += t * math.sin(a) * math.tan(a)
    if p.giro is not None:
        # De un agua: en el borde alto la cara inferior sale t·sen(α) por fuera del contorno.
        (ax, ay), (bx, by) = p.giro
        largo = math.hypot(bx - ax, by - ay)
        dentro = (-(by - ay) / largo, (bx - ax) / largo)
        sale = t * math.sin(a)
        x0 += min(0.0, dentro[0]) * sale
        x1 += max(0.0, dentro[0]) * sale
        y0 += min(0.0, dentro[1]) * sale
        y1 += max(0.0, dentro[1]) * sale
    return x0, x1, y0, y1, z0, z1


def revisar_cubierta(p: CubiertaPlan, d: dict, caja: dict | None) -> list[str]:
    fallos = []
    z = _cota(p.nivel, p.elemento["baseOffset"])
    if abs(float(d["zCoordinate"]) - z) > TOLERANCIA:
        fallos.append(f"La base quedó a {float(d['zCoordinate']):.3f} m y en Revit está a {z:.3f} m.")
    if abs(float(d["thickness"]) - p.estructura.espesor) > TOLERANCIA:
        fallos.append(f"El espesor es {float(d['thickness']) * 1000:.0f} mm y en Revit {p.estructura.espesor * 1000:.0f} mm.")
    esperada = caja_esperada(p)
    if caja is not None and esperada is not None:
        leida = (caja["xMin"], caja["xMax"], caja["yMin"], caja["yMax"], caja["zMin"], caja["zMax"])
        nombres = ("x mínima", "x máxima", "y mínima", "y máxima", "altura más baja", "cumbrera")
        for nombre, a, b in zip(nombres, leida, esperada):
            if abs(a - b) > TOLERANCIA_CAJA:
                fallos.append(f"La {nombre} del cuerpo quedó en {a:.3f} m y con la de Revit debía quedar en {b:.3f} m.")
    return fallos


def comprobar(c, resultados: list[Resultado]) -> dict[int, tuple[list[str], Medida | None]]:
    """Relee lo creado: cota, espesor, área de las losas (±0,5 %) y caja 3D de las cubiertas. Clave: id() del resultado."""
    salida: dict[int, tuple[list[str], Medida | None]] = {}
    nuevos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    nativos = [r for r in nuevos if isinstance(r.plan, (LosaPlan, CubiertaPlan))]
    if nativos:
        ids = [_id(r.guid) for r in nativos]
        detalles = c.tapir("GetDetailsOfElements", {"elements": ids}).get("detailsOfElements", [])
        techos = [r for r in nativos if isinstance(r.plan, CubiertaPlan)]
        cajas = {}
        if techos:
            leidas = c.tapir("Get3DBoundingBoxes", {"elements": [_id(r.guid) for r in techos]}).get("boundingBoxes3D", [])
            cajas = {id(r): (None if _error(b) else b["boundingBox3D"]) for r, b in zip(techos, leidas)}
        for r, det in zip(nativos, detalles):
            if (e := _error(det)) is not None:
                salida[id(r)] = ([f"No se pudo releer: {e}"], None)
            elif isinstance(r.plan, LosaPlan):
                salida[id(r)] = revisar_losa(r.plan, det["details"])
            else:
                salida[id(r)] = (revisar_cubierta(r.plan, det["details"], cajas.get(id(r))), None)
    formas = [muros.Resultado(r.plan, r.guid, r.accion) for r in nuevos if isinstance(r.plan, FormaPlan)]
    if formas:
        revision = muros.comprobar(c, formas)
        por_plan = {id(f.plan): revision.get(id(f), ([], None)) for f in formas}
        for r in nuevos:
            if isinstance(r.plan, FormaPlan):
                salida[id(r)] = (por_plan[id(r.plan)][0], None)
    return salida


def describir(r: Resultado) -> str:
    p = r.plan
    if isinstance(p, FormaPlan):
        return "Como Forma (cuerpo exacto de Revit)"
    huecos = len(p.huecos_añadidos)
    extra = f", {huecos} hueco{'s' if huecos != 1 else ''} de patinillo o de suelo añadido{'s' if huecos != 1 else ''}" \
        if huecos else ""
    if isinstance(p, LosaPlan):
        return (f"{area_neta(p.contorno):.2f} m², {p.estructura.describir()}, "
                f"cara {'superior' if p.elemento['referenceFace'] == 'top' else 'inferior'} a "
                f"{_cota(p.nivel, p.elemento['offset']):.2f} m{extra}, capa «{p.capa}»")
    forma = "de un agua" if p.giro else "a varias aguas"
    return (f"Cubierta {forma} a {math.degrees(p.pendiente):.1f}°, base a {_cota(p.nivel, p.elemento['baseOffset']):.2f} m, "
            f"{p.estructura.describir()}{extra}, capa «{p.capa}»")
