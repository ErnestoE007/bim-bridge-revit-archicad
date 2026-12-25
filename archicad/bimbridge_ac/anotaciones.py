"""Fase 14 · Anotaciones: los textos, etiquetas, líneas de detalle y regiones rellenas de cada vista de Revit, en el
mismo sitio en Archicad.

- Dónde se dibujan (P17): las de una planta en el piso de su nivel; las de una sección, alzado o detalle dentro de
  esa sección, cuyo plano 2D es (distancia por la derecha de la vista desde el origen del modelo, cota absoluta); las
  de una vista de dibujo o leyenda dentro de su hoja de trabajo. Cada sitio se abre antes con ChangeWindow: Archicad
  crea y borra en la ventana activa.
- Texto → CreateTexts (la altura en papel pasa a mm). Etiqueta → CreateLabels de texto asociada al elemento ya
  importado (Archicad exige texto: P17). Línea de detalle → CreateLineElements o CreateArcs. Región rellena →
  CreateHatches con la trama del mismo nombre si existe. Nube de revisión → CreatePolylines cerrada con festones
  (arcos hacia fuera de la longitud de festón del proyecto de Revit, a la escala de la vista); su etiqueta va como
  texto suelto (Archicad no asocia etiquetas a polilíneas).
- No se traducen: cotas (Archicad las engancha a puntos de cada elemento, no a coordenadas), notas clave y etiquetas
  de habitación (la zona ya lleva su sello con el nombre y el área).
- Reimportar no duplica: el estado guarda cada anotación con su sitio. Si cambia, se borra la vieja (si su sitio
  sigue existiendo) y se crea de nuevo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import vistas
from .atributos import _clave, leer_cabeceras
from .diario import pendiente
from .errores import ErrorArchicad
from .estado_mapeo import EstadoMapeo
from .losas import Bucle
from .muros import _lote, piso_para, pisos_de

ETIQUETA = "Anotaciones"
TOLERANCIA = 0.001

NOMBRE = {"text": "Texto", "tag": "Etiqueta", "dimension": "Cota", "detailCurve": "Línea de detalle",
          "filledRegion": "Región rellena", "keynote": "Nota clave", "revisionCloud": "Nube de revisión"}
COMANDO = {"text": "CreateTexts", "tag": "CreateLabels", "line": "CreateLineElements", "arc": "CreateArcs",
           "filledRegion": "CreateHatches", "revisionCloud": "CreatePolylines"}
FESTON = 0.0127                 # longitud de un festón en papel si Revit no la da (½")
ANGULO_FESTON = 2 * math.pi / 3
NO_SE_TRADUCE = {
    "dimension": "Las cotas de Revit no se traducen: Archicad las engancha a puntos de cada elemento, no a "
                 "coordenadas. Acótala a mano en Archicad.",
    "keynote": "Las notas clave no se traducen todavía. Ponla a mano con la herramienta Etiqueta de Archicad.",
}
SELLO_ZONA = "Es la etiqueta de una habitación: en Archicad la zona ya muestra su sello con el nombre y el área."


@dataclass
class AnotacionPlan:
    anotacion: dict
    vista: dict
    accion: str = "crear"            # crear | actualizar | sin_cambios
    lugar: str = ""                  # «piso:0» o «db:<GUID de la sección o de la hoja>»
    anterior: dict | None = None
    padre: str | None = None         # GUID en Archicad del elemento etiquetado
    avisos: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        return self.anotacion["uniqueId"]

    @property
    def tipo(self) -> str:
        return self.anotacion["kind"]

    @property
    def nombre(self) -> str:
        texto = self.anotacion.get("text")
        base = NOMBRE.get(self.tipo, self.tipo)
        return f"{base} «{texto}»" if texto else f"{base} en {self.vista['name']}"

    @property
    def comando(self) -> str:
        if self.tipo == "detailCurve":
            return COMANDO[self.anotacion["curve"]["type"]]
        return COMANDO[self.tipo]

    @property
    def firma(self) -> dict:
        """El sitio no entra: se compara aparte al aplicar, cuando ya se sabe."""
        return {**self.anotacion, "category": "Annotation:" + self.tipo, "route": self.vista.get("route", "N"),
                "viewUniqueId": self.vista["uniqueId"]}


@dataclass
class PlanAnotaciones:
    anotaciones: list[AnotacionPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)   # (uniqueId, nombre, motivo)
    ventanas: dict[str, dict] = field(default_factory=dict)  # lugar «db:…» → entrada de su vista (el clon) en el estado
    sobrantes: list[tuple[str, dict]] = field(default_factory=list)  # (uniqueId, entrada): líneas o textos de una tabla
                                                                     # que ya no están (la tabla tiene menos filas)

    @property
    def hay_cambios(self) -> bool:
        return any(a.accion != "sin_cambios" for a in self.anotaciones)

    def describir(self) -> list[str]:
        if not self.anotaciones and not self.omitidos:
            return []
        cuenta: dict[str, int] = {}
        propias = [a for a in self.anotaciones if not a.vista.get("bimbridgeTable")]
        nuevas = [a for a in propias if a.accion != "sin_cambios"]
        for a in nuevas:
            cuenta[NOMBRE[a.tipo].lower()] = cuenta.get(NOMBRE[a.tipo].lower(), 0) + 1
        lineas = [f"Crear o actualizar {len(nuevas)} anotaciones: " + ", ".join(f"{n} {t}" for t, n in cuenta.items())] \
            if nuevas else []
        if len(nuevas) < len(propias):
            lineas.append(f"{len(propias) - len(nuevas)} anotaciones ya coinciden")
        tablas = {a.vista["uniqueId"] for a in self.anotaciones if a.vista.get("bimbridgeTable")}
        cambiadas = {a.vista["uniqueId"] for a in self.anotaciones if a.vista.get("bimbridgeTable") and a.accion != "sin_cambios"}
        if cambiadas or self.sobrantes:
            lineas.append(f"Dibujar {len(cambiadas | {u.split('#')[0] for u, _ in self.sobrantes})} tablas en sus hojas de trabajo")
        if len(tablas - cambiadas):
            lineas.append(f"{len(tablas - cambiadas)} tablas ya coinciden")
        if self.omitidos:
            lineas.append(f"{len(self.omitidos)} no se traducen (cotas, notas clave o etiquetas de habitación)")
        return lineas


def planificar(lista_vistas: list[dict], modelo: dict, estado: EstadoMapeo | None = None) -> PlanAnotaciones:
    """Lo que se puede saber antes de importar: qué se traduce, qué no y qué ya está igual. El sitio se decide al
    aplicar (depende de las vistas que se creen)."""
    plan = PlanAnotaciones()
    habitaciones = {r["uniqueId"] for r in (modelo.get("elements") or {}).get("rooms", [])}
    for v in lista_vistas:
        if v.get("viewType") == "ThreeD" or (v.get("viewType") == "Schedule" and not v.get("bimbridgeTable")):
            continue
        for a in v.get("annotations", []):
            p = AnotacionPlan(a, v)
            if p.tipo in NO_SE_TRADUCE:
                plan.omitidos.append((p.uid, p.nombre, NO_SE_TRADUCE[p.tipo]))
            elif p.tipo == "tag" and a["taggedUniqueId"] in habitaciones:
                plan.omitidos.append((p.uid, p.nombre, SELLO_ZONA))
            elif p.tipo == "tag" and not a.get("text", "").strip():
                plan.omitidos.append((p.uid, p.nombre, "La etiqueta no muestra texto en Revit."))
            else:
                anterior = estado.entradas.get(p.uid) if estado is not None else None
                if anterior is not None and anterior["kind"] == "annotation":
                    p.anterior = anterior
                    p.accion = "sin_cambios" if estado.clasificar(p.firma) == "sin_cambios" else "actualizar"
                plan.anotaciones.append(p)
    if estado is not None:
        actuales = {a.uid for a in plan.anotaciones}
        tablas = tuple(v["uniqueId"] + "#" for v in lista_vistas if v.get("bimbridgeTable"))
        plan.sobrantes = [(u, e) for u, e in estado.entradas.items()
                          if e["kind"] == "annotation" and tablas and u.startswith(tablas) and u not in actuales]
    return plan


def _borrar_sobrantes(c, plan: PlanAnotaciones, estado: EstadoMapeo) -> None:
    por_lugar: dict[str, list[str]] = {}
    for u, e in plan.sobrantes:
        por_lugar.setdefault(e.get("place", ""), []).append(u)
    for lugar, uids in por_lugar.items():
        if lugar and _abrir(c, lugar, plan.ventanas):
            c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": estado.entradas[u]["archicadGuid"]}} for u in uids]})
        for u in uids:
            estado.olvidar(u)


# --- aplicar --------------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: AnotacionPlan
    guid: str | None = None
    errores: list[str] = field(default_factory=list)


def _lugar_de_vista(v: dict, estado: EstadoMapeo, modelo: dict, pisos) -> tuple[str, dict | None] | None:
    """(lugar, entrada del Mapa de Vistas) de una vista ya importada; None si no llegó a Archicad."""
    entrada = estado.entradas.get(v["uniqueId"])
    if entrada is None or entrada["kind"] != "navigator":
        return None
    if v["viewType"] in vistas.AVISO_PLANTA or v["viewType"] == "FloorPlan":
        nivel = next((n for n in modelo.get("levels", []) if n["uniqueId"] == v.get("levelUniqueId")), None)
        if nivel is None:
            return None
        return f"piso:{piso_para(nivel, 0.0, pisos)[0].indice}", entrada
    if not entrada.get("sourceGuid"):
        return None
    return f"db:{entrada['sourceGuid'].upper()}", entrada


def _abrir(c, lugar: str, ventanas: dict[str, dict]) -> bool:
    """Pone delante el sitio donde se dibuja: la planta del piso o el clon de la sección u hoja."""
    if lugar.startswith("piso:"):
        vistas.abrir_planta(c, int(lugar[5:]))
        return True
    entrada = ventanas.get(lugar)
    if entrada is None:
        return False
    try:
        r = c.tapir("ChangeWindow", {"navigatorItemId": {"guid": entrada["archicadGuid"]}})
    except ErrorArchicad:
        return False
    return bool(r.get("success", True))


def _arco(curva: dict) -> dict:
    c, s, e = curva["center"], curva["start"], curva["end"]
    angulo = float(curva["arcAngle"])
    inicio = math.atan2(s["y"] - c["y"], s["x"] - c["x"])
    if angulo < 0:
        # Archicad dibuja los arcos en sentido antihorario: se empieza por el otro extremo.
        inicio = math.atan2(e["y"] - c["y"], e["x"] - c["x"])
    return {"origin": _xy(c), "radius": float(curva["radius"]), "begAngle": round(inicio, 9),
            "endAngle": round(inicio + abs(angulo), 9)}


def _xy(p: dict) -> dict:
    return {"x": round(float(p["x"]), 6), "y": round(float(p["y"]), 6)}


def _puntos_curva(curva: dict) -> list[tuple[float, float]]:
    """Los puntos de un tramo del boceto, del inicio al final (un arco, en cuerdas cortas)."""
    s, e = curva["start"], curva["end"]
    if curva["type"] != "arc":
        return [(s["x"], s["y"]), (e["x"], e["y"])]
    c, r, ang = curva["center"], float(curva["radius"]), float(curva["arcAngle"])
    inicio = math.atan2(s["y"] - c["y"], s["x"] - c["x"])
    n = max(2, math.ceil(abs(ang) / (math.pi / 12)))
    return [(c["x"] + r * math.cos(inicio + ang * k / n), c["y"] + r * math.sin(inicio + ang * k / n)) for k in range(n + 1)]


def festones(a: dict, escala: float) -> tuple[list[dict], list[dict]]:
    """Contorno de la nube como polilínea cerrada: cada tramo partido en festones de la longitud de Revit (en papel,
    × la escala de la vista), cada uno un arco hacia fuera."""
    poli: list[tuple[float, float]] = []
    for curva in a["curves"]:
        for q in _puntos_curva(curva):
            if not poli or math.dist(poli[-1], q) > 1e-6:
                poli.append(q)
    if len(poli) > 2 and math.dist(poli[0], poli[-1]) <= 1e-6:
        poli.pop()
    largo = float(a.get("arcLength") or FESTON) * max(float(escala or 1), 1)
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poli, poli[1:] + poli[:1]))
    # Un arco positivo queda a la derecha de su cuerda: hacia fuera si el contorno va en sentido antihorario.
    signo = 1 if area > 0 else -1
    puntos: list[tuple[float, float]] = []
    cerrado = poli + poli[:1] if len(poli) > 2 else poli
    for (x0, y0), (x1, y1) in zip(cerrado, cerrado[1:]):
        n = max(1, round(math.dist((x0, y0), (x1, y1)) / largo))
        puntos += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    puntos.append(cerrado[-1])
    coords = [_xy({"x": x, "y": y}) for x, y in puntos]
    arcos = [{"begIndex": k, "endIndex": k + 1, "arcAngle": round(signo * ANGULO_FESTON, 9)} for k in range(len(puntos) - 1)]
    return coords, arcos


def _datos(p: AnotacionPlan, piso: int | None, rellenos: dict[str, str]) -> dict:
    a = p.anotacion
    suelo = {} if piso is None else {"floorInd": piso}
    if p.tipo == "revisionCloud":
        coords, arcos = festones(a, float(p.vista.get("scale") or 1))
        return {"coordinates": coords, "arcs": arcos, **suelo}
    if p.tipo == "text":
        d = {"coordinate": {**_xy(a["position"]), "z": 0.0}, "text": a["text"],
             "angle": float(a.get("angle", 0.0)), "justification": a.get("justification", "Left")}
        if a.get("height"):
            d["height"] = round(float(a["height"]) * 1000, 3)   # metros en papel → mm
        estilo = {"anchor": a["anchor"]} if a.get("anchor") else {}
        estilo |= a.get("textStyle") or {}                      # las celdas de las tablas (tablas.py)
        if estilo:
            d["style"] = estilo
        if piso is not None:
            d["floorIndex"] = piso
        return d
    if p.tipo == "tag":
        d = {"labelClass": "Text", "text": a["text"], "begCoordinate": _xy(a["position"]),
             "leaderLine": {"hasLeaderLine": bool(a.get("hasLeader"))}, **suelo}
        if p.padre:
            d["parentElementId"] = {"guid": p.padre}
        return d
    if p.tipo == "detailCurve":
        curva = a["curve"]
        if curva["type"] == "arc":
            return {**_arco(curva), **suelo}
        return {"begCoordinate": _xy(curva["start"]), "endCoordinate": _xy(curva["end"]), **suelo}
    # Región rellena: solo el contorno exterior (Tapir no crea tramas con huecos).
    bucle = Bucle.del_contrato(a["outline"][0])
    coords, arcos = bucle.payload()
    n = len(coords)
    d = {"coordinates": coords, **suelo}
    if arcos:
        d["arcs"] = [{**x, "endIndex": x["endIndex"] % n} for x in arcos]
    for nombre in (a.get("foregroundPattern"), a.get("regionType")):
        if nombre and _clave(nombre) in rellenos:
            d["fillId"] = {"guid": rellenos[_clave(nombre)]}
            break
    return d


def aplicar(c, plan: PlanAnotaciones, estado: EstadoMapeo, modelo: dict) -> list[Resultado]:
    resultados: list[Resultado] = []
    if not plan.anotaciones:
        return resultados
    pisos = pisos_de(c.tapir("GetStories")["stories"])
    ventanas = plan.ventanas
    nubes = {p.uid for p in plan.anotaciones if p.tipo == "revisionCloud"}
    for p in plan.anotaciones:
        r = Resultado(p)
        resultados.append(r)
        sitio = _lugar_de_vista(p.vista, estado, modelo, pisos)
        if sitio is None:
            r.errores.append(f"Su vista «{p.vista['name']}» no llegó a Archicad: la anotación no tiene dónde ir.")
            continue
        p.lugar, entrada = sitio
        if p.lugar.startswith("db:"):
            ventanas[p.lugar] = entrada
        if p.tipo == "tag" and p.anotacion["taggedUniqueId"] in nubes:
            p.padre = None          # etiqueta de una nube: va como texto suelto (Archicad no etiqueta polilíneas)
        elif p.tipo == "tag":
            p.padre = estado.guid_de(p.anotacion["taggedUniqueId"])
            if p.padre is None:
                p.avisos.append("El elemento etiquetado no se importó: la etiqueta queda suelta, sin asociar.")
        if p.tipo == "filledRegion" and len(p.anotacion["outline"]) > 1:
            p.avisos.append("La región tiene huecos: Archicad la crea sin ellos.")
        if p.accion == "sin_cambios" and p.anterior.get("place") != p.lugar:
            p.accion = "actualizar"   # su sección se rehízo o su nivel cambió de piso
    pendientes = [r for r in resultados if not r.errores and r.plan.accion != "sin_cambios"]
    for r in resultados:
        if r.plan.accion == "sin_cambios":
            r.guid = r.plan.anterior["archicadGuid"]
    if plan.sobrantes:
        _borrar_sobrantes(c, plan, estado)
        if not pendientes:
            vistas.abrir_planta(c)
    if not pendientes:
        return resultados

    # 1 · Lo que cambió se borra en su sitio de antes (si una sección se rehízo, ya no existe y no hay nada que borrar).
    viejos: dict[str, list[str]] = {}
    for r in pendientes:
        if r.plan.anterior is not None:
            viejos.setdefault(r.plan.anterior.get("place", ""), []).append(r.plan.anterior["archicadGuid"])
    for lugar, guids in viejos.items():
        if lugar and _abrir(c, lugar, ventanas):
            c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})

    # 2 · Se crea sitio por sitio, con su ventana delante.
    rellenos = {}
    if any(r.plan.tipo == "filledRegion" for r in pendientes):
        rellenos = {_clave(h["name"]): h["attributeId"]["guid"] for h in leer_cabeceras(c, ("Fill",))["Fill"]}
    por_lugar: dict[str, list[Resultado]] = {}
    for r in pendientes:
        por_lugar.setdefault(r.plan.lugar, []).append(r)
    for lugar, grupo in por_lugar.items():
        if not _abrir(c, lugar, ventanas):
            for r in grupo:
                r.errores.append("No se pudo abrir su vista en Archicad.")
            continue
        piso = int(lugar[5:]) if lugar.startswith("piso:") else None
        por_comando: dict[str, list[Resultado]] = {}
        for r in grupo:
            por_comando.setdefault(r.plan.comando, []).append(r)
        for comando, lote in por_comando.items():
            clave = {"CreateTexts": "textsData", "CreateLabels": "labelsData", "CreateLineElements": "linesData",
                     "CreateArcs": "arcsData", "CreateHatches": "hatchesData",
                     "CreatePolylines": "polylinesData"}[comando]
            salida = _lote(c, comando, clave, [_datos(r.plan, piso, rellenos) for r in lote], "elements",
                           [pendiente(r.plan, tipo="annotation", lugar=lugar) for r in lote])
            for r, e in zip(lote, salida):
                if "elementId" in e:
                    r.guid = e["elementId"]["guid"]
                else:
                    r.errores.append(f"{comando} falló en Archicad: {e.get('error', {}).get('message', e)}")
    vistas.abrir_planta(c)
    return resultados


def leer_detalles(c, guids: list[str]) -> dict:
    """P17: los detalles de líneas, arcos y tramas no cumplen el esquema publicado de Tapir; se leen sin validarlos."""
    validar = getattr(c, "validar_respuestas", None)
    if validar is not None:
        c.validar_respuestas = False
    try:
        return c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})
    finally:
        if validar is not None:
            c.validar_respuestas = validar


def comprobar(c, plan: PlanAnotaciones, resultados: list[Resultado]) -> dict[int, list[str]]:
    """Relee textos y líneas recién creados: la posición tiene que coincidir (±1 mm)."""
    fallos: dict[int, list[str]] = {}
    por_lugar: dict[str, list[Resultado]] = {}
    for r in resultados:
        if r.guid and not r.errores and r.plan.accion != "sin_cambios" and r.plan.tipo in ("text", "detailCurve"):
            por_lugar.setdefault(r.plan.lugar, []).append(r)
    for lugar, grupo in por_lugar.items():
        if not _abrir(c, lugar, plan.ventanas):
            continue
        detalles = leer_detalles(c, [r.guid for r in grupo])
        for r, d in zip(grupo, detalles.get("detailsOfElements", [])):
            if "error" in d:
                fallos.setdefault(id(r), []).append(f"No se pudo releer: {d['error'].get('message', '')}")
                continue
            det, a = d.get("details", {}), r.plan.anotacion
            if r.plan.tipo == "text":
                esperado, leido = a["position"], det.get("position")
            elif a["curve"]["type"] == "line":
                esperado, leido = a["curve"]["start"], det.get("begCoordinate")
            else:
                esperado, leido = a["curve"]["center"], det.get("origin")
            if leido is None or math.dist((esperado["x"], esperado["y"]), (leido["x"], leido["y"])) > TOLERANCIA:
                fallos.setdefault(id(r), []).append(f"Quedó en {leido}, no en ({esperado['x']}, {esperado['y']}).")
    if por_lugar:
        vistas.abrir_planta(c)
    return fallos


def describir(r: Resultado) -> str:
    p = r.plan
    sitio = f"en la planta del piso {p.lugar[5:]}" if p.lugar.startswith("piso:") else f"en la vista «{p.vista['name']}»"
    if p.tipo == "tag":
        return f"Etiqueta {'asociada' if p.padre else 'suelta'} {sitio}"
    if p.tipo == "detailCurve":
        return f"{'Arco' if p.anotacion['curve']['type'] == 'arc' else 'Línea'} {sitio}"
    return f"{NOMBRE[p.tipo]} {sitio}"
