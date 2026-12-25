"""Fase 10 · Habitaciones de Revit → zonas de Archicad.

Cómo se crean (prueba P11, AC29 + Tapir 1.7.1):
- CreateZones con `geometry.polygonCoordinates` (zona manual): el contorno es el de la habitación por la cara de
  acabado, así que el «Área Medida» de Archicad es el área del polígono, igual que la de Revit.
- La altura y la cota de la zona no se pueden fijar desde fuera: salen del favorito (con «Zona Genérica»: arranca en el
  piso y llega al piso de arriba − 0,20). Sin favorito, Archicad la baja 10 cm. Si no cuadran con Revit, se avisa.
- Nombre, número, área y altura se releen con propiedades de Archicad (texto con coma decimal).
- La categoría de zona es la del departamento de Revit (o su ocupación), que la etapa de atributos crea si falta;
  una habitación sin ninguno de los dos lleva la categoría del favorito.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import losas
from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import pendiente
from .escaleras import _numero
from .estado_mapeo import EstadoMapeo
from .losas import Bucle
from .muros import Piso, _error, _id, _lote, piso_para, pisos_de

ETIQUETA = "Habitaciones → zonas"
CATEGORIA = "OST_Rooms"
TOLERANCIA_AREA = 0.005      # 0,5 % (criterio de aceptación)
TOLERANCIA_COTA = 0.01

# Propiedades de Archicad (GUID fijos, valen en cualquier idioma)
NOMBRE = "CAF8D1EB-0BAD-48DE-AEA4-9932ECA3D913"           # Nombre de Zona
NUMERO = "77367980-3D5A-452B-9900-D88C53E82176"           # Número de Zona
AREA_MEDIDA = "2FEF2535-7688-4A26-A0C8-2E892CBDCFD8"      # Área Medida
AREA_CALCULADA = "9F8B3DFA-39D7-472D-A258-B988427C7EF9"   # Superficie calculada
ALTURA = "09CEBC76-3990-494A-9F85-5B5DFD6B16FE"           # Altura Zona
PROPIEDADES = (NOMBRE, NUMERO, AREA_MEDIDA, AREA_CALCULADA, ALTURA)

Punto = tuple[float, float]


@dataclass
class ZonaPlan:
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    contorno: list[Bucle]
    estampa: Punto
    favorito: str | None
    categoria: str | None        # nombre de la categoría de zona de Archicad; None = la del favorito
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    categoria_revit = CATEGORIA

    @property
    def area(self) -> float:
        return float(self.elemento["area"])

    @property
    def cota(self) -> float:
        return float(self.nivel["elevation"]) + float(self.elemento.get("baseOffset") or 0.0)

    @property
    def altura(self) -> float | None:
        h = self.elemento.get("unboundedHeight")
        return float(h) if h else None

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"capa": self.capa, "favorito": self.favorito, "categoria": self.categoria}}


@dataclass
class PlanZonas:
    zonas: list[ZonaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def todos(self) -> list[ZonaPlan]:
        return list(self.zonas)

    @property
    def formas(self) -> list:
        return []

    @property
    def hay_cambios(self) -> bool:
        return any(z.accion != "sin_cambios" for z in self.zonas)

    def describir(self) -> list[str]:
        lineas = []
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            n = sum(1 for z in self.zonas if z.accion == accion)
            if n:
                lineas.append(f"{verbo} {n} {'zona' if n == 1 else 'zonas'}")
        sin = sum(1 for z in self.zonas if z.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} ya coinciden")
        return lineas


def _nombre(e: dict) -> str:
    return f"Zona {e.get('number', '')} «{e.get('name', '')}»".replace("  ", " ")


def leer_favoritos(c) -> list[str]:
    return c.tapir("GetFavoritesByType", {"elementType": "Zone"}).get("favorites", [])


def leer_categorias(c) -> dict[str, tuple[str, str]]:
    """Nombre normalizado → (nombre, GUID) de las categorías de zona de Archicad."""
    return {_clave(a["name"]): (a["name"], a["attributeId"]["guid"])
            for a in c.tapir("GetAttributesByType", {"attributeType": "ZoneCategory"})["attributes"]}


def leer_vivos(c) -> set[str]:
    return {e["elementId"]["guid"].upper() for e in c.tapir("GetElementsByType", {"elementType": "Zone"}).get("elements", [])}


def planificar(modelo: dict, config: Configuracion, favoritos: list[str], estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanZonas:
    vivos = vivos or set()
    plan = PlanZonas()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    actuales: set[str] = set()

    buscado, _ = config.favorito_para(CATEGORIA, "")
    favorito = next((f for f in favoritos if buscado and _clave(f) == _clave(buscado)), None)
    if buscado and favorito is None:
        plan.avisos.append(f"No encuentro el favorito de zona «{buscado}»: las zonas usan los valores por defecto de "
                           "Archicad (arrancan 10 cm por debajo del piso).")

    for e in (modelo.get("elements") or {}).get("rooms", []):
        nombre = _nombre(e)
        actuales.add(e["uniqueId"])
        nivel = niveles.get(e.get("levelUniqueId", ""))
        if nivel is None:
            plan.omitidos.append((e["uniqueId"], nombre, "Su nivel no está en el paquete."))
            continue
        if not e.get("boundary"):
            plan.omitidos.append((e["uniqueId"], nombre, "No tiene contorno."))
            continue
        capa, _ = config.capa_para(CATEGORIA, None)
        contorno = [Bucle.del_contrato(b) for b in e["boundary"]]
        punto = e.get("labelPoint")
        estampa = (float(punto["x"]), float(punto["y"])) if punto else contorno[0].centro()
        # La misma regla que atributos.planificar_zonas, que crea la categoría si no existe.
        categoria = (e.get("department") or e.get("occupancy") or "").strip() or None
        z = ZonaPlan(e, nombre, nivel, capa, contorno, estampa, favorito, categoria, "crear")
        z.accion, z.guid = losas._accion(estado, z.firma, vivos)
        plan.zonas.append(z)

    if estado is not None:
        for uid, entrada in estado.entradas.items():
            if entrada["category"] == CATEGORIA and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} zonas importadas antes ya no están en Revit: no se borran en Archicad.")
    return plan


def payload_zona(p: ZonaPlan, piso: Piso, categorias: dict[str, tuple[str, str]], avisos: list[str]) -> dict:
    coords, arcos = p.contorno[0].payload()
    geometria: dict = {"polygonCoordinates": coords}
    if arcos:
        geometria["polygonArcs"] = arcos
    if len(p.contorno) > 1:
        geometria["holes"] = losas._huecos_payload(p.contorno[1:])
    d = {"name": p.elemento.get("name", ""), "numberStr": p.elemento.get("number", ""), "floorIndex": piso.indice,
         "geometry": geometria, "stampPosition": losas._xy(p.estampa)}
    if p.favorito:
        d["favoriteName"] = p.favorito
    if p.categoria and _clave(p.categoria) in categorias:
        d["categoryAttributeId"] = {"guid": categorias[_clave(p.categoria)][1]}
    elif p.categoria:
        avisos.append(f"No encuentro la categoría de zona «{p.categoria}»: lleva la del favorito.")
    return d


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: ZonaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def aplicar(c, plan: PlanZonas) -> list[Resultado]:
    capas = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Layer",))["Layer"]}
    categorias = leer_categorias(c)
    pisos = pisos_de(c.tapir("GetStories")["stories"])
    resultados = [Resultado(z, z.guid, z.accion, avisos=list(z.avisos)) for z in plan.zonas]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]

    viejas = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejas, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]

    datos = []
    for r in pendientes:
        piso, _ = piso_para(r.plan.nivel, float(r.plan.elemento.get("baseOffset") or 0.0), pisos)
        datos.append(payload_zona(r.plan, piso, categorias, r.avisos))
    for r, item in zip(pendientes, _lote(c, "CreateZones", "zonesData", datos, "elements", [pendiente(r.plan) for r in pendientes])):
        if (e := _error(item)) is not None:
            r.errores.append(f"CreateZones: {e}")
            r.guid = None
        else:
            r.guid = r.plan.guid = item["elementId"]["guid"]

    creados = [r for r in pendientes if r.guid]
    con_capa = [r for r in creados if _clave(r.plan.capa) in capas]
    for r in creados:
        if _clave(r.plan.capa) not in capas:
            r.avisos.append(f"No encuentro la capa «{r.plan.capa}»: se queda en la capa del favorito.")
    for r, item in zip(con_capa, _lote(c, "SetDetailsOfElements", "elementsWithDetails",
                                       [{"elementId": {"guid": r.guid}, "details": {"layerIndex": capas[_clave(r.plan.capa)]}}
                                        for r in con_capa], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa «{r.plan.capa}»: {e}")
    return resultados


# --- comprobar ---------------------------------------------------------------------------------

def _propiedades(c, ids: list[dict]) -> list[dict[str, str | None]]:
    respuesta = c.tapir("GetPropertyValuesOfElements",
                        {"elements": ids, "properties": [{"propertyId": {"guid": g}} for g in PROPIEDADES]})
    salida = []
    for item in respuesta.get("propertyValuesForElements", []):
        valores: dict[str, str | None] = {}
        if _error(item) is None:
            for g, v in zip(PROPIEDADES, item["propertyValues"]):
                valores[g] = None if _error(v) is not None else str(v["propertyValue"]["value"])
        salida.append(valores)
    return salida


def revisar_zona(p: ZonaPlan, valores: dict[str, str | None], detalle: dict | None) -> tuple[list[str], list[str]]:
    """(fallos, avisos). La altura y la cota no se pueden fijar desde fuera: solo avisan."""
    fallos, avisos = [], []
    e = p.elemento
    if valores.get(NOMBRE) is not None and valores[NOMBRE] != e.get("name", ""):
        fallos.append(f"Se llama «{valores[NOMBRE]}» y en Revit «{e.get('name', '')}».")
    if valores.get(NUMERO) is not None and valores[NUMERO] != e.get("number", ""):
        fallos.append(f"Tiene el número «{valores[NUMERO]}» y en Revit «{e.get('number', '')}».")
    area = _numero(valores[AREA_MEDIDA]) if valores.get(AREA_MEDIDA) else None
    if area is not None and p.area > 0 and abs(area - p.area) > TOLERANCIA_AREA * p.area + 0.005:
        fallos.append(f"Mide {area:.2f} m² y en Revit {p.area:.2f} m² ({(area - p.area) / p.area * 100:+.1f} %).")
    calculada = _numero(valores[AREA_CALCULADA]) if valores.get(AREA_CALCULADA) else None
    if calculada is not None and area is not None and abs(calculada - area) > 0.005:
        avisos.append(f"Archicad calcula {calculada:.2f} m² al descontar lo que pide su regla de zonas (pilares, "
                      f"zonas bajas); medida: {area:.2f} m².")
    altura = _numero(valores[ALTURA]) if valores.get(ALTURA) else None
    if altura is not None and p.altura is not None and abs(altura - p.altura) > TOLERANCIA_COTA:
        avisos.append(f"Altura {altura:.2f} m (la del favorito) y en Revit {p.altura:.2f} m: Archicad no deja fijarla "
                      "desde fuera.")
    if detalle is not None and abs(float(detalle["zCoordinate"]) - p.cota) > TOLERANCIA_COTA:
        avisos.append(f"Arranca a {float(detalle['zCoordinate']):.2f} m y en Revit a {p.cota:.2f} m (la cota sale del favorito).")
    return fallos, avisos


def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    salida: dict[int, list[str]] = {}
    nuevos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    if not nuevos:
        return salida
    ids = [_id(r.guid) for r in nuevos]
    valores = _propiedades(c, ids)
    detalles = c.tapir("GetDetailsOfElements", {"elements": ids}).get("detailsOfElements", [])
    for r, v, det in zip(nuevos, valores, detalles):
        detalle = None if _error(det) is not None else det.get("details")
        fallos, avisos = revisar_zona(r.plan, v, detalle)
        r.avisos.extend(avisos)
        salida[id(r)] = fallos
    return salida


def comando_de(_p) -> str:
    return "CreateZones"


def describir(r: Resultado) -> str:
    p = r.plan
    categoria = f", categoría «{p.categoria}»" if p.categoria else ""
    favorito = f", favorito «{p.favorito}»" if p.favorito else ""
    huecos = f", {len(p.contorno) - 1} hueco(s)" if len(p.contorno) > 1 else ""
    return f"Zona de {p.area:.2f} m²{huecos}{categoria}{favorito}, capa «{p.capa}»"
