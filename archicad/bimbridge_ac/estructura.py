"""Fase 8 · Columnas, vigas y cimentaciones nativas de Archicad a partir de las de Revit.

Cómo se colocan (pruebas P9, P9b y P9c, AC29 + Tapir 1.7.1):
- CreateColumns recibe `coordinates.z` como cota ABSOLUTA de la base y CreateBeams `zCoordinate` como cota
  ABSOLUTA del punto de anclaje; con `floorIndex`, Tapir calcula el desfase respecto al piso. Al releer,
  `zCoordinate` vuelve absoluta y `bottomOffset` / `level`, relativos al piso.
- Columna: `width` va por el eje x local de la sección y `axisRotationAngle` lo gira (antihorario); el núcleo se
  ancla al centro. `height` es la altura en vertical, también en las inclinadas.
- Inclinadas: se crean rectas y luego ModifyColumns pone `slantAngle` (desde el suelo; π/2 es vertical) y
  `slantDirectionAngle`, que es ABSOLUTO (no depende del giro de la sección) y vale 0 cuando la cabeza se va
  hacia +y: dirección en planta = slantDirectionAngle + π/2. La sección queda perpendicular al eje, cortada en
  horizontal en la base y la cabeza, y gira en planta axisRotationAngle + slantDirectionAngle (P9c).
- Viga: `anchorPoint` dice qué punto de la sección va sobre la línea de referencia (TopCenter: la cara superior a
  `zCoordinate`). Una viga con pendiente gira alrededor del inicio con `slantAngle`.

Zapata aislada → columna corta del mismo tamaño. Zapata corrida y losa de cimentación → losa con su contorno y la
cara superior a su cota. La armadura no se traslada (lo dice el exportador de Revit). Lo que no es rectangular
ni circular llega como Forma con el cuerpo exacto (ruta G).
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

ETIQUETA = "Columnas, vigas y cimentaciones"
CATEGORIAS = ("OST_Columns", "OST_StructuralColumns", "OST_StructuralFraming", "OST_StructuralFoundation")
NOMBRE = {"OST_Columns": "Pilar", "OST_StructuralColumns": "Pilar", "OST_StructuralFraming": "Viga",
          "OST_StructuralFoundation": "Cimentación"}
TOLERANCIA = 0.001          # metros y radianes
TOLERANCIA_CAJA = 0.01      # metros: caja 3D contra la de Revit

FILA_Z = {"Top": "Top", "Center": "Middle", "Bottom": "Bottom"}
COLUMNA_Y = {"Left": "Left", "Center": "Center", "Right": "Right"}

Punto = tuple[float, float]


def anclaje(z: str, y: str) -> str:
    """Justificación de Revit (fila Z, columna Y) → punto de anclaje de Archicad en su rejilla 3×3."""
    fila, columna = FILA_Z[z], COLUMNA_Y[y]
    if fila == "Middle":
        return "Center" if columna == "Center" else f"Middle{columna}"
    return f"{fila}{columna}"


def normalizar(angulo: float) -> float:
    a = math.remainder(angulo, 2 * math.pi)
    return a + 2 * math.pi if a <= -math.pi else a


# --- plan --------------------------------------------------------------------------------------

@dataclass
class Seccion:
    ancho: float
    fondo: float
    circular: bool

    def describir(self) -> str:
        if self.circular:
            return f"Ø{self.ancho * 100:.0f}"
        return f"{self.ancho * 100:.0f} × {self.fondo * 100:.0f}"


@dataclass
class ColumnaPlan:
    """Pilar de Revit o zapata aislada (columna corta)."""
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    material: str | None
    seccion: Seccion
    base: tuple[float, float, float]     # centro de la sección en la base, z absoluta
    altura: float                        # en vertical
    giro: float
    inclinacion: tuple[float, float] | None   # (slantAngle, slantDirectionAngle) de Archicad
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)
    caja: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None   # la que tendrá en Archicad

    @property
    def categoria(self) -> str:
        return self.elemento["category"]

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"capa": self.capa, "material": self.material}}


@dataclass
class VigaPlan:
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    material: str | None
    seccion: Seccion
    inicio: Punto
    fin: Punto
    z: float                             # cota absoluta del punto de anclaje en el inicio
    anclaje: str
    pendiente: float                     # slantAngle
    arco: float | None
    giro: float                          # profileAngle
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    categoria = "OST_StructuralFraming"

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"capa": self.capa, "material": self.material}}


@dataclass
class LosaCimentacionPlan:
    """Zapata corrida o losa de cimentación: losa con la cara superior a su cota."""
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    estructura: Estructura
    contorno: list[Bucle]
    cota: float
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    categoria = "OST_StructuralFoundation"

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"estructura": self.estructura.describir(), "capa": self.capa}}


@dataclass
class PlanEstructura:
    columnas: list[ColumnaPlan] = field(default_factory=list)
    vigas: list[VigaPlan] = field(default_factory=list)
    cimentaciones: list[LosaCimentacionPlan] = field(default_factory=list)
    formas: list[FormaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)    # (UniqueId, nombre, motivo)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def todos(self) -> list:
        return [*self.columnas, *self.vigas, *self.cimentaciones, *self.formas]

    @property
    def hay_cambios(self) -> bool:
        return any(p.accion != "sin_cambios" for p in self.todos)

    def describir(self) -> list[str]:
        lineas = []
        pilares = [p for p in self.columnas if p.categoria != "OST_StructuralFoundation"]
        zapatas = [p for p in self.columnas if p.categoria == "OST_StructuralFoundation"]
        grupos = (("pilar", "pilares", pilares), ("viga", "vigas", self.vigas),
                  ("zapata aislada", "zapatas aisladas", zapatas),
                  ("cimentación como losa", "cimentaciones como losa", self.cimentaciones))
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            for singular, plural, lista in grupos:
                n = sum(1 for p in lista if p.accion == accion)
                if n:
                    lineas.append(f"{verbo} {n} {singular if n == 1 else plural}")
            n = sum(1 for p in self.formas if p.accion == accion)
            if n:
                lineas.append(f"{verbo} {n} como Forma (sección de perfil o forma libre: cuerpo exacto, no editable)")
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


def _seccion(s: dict) -> Seccion | None:
    if s["shape"] == "rectangular":
        return Seccion(float(s["width"]), float(s["depth"]), False)
    if s["shape"] == "circular":
        return Seccion(float(s["diameter"]), float(s["diameter"]), True)
    return None


def _p3(d: dict) -> tuple[float, float, float]:
    return float(d["x"]), float(d["y"]), float(d["z"])


def _planificar_columna(e: dict, nombre: str, nivel: dict, capa: str, material: str | None,
                        plan: PlanEstructura) -> ColumnaPlan | None:
    seccion = _seccion(e["section"])
    if seccion is None:
        plan.omitidos.append((e["uniqueId"], nombre, "Sección de perfil sin cuerpo en el paquete."))
        return None
    base = _p3(e["location"])
    altura = float(e["height"])
    inclinacion = None
    eje = e.get("slanted")
    if eje is not None:
        if eje["type"] != "line":
            plan.omitidos.append((e["uniqueId"], nombre, "Pilar inclinado con eje curvo y sin cuerpo en el paquete."))
            return None
        (x0, y0, z0), (x1, y1, z1) = _p3(eje["start"]), _p3(eje["end"])
        if z1 < z0:
            (x0, y0, z0), (x1, y1, z1) = (x1, y1, z1), (x0, y0, z0)
        if z1 - z0 <= TOLERANCIA:
            plan.omitidos.append((e["uniqueId"], nombre, "Pilar inclinado tumbado: debería ser una viga."))
            return None
        base, altura = (x0, y0, z0), z1 - z0
        planta = math.hypot(x1 - x0, y1 - y0)
        if planta > TOLERANCIA:
            inclinacion = (math.atan2(z1 - z0, planta), normalizar(math.atan2(y1 - y0, x1 - x0) - math.pi / 2))
    p = ColumnaPlan(e, nombre, nivel, capa, material, seccion, base, altura, normalizar(float(e["rotation"])),
                    inclinacion, "crear")
    if inclinacion is not None:
        p.caja = _caja_inclinada(seccion, p.giro, (x0, y0, z0), (x1, y1, z1))
        revit = e.get("boundingBox")
        if revit and not (_cerca(revit["min"]["z"], z0, TOLERANCIA_CAJA) and _cerca(revit["max"]["z"], z1, TOLERANCIA_CAJA)):
            p.avisos.append(f"En Revit sus extremos están cortados en perpendicular al eje y sobresalen "
                            f"{(z0 - float(revit['min']['z'])) * 100:.1f} cm bajo la base y sobre la cabeza; en Archicad "
                            "se cortan en horizontal, a la altura de la base y de la cabeza.")
    return p


def _caja_inclinada(s: Seccion, giro: float, base: tuple, cabeza: tuple):
    """Caja de un pilar inclinado en Archicad (P9b): sección perpendicular al eje, extremos cortados en horizontal,
    así que en planta la sección se alarga 1/sen(θ) a lo largo de la inclinación."""
    (x0, y0, z0), (x1, y1, z1) = base, cabeza
    planta = math.hypot(x1 - x0, y1 - y0)
    tx, ty = (x1 - x0) / planta, (y1 - y0) / planta
    estira = math.hypot(planta, z1 - z0) / (z1 - z0)        # 1/sen(θ)
    if s.circular:
        r = s.ancho / 2
        hx, hy = math.hypot(r * estira * tx, r * ty), math.hypot(r * estira * ty, r * tx)
    else:
        c, n = math.cos(giro), math.sin(giro)
        hx = hy = 0.0
        for u, v in ((s.ancho / 2, s.fondo / 2), (s.ancho / 2, -s.fondo / 2)):
            ox, oy = u * c - v * n, u * n + v * c
            a = ox * tx + oy * ty
            px, py = ox - a * tx, oy - a * ty
            hx, hy = max(hx, abs(px + a * estira * tx)), max(hy, abs(py + a * estira * ty))
    return ((min(x0, x1) - hx, min(y0, y1) - hy, z0), (max(x0, x1) + hx, max(y0, y1) + hy, z1))


def _planificar_zapata(e: dict, nombre: str, nivel: dict, capa: str, material: str | None) -> ColumnaPlan:
    x, y, _z = _p3(e["location"])
    t = float(e["thickness"])
    seccion = Seccion(float(e["width"]), float(e["length"]), False)
    return ColumnaPlan(e, nombre, nivel, capa, material, seccion, (x, y, float(e["topElevation"]) - t), t,
                       normalizar(float(e.get("rotation", 0.0))), None, "crear")


def _planificar_viga(e: dict, nombre: str, nivel: dict, capa: str, material: str | None,
                     plan: PlanEstructura) -> VigaPlan | None:
    seccion = _seccion(e["section"])
    if seccion is None:
        plan.omitidos.append((e["uniqueId"], nombre, "Sección de perfil sin cuerpo en el paquete."))
        return None
    eje = e["axis"]
    (x0, y0, z0), (x1, y1, z1) = _p3(eje["start"]), _p3(eje["end"])
    avisos = []
    z_just = e["zJustification"]
    if z_just == "Origin":
        z_just = "Top"
        avisos.append("Justificación Z «Origen»: se toma como «Superior» (el origen de las vigas de hormigón está arriba).")
    y_just = e.get("yJustification") or "Center"
    if y_just == "Origin":
        y_just = "Center"       # en las vigas rectangulares el origen está en el eje de la sección
    if abs(float(e.get("yOffset") or 0.0)) > TOLERANCIA:
        avisos.append(f"El desfase Y de {float(e['yOffset']) * 1000:.0f} mm no se traslada: la viga queda sobre su línea.")
    arco = None
    pendiente = 0.0
    planta = math.hypot(x1 - x0, y1 - y0)
    if planta <= TOLERANCIA:
        plan.omitidos.append((e["uniqueId"], nombre, "Viga vertical: no se puede dibujar como viga de Archicad."))
        return None
    if eje["type"] == "arc":
        if abs(z1 - z0) > TOLERANCIA:
            plan.omitidos.append((e["uniqueId"], nombre, "Viga curva con pendiente y sin cuerpo en el paquete."))
            return None
        arco = float(eje["arcAngle"])
    else:
        pendiente = math.atan2(z1 - z0, planta)
    z = z0 + float(e.get("zOffset") or 0.0)
    return VigaPlan(e, nombre, nivel, capa, material, seccion, (x0, y0), (x1, y1), z, anclaje(z_just, y_just),
                    pendiente, arco, float(e.get("rotation") or 0.0), "crear", avisos=avisos)


def _accion(estado: EstadoMapeo | None, firma: dict, vivos: set[str]) -> tuple[str, str | None]:
    return losas._accion(estado, firma, vivos)


def planificar(modelo: dict, config: Configuracion, compuesto_de: dict[str, str], material_de: dict[str, str],
               estado: EstadoMapeo | None = None, vivos: set[str] | None = None) -> PlanEstructura:
    """`material_de`: material de Revit → material de construcción de Archicad (etapa de atributos). `vivos`: GUID
    (mayúsculas) de las columnas, vigas, losas y formas que hay hoy en Archicad."""
    vivos = vivos or set()
    plan = PlanEstructura()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    geometrias = modelo.get("geometries") or {}
    elementos = modelo.get("elements") or {}
    claves = ("columns", "beams", "foundations")

    for e in [x for k in claves for x in elementos.get(k, [])]:
        nombre = _nombre(e)
        uid = e["uniqueId"]
        nivel = niveles.get(e.get("levelUniqueId", ""))
        if nivel is None:
            plan.omitidos.append((uid, nombre, "Su nivel no está en el paquete."))
            continue
        capa, _ = config.capa_para(e["category"], e.get("typeName"))
        material = material_de.get(e.get("materialUniqueId") or "")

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

        if e["category"] == "OST_StructuralFraming":
            p = _planificar_viga(e, nombre, nivel, capa, material, plan)
            lista = plan.vigas
        elif e["category"] == "OST_StructuralFoundation" and e["kind"] == "isolated":
            p = _planificar_zapata(e, nombre, nivel, capa, material)
            lista = plan.columnas
        elif e["category"] == "OST_StructuralFoundation":
            contorno = [Bucle.del_contrato(b) for b in e["outline"]]
            p = LosaCimentacionPlan(e, nombre, nivel, capa, losas._estructura(e, compuesto_de), contorno,
                                    float(e["topElevation"]), "crear")
            lista = plan.cimentaciones
        else:
            p = _planificar_columna(e, nombre, nivel, capa, material, plan)
            lista = plan.columnas
        if p is None:
            continue
        p.accion, p.guid = _accion(estado, p.firma, vivos)
        lista.append(p)

    if estado is not None:
        actuales = {e["uniqueId"] for k in claves for e in elementos.get(k, [])}
        for uid, entrada in estado.entradas.items():
            if entrada["category"] in CATEGORIAS and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    for p in [*plan.columnas, *plan.vigas, *plan.cimentaciones]:
        for a in p.avisos:
            plan.avisos.append(f"{p.nombre}: {a}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} pilares, vigas o cimentaciones importados antes ya no están en "
                           "Revit: no se borran en Archicad.")
    return plan


# --- payloads ----------------------------------------------------------------------------------

def _material_payload(material: str | None, materiales: dict[str, str], avisos: list[str]) -> dict:
    if material is None:
        return {}
    if _clave(material) not in materiales:
        avisos.append(f"No encuentro el material «{material}» en Archicad: se queda el de por defecto.")
        return {}
    return {"buildingMaterialId": {"guid": materiales[_clave(material)]}}


def _giro_archicad(p: ColumnaPlan) -> float:
    """P9c: un pilar inclinado gira su sección en planta axisRotationAngle + slantDirectionAngle."""
    return normalizar(p.giro - p.inclinacion[1]) if p.inclinacion else p.giro


def payload_columna(p: ColumnaPlan, piso: Piso, materiales: dict[str, str], avisos: list[str]) -> dict:
    x, y, z = p.base
    d = {"floorIndex": piso.indice, "coordinates": {"x": round(x, 6), "y": round(y, 6), "z": round(z, 6)},
         "height": round(p.altura, 6), "width": round(p.seccion.ancho, 6), "depth": round(p.seccion.fondo, 6),
         "isWidthAndHeightLinked": False, "circleBased": p.seccion.circular, "coreAnchor": "Center",
         "axisRotationAngle": round(_giro_archicad(p), 9), **_material_payload(p.material, materiales, avisos)}
    return d


def payload_inclinacion(p: ColumnaPlan) -> dict:
    pendiente, direccion = p.inclinacion
    return {"elementId": {"guid": p.guid}, "isSlanted": True, "slantAngle": round(pendiente, 9),
            "slantDirectionAngle": round(direccion, 9)}


def payload_viga(p: VigaPlan, piso: Piso, materiales: dict[str, str], avisos: list[str]) -> dict:
    d = {"floorIndex": piso.indice, "zCoordinate": round(p.z, 6), "begCoordinate": losas._xy(p.inicio),
         "endCoordinate": losas._xy(p.fin), "width": round(p.seccion.ancho, 6), "height": round(p.seccion.fondo, 6),
         "isWidthAndHeightLinked": False, "circleBased": p.seccion.circular, "anchorPoint": p.anclaje,
         **_material_payload(p.material, materiales, avisos)}
    if abs(p.giro) > 1e-9:
        d["profileAngle"] = round(p.giro, 9)
    if abs(p.pendiente) > 1e-9:
        d["slantAngle"] = round(p.pendiente, 9)
    if p.arco is not None:
        d["arcAngle"] = round(p.arco, 9)
    return d


def payload_cimentacion(p: LosaCimentacionPlan, piso: Piso, compuestos: dict[str, str], avisos: list[str]) -> dict:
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
    plan: ColumnaPlan | VigaPlan | LosaCimentacionPlan | FormaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    piso: Piso | None = None


def leer_vivos(c) -> set[str]:
    vivos = set()
    for tipo in ("Column", "Beam", "Slab", "Morph"):
        for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", []):
            vivos.add(e["elementId"]["guid"].upper())
    return vivos


def _cota_piso(p) -> float:
    if isinstance(p, ColumnaPlan):
        return p.base[2]
    if isinstance(p, VigaPlan):
        return p.z
    return p.cota


def aplicar(c, plan: PlanEstructura) -> list[Resultado]:
    cab = leer_cabeceras(c, ("Layer", "Composite", "BuildingMaterial"))
    compuestos = {_clave(h["name"]): h["attributeId"]["guid"] for h in cab["Composite"]}
    materiales = {_clave(h["name"]): h["attributeId"]["guid"] for h in cab["BuildingMaterial"]}
    capas = {_clave(h["name"]): int(h["index"]) for h in cab["Layer"]}
    stories = c.tapir("GetStories")["stories"]
    pisos = pisos_de(stories)
    resultados = [Resultado(p, p.guid, p.accion, avisos=list(p.avisos))
                  for p in [*plan.columnas, *plan.vigas, *plan.cimentaciones]]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]

    # Cambiar es borrar y volver a crear: nada de lo importado depende de un pilar, una viga o una zapata.
    viejas = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejas, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]

    for comando, clave, tipo, hacer, tabla in (
            ("CreateColumns", "columnsData", ColumnaPlan, payload_columna, materiales),
            ("CreateBeams", "beamsData", VigaPlan, payload_viga, materiales),
            ("CreateSlabs", "slabsData", LosaCimentacionPlan, payload_cimentacion, compuestos)):
        grupo = [r for r in pendientes if isinstance(r.plan, tipo)]
        datos = []
        for r in grupo:
            r.piso, _ = piso_para(r.plan.nivel, _cota_piso(r.plan) - float(r.plan.nivel["elevation"]), pisos)
            datos.append(hacer(r.plan, r.piso, tabla, r.avisos))
        for r, item in zip(grupo, _lote(c, comando, clave, datos, "elements", [pendiente(r.plan) for r in grupo])):
            if (e := _error(item)) is not None:
                r.errores.append(f"{comando}: {e}")
                r.guid = None
            else:
                r.guid = item["elementId"]["guid"]
                r.plan.guid = r.guid

    inclinadas = [r for r in pendientes if isinstance(r.plan, ColumnaPlan) and r.plan.inclinacion and r.guid
                  and not r.errores]
    for r, item in zip(inclinadas, _lote(c, "ModifyColumns", "columnsWithDetails",
                                         [payload_inclinacion(r.plan) for r in inclinadas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"ModifyColumns (inclinación): {e}")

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

def _cerca(a: float, b: float, tolerancia: float = TOLERANCIA) -> bool:
    return abs(float(a) - float(b)) <= tolerancia


def _mm(x: float) -> str:
    return f"{float(x) * 1000:.0f} mm"


def _grados(x: float) -> str:
    return f"{math.degrees(float(x)):.1f}°"


def _giro_equivalente(leido: float, esperado: float, s: Seccion) -> bool:
    if s.circular:
        return True
    periodo = math.pi / 2 if abs(s.ancho - s.fondo) <= TOLERANCIA else math.pi
    d = math.remainder(float(leido) - esperado, periodo)
    return abs(d) <= TOLERANCIA


def _revisar_caja(caja: dict | None, elemento: dict, solo_z: bool, fallos: list[str], esperada=None) -> None:
    revit = elemento.get("boundingBox")
    if caja is None or not (revit or esperada):
        return
    (x0, y0, z0), (x1, y1, z1) = esperada or (_p3(revit["min"]), _p3(revit["max"]))
    pares = [("altura más baja", caja["zMin"], z0), ("altura más alta", caja["zMax"], z1)]
    if not solo_z:
        pares = [("x mínima", caja["xMin"], x0), ("x máxima", caja["xMax"], x1),
                 ("y mínima", caja["yMin"], y0), ("y máxima", caja["yMax"], y1), *pares]
    for nombre, a, b in pares:
        if not _cerca(a, b, TOLERANCIA_CAJA):
            fallos.append(f"La {nombre} del cuerpo quedó en {float(a):.3f} m y en Revit está en {b:.3f} m.")


def revisar_columna(p: ColumnaPlan, d: dict, caja: dict | None) -> list[str]:
    fallos = []
    if not _cerca(d["zCoordinate"], p.base[2]):
        fallos.append(f"La base quedó a {float(d['zCoordinate']):.3f} m y en Revit está a {p.base[2]:.3f} m.")
    if not _cerca(d["height"], p.altura):
        fallos.append(f"La altura es {float(d['height']):.3f} m y en Revit {p.altura:.3f} m.")
    origen = d.get("origin") or {}
    if origen and not (_cerca(origen["x"], p.base[0]) and _cerca(origen["y"], p.base[1])):
        fallos.append(f"Quedó en ({float(origen['x']):.3f}, {float(origen['y']):.3f}) y en Revit está en "
                      f"({p.base[0]:.3f}, {p.base[1]:.3f}).")
    s = p.seccion
    if d.get("width") is not None and not _cerca(d["width"], s.ancho):
        fallos.append(f"El ancho de la sección es {_mm(d['width'])} y en Revit {_mm(s.ancho)}.")
    if not s.circular and d.get("depth") is not None and not _cerca(d["depth"], s.fondo):
        fallos.append(f"El fondo de la sección es {_mm(d['depth'])} y en Revit {_mm(s.fondo)}.")
    if d.get("circleBased") is not None and bool(d["circleBased"]) != s.circular:
        fallos.append("La sección quedó " + ("circular" if d["circleBased"] else "rectangular") + " y en Revit es "
                      + ("circular." if s.circular else "rectangular."))
    if d.get("axisRotationAngle") is not None:
        giro = float(d["axisRotationAngle"]) + (float(d.get("slantDirectionAngle") or 0.0) if d.get("isSlanted") else 0.0)
        if not _giro_equivalente(giro, p.giro, s):
            fallos.append(f"La sección quedó girada {_grados(normalizar(giro))} y en Revit {_grados(p.giro)}.")
    if p.inclinacion is not None:
        pendiente, direccion = p.inclinacion
        if not d.get("isSlanted"):
            fallos.append("Quedó vertical y en Revit está inclinado.")
        else:
            if not _cerca(d.get("slantAngle", math.pi / 2), pendiente):
                fallos.append(f"La inclinación es {_grados(d.get('slantAngle', math.pi / 2))} sobre el suelo y en "
                              f"Revit {_grados(pendiente)}.")
            if abs(math.remainder(float(d.get("slantDirectionAngle", 0.0)) - direccion, 2 * math.pi)) > TOLERANCIA:
                fallos.append("Se inclina hacia otro lado que en Revit.")
    _revisar_caja(caja, p.elemento, False, fallos, p.caja)
    return fallos


def revisar_viga(p: VigaPlan, d: dict, caja: dict | None) -> list[str]:
    fallos = []
    if not _cerca(d["zCoordinate"], p.z):
        fallos.append(f"La línea de referencia quedó a {float(d['zCoordinate']):.3f} m y en Revit está a {p.z:.3f} m.")
    for nombre, leido, esperado in (("El inicio", d["begCoordinate"], p.inicio), ("El final", d["endCoordinate"], p.fin)):
        if not (_cerca(leido["x"], esperado[0]) and _cerca(leido["y"], esperado[1])):
            fallos.append(f"{nombre} quedó en ({float(leido['x']):.3f}, {float(leido['y']):.3f}) y en Revit está en "
                          f"({esperado[0]:.3f}, {esperado[1]:.3f}).")
    s = p.seccion
    if d.get("width") is not None and not _cerca(d["width"], s.ancho):
        fallos.append(f"El ancho de la sección es {_mm(d['width'])} y en Revit {_mm(s.ancho)}.")
    if d.get("height") is not None and not _cerca(d["height"], s.fondo):
        fallos.append(f"El canto de la sección es {_mm(d['height'])} y en Revit {_mm(s.fondo)}.")
    if not _cerca(d.get("slantAngle", 0.0), p.pendiente):
        fallos.append(f"La pendiente es {_grados(d.get('slantAngle', 0.0))} y en Revit {_grados(p.pendiente)}.")
    # Revit recorta las vigas en las caras de los pilares: en planta las cajas no coinciden, en altura sí.
    _revisar_caja(caja, p.elemento, True, fallos)
    return fallos


def revisar_cimentacion(p: LosaCimentacionPlan, d: dict) -> list[str]:
    fallos = []
    if not _cerca(d["zCoordinate"], p.cota):
        fallos.append(f"La cara superior quedó a {float(d['zCoordinate']):.3f} m y en Revit está a {p.cota:.3f} m.")
    if not _cerca(d["thickness"], p.estructura.espesor):
        fallos.append(f"El espesor es {_mm(d['thickness'])} y en Revit {_mm(p.estructura.espesor)}.")
    return fallos


def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    """Relee lo creado: cotas, secciones, giro e inclinación, y la caja 3D contra la de Revit. Clave: id() del resultado."""
    salida: dict[int, list[str]] = {}
    nuevos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    nativos = [r for r in nuevos if not isinstance(r.plan, FormaPlan)]
    if nativos:
        ids = [_id(r.guid) for r in nativos]
        detalles = c.tapir("GetDetailsOfElements", {"elements": ids}).get("detailsOfElements", [])
        leidas = c.tapir("Get3DBoundingBoxes", {"elements": ids}).get("boundingBoxes3D", [])
        for r, det, b in zip(nativos, detalles, leidas):
            caja = None if _error(b) else b["boundingBox3D"]
            if (e := _error(det)) is not None:
                salida[id(r)] = [f"No se pudo releer: {e}"]
            elif isinstance(r.plan, ColumnaPlan):
                salida[id(r)] = revisar_columna(r.plan, det["details"], caja)
            elif isinstance(r.plan, VigaPlan):
                salida[id(r)] = revisar_viga(r.plan, det["details"], caja)
            else:
                salida[id(r)] = revisar_cimentacion(r.plan, det["details"])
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
    if isinstance(p, VigaPlan):
        return "CreateBeams"
    if isinstance(p, LosaCimentacionPlan):
        return "CreateSlabs"
    return "CreateColumns"


def describir(r: Resultado) -> str:
    p = r.plan
    if isinstance(p, FormaPlan):
        return "Como Forma (cuerpo exacto de Revit)"
    material = f", material «{p.material}»" if getattr(p, "material", None) else ""
    if isinstance(p, ColumnaPlan):
        if p.categoria == "OST_StructuralFoundation":
            return (f"Zapata aislada {p.seccion.describir()} × {p.altura * 100:.0f} cm como pilar corto, cara superior a "
                    f"{p.base[2] + p.altura:.2f} m{material}, capa «{p.capa}»")
        inclinado = f", inclinado {_grados(p.inclinacion[0])} sobre el suelo" if p.inclinacion else ""
        giro = f", girado {_grados(p.giro)}" if abs(p.giro) > TOLERANCIA and not p.seccion.circular else ""
        return (f"Pilar {p.seccion.describir()} de {p.altura:.2f} m, base a {p.base[2]:.2f} m{giro}{inclinado}"
                f"{material}, capa «{p.capa}»")
    if isinstance(p, VigaPlan):
        largo = math.dist(p.inicio, p.fin)
        pendiente = f", pendiente {_grados(p.pendiente)}" if abs(p.pendiente) > TOLERANCIA else ""
        curva = " curva" if p.arco is not None else ""
        cara = ("cara superior" if p.anclaje.startswith("Top") else "cara inferior" if p.anclaje.startswith("Bottom")
                else "eje")
        return (f"Viga{curva} {p.seccion.describir()} de {largo:.2f} m, {cara} a {p.z:.2f} m{pendiente}"
                f"{material}, capa «{p.capa}»")
    tipo = "Zapata corrida" if p.elemento["kind"] == "wall" else "Losa de cimentación"
    return (f"{tipo} como losa, {losas.area_neta(p.contorno):.2f} m², {p.estructura.describir()}, cara superior a "
            f"{p.cota:.2f} m, capa «{p.capa}»")
