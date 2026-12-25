"""Fase 5 · Muros nativos de Archicad a partir de los muros de Revit.

Cómo se coloca cada muro (prueba P4):
- En Archicad se dibuja siempre con `referenceLineLocation: Outside` y desfase 0: la línea de
  referencia es la cara exterior y el cuerpo queda a la izquierda del sentido inicio→fin.
- De Revit llega la línea de ubicación (`WALL_KEY_REF_PARAM`), el ancho, las capas del tipo y la
  normal exterior (`Wall.Orientation`). Con eso se calcula la cara exterior y se recorre con el
  exterior a la derecha. `flipped` no se usa: la normal ya dice dónde está el exterior.
- Los curvos llevan `arcAngle` con signo (antihorario positivo), igual que el contrato.

Estructura, en este orden: el favorito mapeado en config/type_to_favorite.json si existe en
Archicad; si no, el compuesto creado en la etapa de atributos; si no, un muro básico del ancho
de Revit. Capa: la regla de config/layers.json.

Muros apilados: se crea un muro por miembro. Muros cortina: una Forma con el cuerpo exacto
(Tapir no crea muros cortina).

Lo que no se puede resolver hasta aplicar (índices de piso, compuestos y capas recién creados)
se busca justo antes de enviar, por nombre.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import SinRespuesta, pendiente
from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo

TOLERANCIA = 0.001          # metros: posición, altura y espesor (criterio del plan)
TOLERANCIA_ANGULO = 1e-4    # radianes
CATEGORIA = "OST_Walls"
ETIQUETA = "Muros"

NOMBRE_LINEA = {
    "WallCenterline": "eje del muro",
    "CoreCenterline": "eje del núcleo",
    "FinishFaceExterior": "cara de acabado exterior",
    "FinishFaceInterior": "cara de acabado interior",
    "CoreFaceExterior": "cara exterior del núcleo",
    "CoreFaceInterior": "cara interior del núcleo",
}

Punto = tuple[float, float]


# --- geometría en planta ----------------------------------------------------------------------

def _p(d: dict) -> Punto:
    return (float(d["x"]), float(d["y"]))


def _dist(a: Punto, b: Punto) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _unitario(v: Punto) -> Punto:
    n = math.hypot(*v)
    if n < 1e-12:
        raise ValueError("la normal exterior del muro es nula")
    return (v[0] / n, v[1] / n)


@dataclass
class Linea:
    """Línea de referencia del muro en Archicad: la cara exterior, recorrida con el exterior a la derecha."""
    beg: Punto
    end: Punto
    angulo: float = 0.0           # arcAngle de Archicad; 0 = recto
    centro: Punto | None = None
    radio: float | None = None

    @property
    def es_arco(self) -> bool:
        return self.angulo != 0.0

    def distancia_hacia_dentro(self, p: Punto) -> float:
        """Distancia de p a la cara exterior, positiva hacia el interior del muro (a la izquierda)."""
        if not self.es_arco:
            dx, dy = self.end[0] - self.beg[0], self.end[1] - self.beg[1]
            largo = math.hypot(dx, dy)
            return ((p[0] - self.beg[0]) * -dy + (p[1] - self.beg[1]) * dx) / largo
        r = _dist(self.centro, p)
        # Antihorario: el exterior mira hacia fuera del centro, así que el interior está hacia el centro.
        return self.radio - r if self.angulo > 0 else r - self.radio

    def largo_a(self, profundidad: float) -> float:
        """Largo de la línea paralela a la cara exterior, a esa profundidad hacia el interior."""
        if not self.es_arco:
            return _dist(self.beg, self.end)
        r = self.radio - profundidad if self.angulo > 0 else self.radio + profundidad
        return abs(self.angulo) * r


def linea_desde_archicad(beg: Punto, end: Punto, angulo: float) -> Linea:
    """Reconstruye centro y radio de un muro de Archicad a partir de la cuerda y el ángulo."""
    if abs(angulo) < 1e-9:
        return Linea(beg, end)
    cuerda = _dist(beg, end)
    radio = cuerda / (2 * math.sin(abs(angulo) / 2))
    medio = ((beg[0] + end[0]) / 2, (beg[1] + end[1]) / 2)
    # Del punto medio de la cuerda al centro: a la izquierda si el arco es antihorario.
    h = math.sqrt(max(radio * radio - (cuerda / 2) ** 2, 0.0))
    ux, uy = (end[0] - beg[0]) / cuerda, (end[1] - beg[1]) / cuerda
    signo = 1.0 if angulo > 0 else -1.0
    # Arcos de más de 180°: el centro queda al otro lado de la cuerda.
    if abs(angulo) > math.pi:
        signo = -signo
    centro = (medio[0] - uy * h * signo, medio[1] + ux * h * signo)
    return Linea(beg, end, angulo, centro, radio)


def invertir_arco(linea: Linea, espesor: float) -> Linea:
    """Arco horario → el mismo cuerpo con un arco antihorario.

    Archicad no guarda arcos de muro horarios: les da la vuelta (inicio y fin cambiados, ángulo positivo)
    sin voltear el muro, así que el cuerpo acaba al otro lado de la línea (visto el 17-oct-2026 en AC 29).
    El cuerpo de un arco horario con el exterior a la derecha va hacia fuera del centro, del radio r al r+e.
    Recorriendo la cara de radio r+e en sentido antihorario, con la línea en «Outside», el cuerpo queda a
    la izquierda (hacia el centro) y ocupa lo mismo; lo que cambia es el orden de las capas.
    """
    c, radio = linea.centro, linea.radio + espesor
    a_ini = math.atan2(linea.end[1] - c[1], linea.end[0] - c[0])
    a_fin = math.atan2(linea.beg[1] - c[1], linea.beg[0] - c[0])
    beg = (c[0] + radio * math.cos(a_ini), c[1] + radio * math.sin(a_ini))
    end = (c[0] + radio * math.cos(a_fin), c[1] + radio * math.sin(a_fin))
    return Linea(beg, end, -linea.angulo, c, radio)


def capas_exterior_a_interior(tipo: dict | None) -> list[dict]:
    return [c for c in (tipo or {}).get("layers", []) if c["thickness"] > 0]


def desfase_exterior(muro: dict, tipo: dict | None) -> tuple[float, str | None]:
    """Distancia de la línea de ubicación de Revit a la cara exterior (hacia el exterior) y un aviso si lo hay."""
    ancho = muro["width"]
    linea = muro["locationLine"]
    if linea == "WallCenterline":
        return ancho / 2, None
    if linea == "FinishFaceExterior":
        return 0.0, None
    if linea == "FinishFaceInterior":
        return ancho, None
    capas = capas_exterior_a_interior(tipo)
    nucleo = [i for i, c in enumerate(capas) if c["isCore"]]
    if not nucleo:
        equivalente = {"CoreCenterline": ancho / 2, "CoreFaceExterior": 0.0, "CoreFaceInterior": ancho}[linea]
        return equivalente, f"Sin capas de núcleo: la {NOMBRE_LINEA[linea]} se toma como la cara o el eje equivalente."
    exterior = sum(c["thickness"] for c in capas[:nucleo[0]])
    grueso = sum(c["thickness"] for c in capas[nucleo[0]:nucleo[-1] + 1])
    return {"CoreCenterline": exterior + grueso / 2, "CoreFaceExterior": exterior,
            "CoreFaceInterior": exterior + grueso}[linea], None


def linea_exterior(curva: dict, desfase: float, normal: dict) -> Linea:
    """Cara exterior en planta, recorrida con el exterior a la derecha (regla P4)."""
    n = _unitario(_p(normal))
    if curva["type"] == "line":
        a, b = _p(curva["start"]), _p(curva["end"])
        a = (a[0] + n[0] * desfase, a[1] + n[1] * desfase)
        b = (b[0] + n[0] * desfase, b[1] + n[1] * desfase)
        derecha = (b[1] - a[1], -(b[0] - a[0]))
        if derecha[0] * n[0] + derecha[1] * n[1] < 0:
            a, b = b, a
        return Linea(a, b)

    c = _p(curva["center"])
    s = _p(curva["start"])
    angulo = float(curva["arcAngle"])
    a0 = math.atan2(s[1] - c[1], s[0] - c[0])
    medio = a0 + angulo / 2
    hacia_fuera = math.cos(medio) * n[0] + math.sin(medio) * n[1] > 0
    radio = curva["radius"] + desfase if hacia_fuera else curva["radius"] - desfase
    if radio <= TOLERANCIA:
        raise ValueError("el radio de la cara exterior queda nulo o negativo")
    p0 = (c[0] + radio * math.cos(a0), c[1] + radio * math.sin(a0))
    p1 = (c[0] + radio * math.cos(a0 + angulo), c[1] + radio * math.sin(a0 + angulo))
    # Recorrido antihorario: la derecha mira hacia fuera del centro.
    if (angulo > 0) != hacia_fuera:
        p0, p1, angulo = p1, p0, -angulo
    return Linea(p0, p1, angulo, c, radio)


# --- pisos -----------------------------------------------------------------------------------

@dataclass
class Piso:
    indice: int
    nombre: str
    cota: float


def piso_para(nivel: dict, desfase: float, pisos: list[Piso]) -> tuple[Piso, float]:
    """Piso de Archicad donde va un elemento de ese nivel de Revit, y su desfase respecto a ese piso."""
    if not pisos:
        raise ValueError("Archicad no tiene pisos")
    cota = nivel["elevation"] + desfase
    if nivel.get("isBuildingStory"):
        mismo = next((p for p in pisos if _clave(p.nombre) == _clave(nivel["name"])), None)
        if mismo is not None:
            return mismo, cota - mismo.cota
    debajo = [p for p in pisos if p.cota <= cota + TOLERANCIA]
    piso = max(debajo, key=lambda p: p.cota) if debajo else min(pisos, key=lambda p: p.cota)
    return piso, cota - piso.cota


def pisos_de(stories: list[dict]) -> list[Piso]:
    return [Piso(int(s["index"]), s["name"], float(s["level"])) for s in stories]


# --- plan ------------------------------------------------------------------------------------

@dataclass
class Estructura:
    tipo: str                 # "favorito" | "compuesto" | "basico"
    nombre: str | None
    espesor: float            # el de Revit

    def describir(self) -> str:
        if self.tipo == "favorito":
            return f"favorito «{self.nombre}»"
        if self.tipo == "compuesto":
            return f"compuesto «{self.nombre}»"
        return f"básico de {self.espesor * 1000:.0f} mm"


@dataclass
class MuroPlan:
    elemento: dict
    nombre: str
    linea: Linea
    nivel: dict
    altura: float
    tope: tuple[dict, float] | None      # (nivel superior de Revit, desfase superior)
    estructura: Estructura
    capa: str
    capas_revit: list[float]             # espesores del exterior al interior, para comprobar el orden
    accion: str                          # "crear" | "actualizar" | "sin_cambios"
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def firma(self) -> dict:
        """Lo que decide si hay que tocar el muro: el elemento de Revit más cómo se traduce."""
        return {**self.elemento, "destino": {"estructura": self.estructura.describir(), "capa": self.capa}}


@dataclass
class FormaPlan:
    """Muro cortina: Forma con el cuerpo exacto."""
    elemento: dict
    nombre: str
    malla: dict
    nivel: dict
    capa: str
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"malla": self.malla, "capa": self.capa}}


@dataclass
class PlanMuros:
    muros: list[MuroPlan] = field(default_factory=list)
    formas: list[FormaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)    # (UniqueId, nombre, motivo)
    eliminados: list[tuple[str, str]] = field(default_factory=list)       # (UniqueId, GUID de Archicad)
    apilados: dict[str, int] = field(default_factory=dict)                # nombre del apilado → miembros
    avisos: list[str] = field(default_factory=list)

    @property
    def todos(self) -> list[MuroPlan | FormaPlan]:
        return [*self.muros, *self.formas]

    @property
    def hay_cambios(self) -> bool:
        return any(m.accion != "sin_cambios" for m in self.todos)

    def describir(self) -> list[str]:
        def cuenta(accion: str, lista) -> int:
            return sum(1 for m in lista if m.accion == accion)

        lineas = []
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            n = cuenta(accion, self.muros)
            if n:
                lineas.append(f"{verbo} {n} muro{'s' if n != 1 else ''}")
            n = cuenta(accion, self.formas)
            if n:
                lineas.append(f"{verbo} {n} muro{'s' if n != 1 else ''} cortina como Forma (cuerpo exacto, no editable como muro cortina)")
        sin = cuenta("sin_cambios", self.todos)
        if sin:
            lineas.append(f"{sin} ya coinciden")
        for nombre, n in self.apilados.items():
            lineas.append(f"El apilado «{nombre}» se parte en {n} muros, uno por miembro")
        return lineas


def _nombre(m: dict) -> str:
    tipo = m.get("typeName") or "Muro"
    if m.get("mark"):
        return f"{tipo} «{m['mark']}»"
    if m.get("elementId") is not None:
        return f"{tipo} · id {m['elementId']}"
    return f"{tipo} · {m['uniqueId'][-8:]}"


def elegir_estructura(muro: dict, tipo: dict | None, config: Configuracion, favoritos: list[str],
                      compuesto_de: dict[str, str]) -> tuple[Estructura, str | None]:
    aviso = None
    favorito, por_defecto = config.favorito_para(CATEGORIA, muro.get("typeName", ""), muro.get("familyName"))
    if favorito and not por_defecto:
        existe = next((f for f in favoritos if _clave(f) == _clave(favorito)), None)
        if existe is not None:
            return Estructura("favorito", existe, muro["width"]), None
        aviso = f"El favorito «{favorito}» no existe en Archicad"
    compuesto = compuesto_de.get(muro.get("typeUniqueId", ""))
    if compuesto:
        return Estructura("compuesto", compuesto, muro["width"]), aviso and aviso + f": uso el compuesto «{compuesto}»."
    return Estructura("basico", None, muro["width"]), aviso and aviso + ": uso un muro básico del mismo ancho."


def _accion(estado: EstadoMapeo | None, firma: dict, vivos: set[str]) -> tuple[str, str | None]:
    if estado is None:
        return "crear", None
    guid = estado.guid_de(firma["uniqueId"])
    if guid is None or guid.upper() not in vivos:
        return "crear", None
    return ("sin_cambios" if estado.clasificar(firma) == "sin_cambios" else "actualizar"), guid


def planificar(modelo: dict, config: Configuracion, favoritos: list[str], compuesto_de: dict[str, str],
               estado: EstadoMapeo | None = None, vivos: set[str] | None = None,
               invertir_compuesto: Callable[[str], str | None] | None = None) -> PlanMuros:
    """`favoritos`: favoritos de muro de Archicad. `compuesto_de`: tipo de Revit → compuesto (etapa de atributos).
    `vivos`: GUID (en mayúsculas) de los muros y formas que hay hoy en Archicad.
    `invertir_compuesto`: nombre de un compuesto → nombre de su copia con las capas al revés (que la etapa de
    atributos creará), para los muros curvos que Archicad tiene que dibujar en sentido contrario."""
    vivos = vivos or set()
    plan = PlanMuros()
    tipos = {t["uniqueId"]: t for t in modelo.get("types", [])}
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    geometrias = modelo.get("geometries") or {}
    muros = (modelo.get("elements") or {}).get("walls", [])
    miembros: dict[str, int] = {}
    for m in muros:
        if m["kind"] == "StackedMember" and m.get("stackedParentUniqueId"):
            miembros[m["stackedParentUniqueId"]] = miembros.get(m["stackedParentUniqueId"], 0) + 1

    for m in muros:
        nombre = _nombre(m)
        uid = m["uniqueId"]
        if m["kind"] == "Stacked":
            if miembros.get(uid):
                plan.apilados[nombre] = miembros[uid]
            else:
                plan.omitidos.append((uid, nombre, "Muro apilado sin miembros en el paquete."))
            continue
        nivel = niveles.get(m.get("levelUniqueId", ""))
        if nivel is None:
            plan.omitidos.append((uid, nombre, "Su nivel no está en el paquete."))
            continue
        capa, _ = config.capa_para(CATEGORIA, m.get("typeName"))

        if m["kind"] == "Curtain" or m.get("route") == "G":
            malla = geometrias.get(m.get("geometryKey", ""))
            if malla is None:
                plan.omitidos.append((uid, nombre, "Muro cortina sin cuerpo en el paquete."))
                continue
            forma = FormaPlan(m, nombre, malla, nivel, capa, "crear")
            forma.accion, forma.guid = _accion(estado, forma.firma, vivos)
            plan.formas.append(forma)
            continue
        if m.get("route", "N") != "N":
            plan.omitidos.append((uid, nombre, f"Ruta {m['route']}: no se crea como muro."))
            continue

        tipo = tipos.get(m.get("typeUniqueId", ""))
        avisos = []
        try:
            desfase, aviso = desfase_exterior(m, tipo)
            linea = linea_exterior(m["locationCurve"], desfase, m["orientation"])
        except ValueError as exc:
            plan.omitidos.append((uid, nombre, f"No se puede situar: {exc}."))
            continue
        if aviso:
            avisos.append(aviso)
        estructura, aviso = elegir_estructura(m, tipo, config, favoritos, compuesto_de)
        if aviso:
            avisos.append(aviso)
        tope = None
        if m["heightSource"] == "topConstraint" and m.get("topLevelUniqueId") in niveles:
            tope = (niveles[m["topLevelUniqueId"]], m.get("topOffset", 0.0))
        if m["heightSource"] == "geometry":
            avisos.append("Unido a cubierta o losa en Revit: va con altura fija (la Z más alta); la unión no se traslada.")
        capas = [c["thickness"] for c in capas_exterior_a_interior(tipo)] if estructura.tipo == "compuesto" else []
        if linea.es_arco and linea.angulo < 0:
            # Archicad dibuja el muro desde la otra cara: su primera capa queda donde Revit tiene la última.
            linea = invertir_arco(linea, estructura.espesor)
            invertido = invertir_compuesto(estructura.nombre) if invertir_compuesto and estructura.tipo == "compuesto" \
                and capas != capas[::-1] else None
            if invertido:
                # Desde la línea de Archicad (la cara interior de Revit), las capas van del interior al exterior.
                estructura = Estructura("compuesto", invertido, estructura.espesor)
                capas = capas[::-1]
            elif len(capas) > 1 and capas != capas[::-1] or estructura.tipo == "favorito":
                avisos.append("Muro curvo con el exterior de Revit en la cara cóncava: Archicad lo dibuja desde la "
                              "otra cara, así que el orden de las capas puede quedar al revés.")
        muro = MuroPlan(m, nombre, linea, nivel, m["height"], tope, estructura, capa, capas, "crear", avisos=avisos)
        muro.accion, muro.guid = _accion(estado, muro.firma, vivos)
        plan.muros.append(muro)

    if estado is not None:
        actuales = {m["uniqueId"] for m in muros}
        for uid, entrada in estado.entradas.items():
            if entrada["category"] == CATEGORIA and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    # El mismo aviso en varios muros (un favorito que falta, por ejemplo) se dice una vez.
    por_texto: dict[str, list[str]] = {}
    for m in plan.muros:
        for a in m.avisos:
            por_texto.setdefault(a, []).append(m.nombre)
    for texto, nombres in por_texto.items():
        plan.avisos.append(f"{nombres[0]}: {texto}" if len(nombres) == 1 else f"{texto} ({len(nombres)} muros)")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} muros importados antes ya no están en Revit: no se borran en Archicad.")
    return plan


# --- payloads --------------------------------------------------------------------------------

def _xy(p: Punto) -> dict:
    return {"x": round(p[0], 6), "y": round(p[1], 6)}


def _id(guid: str) -> dict:
    return {"elementId": {"guid": guid}}


@dataclass
class Resuelto:
    """Un muro con todo lo que Archicad necesita: piso, capa, compuesto y enlace superior."""
    muro: MuroPlan
    piso: Piso
    desfase_base: float
    capa_indice: int | None
    geometria: dict                      # campos de geometría y estructura comunes a crear y modificar
    favorito: str | None
    tope: dict | None                    # {"relativeTopStory", "topOffset"} o None
    problemas: list[str] = field(default_factory=list)


def resolver(plan: PlanMuros, stories: list[dict], compuestos: dict[str, str], capas: dict[str, int]) -> list[Resuelto]:
    """`compuestos`: nombre normalizado → GUID. `capas`: nombre normalizado → índice."""
    pisos = pisos_de(stories)
    resueltos = []
    for m in plan.muros:
        if m.accion == "sin_cambios":
            continue
        problemas = []
        piso, desfase = piso_para(m.nivel, m.elemento["baseOffset"], pisos)
        g = {"begCoordinate": _xy(m.linea.beg), "endCoordinate": _xy(m.linea.end),
             "height": round(m.altura, 6), "referenceLineLocation": "Outside", "offset": 0.0}
        if m.linea.es_arco:
            g["arcAngle"] = round(m.linea.angulo, 9)
        favorito = None
        est = m.estructura
        if est.tipo == "favorito":
            favorito = est.nombre
        elif est.tipo == "compuesto" and _clave(est.nombre) in compuestos:
            g["structureType"] = "Composite"
            g["compositeId"] = {"guid": compuestos[_clave(est.nombre)]}
        else:
            if est.tipo == "compuesto":
                problemas.append(f"No encuentro el compuesto «{est.nombre}» en Archicad: va como muro básico.")
            g["structureType"] = "Basic"
            g["thickness"] = round(est.espesor, 6)

        tope = None
        if m.tope is not None:
            nivel_sup, desfase_sup = m.tope
            piso_sup, desfase_sup_ac = piso_para(nivel_sup, desfase_sup, pisos)
            salto = piso_sup.indice - piso.indice
            altura_enlazada = piso_sup.cota + desfase_sup_ac - (piso.cota + desfase)
            if salto >= 1 and abs(altura_enlazada - m.altura) <= TOLERANCIA:
                tope = {"relativeTopStory": salto, "topOffset": round(desfase_sup_ac, 6)}
            else:
                problemas.append(f"No se puede enlazar al piso «{nivel_sup['name']}»: va con altura fija.")
        resueltos.append(Resuelto(m, piso, desfase, capas.get(_clave(m.capa)), g, favorito, tope, problemas))
    return resueltos


def payload_crear(r: Resuelto) -> dict:
    datos = dict(r.geometria, floorIndex=r.piso.indice, zCoordinate=round(r.desfase_base, 6))
    if r.favorito:
        datos["favoriteName"] = r.favorito
    return datos


def payload_modificar(r: Resuelto) -> dict:
    datos = dict(r.geometria, bottomOffset=round(r.desfase_base, 6))
    if not r.muro.linea.es_arco:
        datos["arcAngle"] = 0.0
    datos["elementId"] = {"guid": r.muro.guid}
    return datos


def cuerpo_forma(malla: dict) -> dict:
    """Cuerpo de CreateMorphs: los vértices van en coordenadas del modelo, con el punto base en el origen."""
    return {
        "bodyType": "Solid" if malla.get("isClosed") else "Surface",
        "isClosed": bool(malla.get("isClosed")),
        "edgeDefault": "SoftHidden",
        "vertices": [{"x": round(v["x"], 6), "y": round(v["y"], 6), "z": round(v["z"], 6)} for v in malla["vertices"]],
        "polygons": [{"vertexIds": list(cara)} for cara in malla["faces"]],
    }


def caja_malla(malla: dict) -> tuple[float, float, float, float, float, float]:
    xs = [v["x"] for v in malla["vertices"]]
    ys = [v["y"] for v in malla["vertices"]]
    zs = [v["z"] for v in malla["vertices"]]
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


# --- aplicar ---------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: MuroPlan | FormaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    resuelto: Resuelto | None = None


def _error(item: dict) -> str | None:
    if isinstance(item, dict) and "error" in item:
        return item["error"].get("message", "error de Archicad")
    if isinstance(item, dict) and item.get("success") is False:
        return item.get("error", {}).get("message", "error de Archicad")
    return None


# Tope de cada llamada por lotes. Con la Casa Larrea (84 sanitarios y muebles, 14 MB de mallas) una sola llamada
# CreateMorphs tardó 150 s: más que el tiempo de espera de la paleta (120 s), y si se corta se pierde el lote
# entero. Partido en trozos, cada llamada dura segundos y un fallo solo afecta a su trozo.
MAX_ELEMENTOS_LOTE = 200
MAX_PESO_LOTE = 40_000          # vértices + polígonos de las Formas de un trozo


def _peso(item: dict) -> int:
    cuerpo = item.get("body") if isinstance(item.get("body"), dict) else item     # CreateMorphs: {"body": {…}}
    return 1 + len(cuerpo.get("vertices", ())) + len(cuerpo.get("polygons", ()))


def trozos(items: list[dict], max_elementos: int = MAX_ELEMENTOS_LOTE, max_peso: int = MAX_PESO_LOTE):
    """Parte una lista de elementos en trozos de como mucho `max_elementos` y `max_peso` (uno solo puede pasarse)."""
    trozo: list[dict] = []
    peso = 0
    for item in items:
        p = _peso(item)
        if trozo and (len(trozo) >= max_elementos or peso + p > max_peso):
            yield trozo
            trozo, peso = [], 0
        trozo.append(item)
        peso += p
    if trozo:
        yield trozo


def _lote(c, comando: str, clave_entrada: str, items: list[dict], clave_salida: str,
          registros: list[dict] | None = None) -> list[dict]:
    """Un comando por lotes, en trozos (ver MAX_PESO_LOTE). Si Archicad rechaza un trozo entero, el error vale para
    cada elemento de ese trozo; los demás siguen. Con `registros` (uno por elemento, ver diario.pendiente), lo que se
    crea queda anotado al momento en el diario: si la importación se corta, la siguiente no lo repite."""
    diario = getattr(c, "diario", None) if registros is not None else None
    salida_total: list[dict] = []
    for trozo in trozos(items):
        try:
            numero = None
            if diario is not None:
                inicio = len(salida_total)
                numero = diario.creando(c, comando, registros[inicio:inicio + len(trozo)])
            respuesta = c.tapir(comando, {clave_entrada: trozo})
        except ErrorBimBridge as exc:
            if numero is not None and not isinstance(exc, SinRespuesta):
                diario.creados(numero, [])
            salida_total += [{"error": {"code": 0, "message": str(exc)}} for _ in trozo]
            continue
        salida = respuesta.get(clave_salida, [])[:len(trozo)]
        salida_total += salida + [{"error": {"code": 0, "message": "Archicad no devolvió resultado"}}] * (len(trozo) - len(salida))
        if numero is not None:
            diario.creados(numero, [_guid_creado(e) for e in salida])
    return salida_total


def _guid_creado(item: dict) -> str | None:
    if _error(item) is not None:
        return None
    return next((item[k]["guid"] for k in ("elementId", "navigatorItemId", "databaseId") if k in item), None)


def leer_favoritos(c) -> list[str]:
    return c.tapir("GetFavoritesByType", {"elementType": "Wall"}).get("favorites", [])


def leer_vivos(c) -> set[str]:
    vivos = set()
    for tipo in ("Wall", "Morph"):
        for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", []):
            vivos.add(e["elementId"]["guid"].upper())
    return vivos


def aplicar(c, plan: PlanMuros) -> list[Resultado]:
    """Crea y actualiza muros y formas. Devuelve un resultado por elemento tocado (los que ya coincidían, también)."""
    cab = leer_cabeceras(c, ("Layer", "Composite"))
    compuestos = {_clave(h["name"]): h["attributeId"]["guid"] for h in cab["Composite"]}
    capas = {_clave(h["name"]): int(h["index"]) for h in cab["Layer"]}
    stories = c.tapir("GetStories")["stories"]
    resueltos = resolver(plan, stories, compuestos, capas)
    resultados: dict[int, Resultado] = {}
    for r in resueltos:
        resultados[id(r.muro)] = Resultado(r.muro, r.muro.guid, r.muro.accion, avisos=r.muro.avisos + r.problemas,
                                           resuelto=r)

    # 1. Muros nuevos.
    nuevos = [r for r in resueltos if r.muro.accion == "crear"]
    for r, item in zip(nuevos, _lote(c, "CreateWalls", "wallsData", [payload_crear(r) for r in nuevos], "elements",
                                    [pendiente(r.muro) for r in nuevos])):
        res = resultados[id(r.muro)]
        if (e := _error(item)) is not None:
            res.errores.append(f"CreateWalls: {e}")
        else:
            res.guid = item["elementId"]["guid"]

    # 2. Muros cambiados: primero el favorito (solo ajustes), después la geometría.
    cambiados = [r for r in resueltos if r.muro.accion == "actualizar"]
    con_favorito = [r for r in cambiados if r.favorito]
    for r, item in zip(con_favorito, _lote(c, "ApplyFavoritesToElements", "favoritesToApply",
                                           [{"elementId": {"guid": r.muro.guid}, "favorite": r.favorito} for r in con_favorito],
                                           "executionResults")):
        if (e := _error(item)) is not None:
            resultados[id(r.muro)].errores.append(f"ApplyFavoritesToElements: {e}")
    for r, item in zip(cambiados, _lote(c, "ModifyWalls", "wallsWithDetails", [payload_modificar(r) for r in cambiados],
                                        "executionResults")):
        if (e := _error(item)) is not None:
            resultados[id(r.muro)].errores.append(f"ModifyWalls: {e}")

    # 3. Piso y capa.
    listos = [r for r in resueltos if resultados[id(r.muro)].guid and not resultados[id(r.muro)].errores]
    detalles = []
    for r in listos:
        d = {"floorIndex": r.piso.indice}
        if r.capa_indice is not None:
            d["layerIndex"] = r.capa_indice
        else:
            resultados[id(r.muro)].avisos.append(f"No encuentro la capa «{r.muro.capa}»: se queda en la capa por defecto.")
        detalles.append({"elementId": {"guid": resultados[id(r.muro)].guid}, "details": d})
    for r, item in zip(listos, _lote(c, "SetDetailsOfElements", "elementsWithDetails", detalles, "executionResults")):
        if (e := _error(item)) is not None:
            resultados[id(r.muro)].errores.append(f"SetDetailsOfElements: {e}")

    # 4. Enlace superior al piso de Revit (después de fijar la altura, que lo quita).
    enlazados = [r for r in listos if r.tope]
    for r, item in zip(enlazados, _lote(c, "ModifyWalls", "wallsWithDetails",
                                        [dict(r.tope, elementId={"guid": resultados[id(r.muro)].guid}) for r in enlazados],
                                        "executionResults")):
        if (e := _error(item)) is not None:
            resultados[id(r.muro)].avisos.append(f"No se pudo enlazar al piso superior ({e}): queda con altura fija.")

    lista = [resultados[id(r.muro)] for r in resueltos]
    lista += [Resultado(m, m.guid, "sin_cambios", avisos=list(m.avisos)) for m in plan.muros if m.accion == "sin_cambios"]
    lista += _aplicar_formas(c, plan.formas, stories, capas)
    return lista


def _aplicar_formas(c, formas: list[FormaPlan], stories: list[dict], capas: dict[str, int]) -> list[Resultado]:
    pisos = pisos_de(stories)
    resultados = [Resultado(f, f.guid, f.accion) for f in formas]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]
    # Una Forma no tiene nada que dependa de ella: cambiar es borrar y volver a crear.
    viejas = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejas, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]
    datos = []
    for r in pendientes:
        piso, _ = piso_para(r.plan.nivel, 0.0, pisos)
        datos.append({"basePoint": {"x": 0.0, "y": 0.0, "z": 0.0}, "floorIndex": piso.indice,
                      "body": cuerpo_forma(r.plan.malla)})
    for r, item in zip(pendientes, _lote(c, "CreateMorphs", "morphsData", datos, "elements",
                                        [pendiente(r.plan) for r in pendientes])):
        if (e := _error(item)) is not None:
            r.errores.append(f"CreateMorphs: {e}")
            r.guid = None
        else:
            r.guid = item["elementId"]["guid"]
    con_capa = [r for r in pendientes if r.guid and _clave(r.plan.capa) in capas]
    for r, item in zip(con_capa, _lote(c, "SetDetailsOfElements", "elementsWithDetails",
                                       [{"elementId": {"guid": r.guid}, "details": {"layerIndex": capas[_clave(r.plan.capa)]}}
                                        for r in con_capa], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa: {e}")
    return resultados


# --- comprobar -------------------------------------------------------------------------------

@dataclass
class Medida:
    largo_revit: float
    largo_archicad: float
    alto_revit: float
    alto_archicad: float


def revisar_muro(r: Resuelto, detalle: dict) -> tuple[list[str], Medida | None]:
    """Compara un muro creado con lo que se pidió: posición ±1 mm, piso, altura, espesor y lado exterior."""
    fallos = []
    d = detalle.get("details", {})
    m = r.muro
    beg, end = _p(d["begCoordinate"]), _p(d["endCoordinate"])
    angulo = float(d.get("arcAngle", 0.0) or 0.0)
    if _dist(beg, m.linea.beg) > TOLERANCIA or _dist(end, m.linea.end) > TOLERANCIA:
        fallos.append(f"La línea quedó en ({beg[0]:.3f}, {beg[1]:.3f})→({end[0]:.3f}, {end[1]:.3f}) y debía ir en "
                      f"({m.linea.beg[0]:.3f}, {m.linea.beg[1]:.3f})→({m.linea.end[0]:.3f}, {m.linea.end[1]:.3f}).")
    if abs(angulo - m.linea.angulo) > TOLERANCIA_ANGULO:
        fallos.append(f"El arco quedó con {math.degrees(angulo):.2f}° y debía tener {math.degrees(m.linea.angulo):.2f}°.")
    if int(detalle.get("floorIndex", r.piso.indice)) != r.piso.indice:
        fallos.append(f"Quedó en el piso {int(detalle['floorIndex'])} y debía ir en «{r.piso.nombre}».")
    if abs(float(d.get("bottomOffset", 0.0)) - r.desfase_base) > TOLERANCIA:
        fallos.append(f"La base quedó a {d['bottomOffset']:+.3f} m del piso y debía quedar a {r.desfase_base:+.3f} m.")
    alto = float(d.get("height", 0.0))
    if abs(alto - m.altura) > TOLERANCIA:
        fallos.append(f"La altura quedó en {alto:.3f} m y en Revit es {m.altura:.3f} m.")
    espesor = float(d.get("begThickness") or 0.0)
    if espesor and abs(espesor - m.estructura.espesor) > TOLERANCIA:
        origen = "el favorito" if m.estructura.tipo == "favorito" else "Archicad"
        fallos.append(f"El espesor es {espesor * 1000:.0f} mm ({origen}) y en Revit {m.estructura.espesor * 1000:.0f} mm.")

    real = linea_desde_archicad(beg, end, angulo)
    fallos += revisar_lado(real, espesor or m.estructura.espesor, detalle.get("floorPlanPolygons") or [], m.capas_revit)
    medida = Medida(m.linea.largo_a(m.estructura.espesor / 2), real.largo_a((espesor or m.estructura.espesor) / 2),
                    m.altura, alto)
    return fallos, medida


def revisar_lado(linea: Linea, espesor: float, poligonos: list[dict], capas: list[float]) -> list[str]:
    """El cuerpo debe quedar hacia el interior de la cara exterior y, con compuesto, las capas en el orden de Revit."""
    puntos = [_p(p) for pol in poligonos for p in pol.get("coordinates", [])]
    if not puntos:
        return []
    distancias = [linea.distancia_hacia_dentro(p) for p in puntos]
    if max(distancias) <= TOLERANCIA and min(distancias) < -espesor / 2:
        return ["El lado exterior quedó invertido: el muro está hacia fuera de la cara exterior de Revit."]
    if min(distancias) < -TOLERANCIA or max(distancias) > espesor + TOLERANCIA:
        return [f"La planta del muro se sale de su espesor ({min(distancias) * 1000:.0f} a {max(distancias) * 1000:.0f} mm "
                f"de la cara exterior; debería ir de 0 a {espesor * 1000:.0f} mm)."]
    if len(capas) > 1 and len(poligonos) == len(capas):
        franjas = []
        for pol in poligonos:
            ds = [linea.distancia_hacia_dentro(_p(p)) for p in pol.get("coordinates", [])]
            if ds:
                franjas.append((sum(ds) / len(ds), max(ds) - min(ds)))
        gruesos = [g for _c, g in sorted(franjas)]
        if all(abs(a - b) <= TOLERANCIA for a, b in zip(gruesos, capas)):
            return []
        if all(abs(a - b) <= TOLERANCIA for a, b in zip(gruesos, reversed(capas))):
            return ["Las capas del compuesto quedaron al revés: la exterior de Revit está en la cara interior."]
    return []


def comprobar(c, resultados: list[Resultado]) -> dict[int, tuple[list[str], Medida | None]]:
    """Relee de Archicad los muros creados o cambiados y las formas. Clave: id() del resultado."""
    salida: dict[int, tuple[list[str], Medida | None]] = {}
    muros = [r for r in resultados if r.resuelto is not None and r.guid and not r.errores]
    if muros:
        # Sin el filtro «fields»: con él, Tapir omite campos que su propio esquema de respuesta exige
        # (type, id, layerIndex) y la respuesta no pasa la validación.
        leidos = c.tapir("GetDetailsOfElements", {"elements": [_id(r.guid) for r in muros]})
        for r, detalle in zip(muros, leidos.get("detailsOfElements", [])):
            if (e := _error(detalle)) is not None:
                salida[id(r)] = ([f"No se pudo releer: {e}"], None)
            else:
                salida[id(r)] = revisar_muro(r.resuelto, detalle)
    formas = [r for r in resultados if isinstance(r.plan, FormaPlan) and r.guid and not r.errores and r.accion != "sin_cambios"]
    if formas:
        cajas = c.tapir("Get3DBoundingBoxes", {"elements": [_id(r.guid) for r in formas]}).get("boundingBoxes3D", [])
        for r, caja in zip(formas, cajas):
            if (e := _error(caja)) is not None:
                salida[id(r)] = ([f"No se pudo releer: {e}"], None)
                continue
            b = caja["boundingBox3D"]
            leida = (b["xMin"], b["xMax"], b["yMin"], b["yMax"], b["zMin"], b["zMax"])
            esperada = caja_malla(r.plan.malla)
            fuera = max(abs(a - e) for a, e in zip(leida, esperada))
            salida[id(r)] = ([] if fuera <= TOLERANCIA else
                             [f"La caja de la Forma se desvía {fuera * 1000:.0f} mm de la de Revit."], None)
    return salida
