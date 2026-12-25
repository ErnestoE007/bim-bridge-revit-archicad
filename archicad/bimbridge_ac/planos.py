"""Fase 15 · Planos: cada hoja de Revit como Plano (Layout) de Archicad, con sus vistas colocadas en el mismo sitio y
escala.

Cómo se crea (pruebas P1 y P18, AC29 + Tapir 1.7.1):
- Los Planos van al subconjunto «Revit» del Libro de Planos (y dentro, uno por carpeta del navegador de hojas de
  Revit). CreateLayoutSubset crea el subconjunto pero no devuelve su id: se busca después por su nombre. Archicad no
  deja borrar subconjuntos por la API, así que se reutilizan.
- CreateLayout: el tamaño y los márgenes van en MILÍMETROS (P18; P1 se equivocó: 0,841 crea un papel de 0,841 mm).
  El número de la hoja va como número propio del Plano (customLayoutNumbering) y el Plano Maestro es el de la
  plantilla con el tamaño ISO de la hoja («A1 Horizontal»…).
- Datos del cajetín: los campos del Plano (GetLayoutCustomScheme) que se llaman igual que un parámetro de la hoja de
  Revit («Comprobado por», «Aprobado por»…) reciben su valor con SetLayoutSettings.
- CreateDrawings coloca la vista en el Plano. Las coordenadas del Plano van en METROS con el origen en la esquina
  inferior izquierda del papel. Con clipPolygon el recorte va en coordenadas absolutas del Plano. Dónde deja Archicad
  el origen del plano 2D de la vista depende de la vista, así que tras crearlo se fija `pos` (el origen) con
  SetDetailsOfElements, que no mueve el recorte, y se relee.
- Los dibujos solo se borran con su Plano delante (ChangeWindow).
- Las tablas colocadas van como el dibujo de su hoja de trabajo «Tabla - <nombre>» (etapa Tablas: tablas.py).
- Las revisiones de la hoja van como una tabla «Revisiones <número>» dibujada y colocada en el Plano (tablas.py).
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field

from . import tablas, vistas
from .diario import pendiente
from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo
from .muros import _error, _lote

ETIQUETA = "Planos"
SUBCONJUNTO = "Revit"
TOLERANCIA = 0.002   # ±2 mm en el papel
ISO = {"A0": (1189, 841), "A1": (841, 594), "A2": (594, 420), "A3": (420, 297), "A4": (297, 210)}
NO_TABLAS = "La tabla no viene en el paquete: en Revit, marca «tablas de planificación» (perfil «Todo») al exportar."


def _norm(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " ".join(sin.lower().split())


@dataclass
class DibujoPlan:
    colocada: dict
    vista: dict | None
    accion: str = "crear"            # crear | actualizar | sin_cambios
    anterior: dict | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        return self.colocada["uniqueId"]

    @property
    def nombre(self) -> str:
        return self.colocada.get("title") or (self.vista or {}).get("name") or "Vista"

    @property
    def escala(self) -> int:
        return int((self.vista or {}).get("scale") or 100)

    @property
    def firma(self) -> dict:
        return {**self.colocada, "category": "Viewport", "route": "N", "scale": self.escala}

    def datos(self, vista_guid: str, plano: str) -> dict:
        """CreateDrawings. Con el origen de la vista en la hoja, recorte = marco y position = origen + mín(marco)."""
        o = self.colocada["outline"]
        mn, mx = o["min"], o["max"]
        d = {"navigatorItemId": {"guid": vista_guid}, "layoutDatabaseId": {"guid": plano},
             "drawingScale": self.escala, "angle": float(self.colocada.get("angle", 0.0)), "name": self.nombre}
        origen = self.colocada.get("viewOrigin")
        if origen is not None:
            d["clipPolygon"] = [_xy(mn["x"], mn["y"]), _xy(mx["x"], mn["y"]), _xy(mx["x"], mx["y"]), _xy(mn["x"], mx["y"])]
            d["position"] = _xy(origen["x"] + mn["x"], origen["y"] + mn["y"])
        else:
            d["position"] = _xy(mn["x"], mn["y"])
        return d

    @property
    def esperado(self) -> dict:
        """Lo que GetDetailsOfElements tiene que devolver en `pos`."""
        origen = self.colocada.get("viewOrigin")
        return origen if origen is not None else self.colocada["outline"]["min"]


@dataclass
class HojaPlan:
    hoja: dict
    accion: str = "crear"
    anterior: dict | None = None
    dibujos: list[DibujoPlan] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        return self.hoja["uniqueId"]

    @property
    def nombre(self) -> str:
        return f"{self.hoja['number']} {self.hoja['name']}"

    @property
    def firma(self) -> dict:
        """Lo que decide si hay que cambiar los ajustes del Plano: no las vistas, que van cada una por su lado."""
        base = {k: v for k, v in self.hoja.items() if k not in ("viewports", "schedules", "revisions")}
        return {**base, "category": "Sheet", "route": "N"}

    @property
    def tamano(self) -> tuple[float, float]:
        """Ancho y alto del papel en mm."""
        t = self.hoja.get("titleBlock")
        if t:
            return round(float(t["width"]) * 1000, 3), round(float(t["height"]) * 1000, 3)
        xs = [v["outline"]["max"]["x"] for v in self.hoja["viewports"]] or [0.40]
        ys = [v["outline"]["max"]["y"] for v in self.hoja["viewports"]] or [0.28]
        return round((max(xs) + 0.02) * 1000, 3), round((max(ys) + 0.02) * 1000, 3)


@dataclass
class PlanPlanos:
    hojas: list[HojaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)   # (uniqueId, nombre, motivo)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def hay_cambios(self) -> bool:
        return any(h.accion != "sin_cambios" or any(d.accion != "sin_cambios" for d in h.dibujos) for h in self.hojas)

    def describir(self) -> list[str]:
        if not self.hojas:
            return []
        lineas = []
        nuevos = [h for h in self.hojas if h.accion == "crear"]
        cambiados = [h for h in self.hojas if h.accion == "actualizar"]
        dibujos = sum(1 for h in self.hojas for d in h.dibujos if d.accion != "sin_cambios")
        if nuevos:
            lineas.append(f"Crear {len(nuevos)} planos en el subconjunto «{SUBCONJUNTO}»: "
                          + ", ".join(h.hoja["number"] for h in nuevos))
        if cambiados:
            lineas.append(f"Actualizar {len(cambiados)} planos: " + ", ".join(h.hoja["number"] for h in cambiados))
        if dibujos:
            lineas.append(f"Colocar {dibujos} vistas en los planos")
        if not lineas:
            lineas.append(f"Los {len(self.hojas)} planos ya coinciden")
        return lineas


def planificar(hojas: list[dict], lista_vistas: list[dict], estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None, lista_tablas: list[dict] | None = None) -> PlanPlanos:
    """`vivos`: GUID de base de datos de los Planos que hay ahora en Archicad (si se borró uno, se vuelve a crear).
    `lista_tablas`: las tablas del paquete; las colocadas en una hoja van como el dibujo de su hoja de trabajo."""
    plan = PlanPlanos()
    por_uid = {v["uniqueId"]: v for v in lista_vistas}
    tabla_de = {t["uniqueId"]: t for t in lista_tablas or []}
    vivos = vivos or set()
    for h in hojas:
        p = HojaPlan(h)
        anterior = estado.entradas.get(p.uid) if estado is not None else None
        if anterior is not None and anterior["kind"] == "layout" and anterior["archicadGuid"].upper() in vivos:
            p.anterior = anterior
            p.accion = "sin_cambios" if estado.clasificar(p.firma) == "sin_cambios" else "actualizar"
        if not h.get("titleBlock"):
            p.avisos.append("La hoja no tiene cajetín en Revit: el Plano toma el tamaño de sus vistas.")
        colocadas = list(h.get("viewports", []))
        for t in h.get("schedules", []):
            if t["scheduleUniqueId"] in tabla_de and t["scheduleUniqueId"] in por_uid:
                colocadas.append(tablas.colocada(tabla_de[t["scheduleUniqueId"]], t))
            else:
                plan.omitidos.append((t["uniqueId"], f"Tabla en {h['number']}", NO_TABLAS))
        if h.get("revisions"):
            t = tabla_de.get(tablas.uid_revisiones(h))
            lugar = tablas.lugar_revisiones(t, h) if t is not None and t["uniqueId"] in por_uid else None
            if lugar is not None:
                colocadas.append(tablas.colocada(t, lugar))
            else:
                p.avisos.append("La hoja no tiene cajetín: su tabla de revisiones queda en su hoja de trabajo, sin colocar.")
        for vp in colocadas:
            vista = por_uid.get(vp["viewUniqueId"])
            if vista is not None and vista.get("viewType") == "ThreeD":
                plan.omitidos.append((vp["uniqueId"], vista["name"], "Las vistas 3D no se traducen: no hay qué colocar."))
                continue
            d = DibujoPlan(vp, vista)
            if p.anterior is not None and estado is not None:
                previo = estado.entradas.get(d.uid)
                if previo is not None and previo["kind"] == "drawing":
                    d.anterior = previo
                    d.accion = "sin_cambios" if estado.clasificar(d.firma) == "sin_cambios" else "actualizar"
            if vp.get("viewOrigin") is None:
                d.avisos.append("Revit no dio el origen de la vista: va sin recorte, colocada por su esquina.")
            if abs(float(vp.get("angle", 0.0))) > 1e-6:
                d.avisos.append("La vista está girada en la hoja: comprueba su posición.")
            p.dibujos.append(d)
        plan.hojas.append(p)
    if estado is not None:
        actuales = {h["uniqueId"] for h in hojas}
        plan.eliminados = [(u, estado.entradas[u]["archicadGuid"]) for u in estado.eliminados(actuales, "layout")]
        if plan.eliminados:
            plan.avisos.append(f"{len(plan.eliminados)} planos importados antes ya no están en Revit: no se borran en Archicad.")
    return plan


# --- Libro de Planos ------------------------------------------------------------------------------

def leer_vivos(c) -> set[str]:
    """GUID de base de datos de los Planos del Libro de Planos."""
    planos = [n for n in vistas.nodos(vistas.arbol(c, "LayoutBook")) if n.get("type") == "LayoutItem"]
    if not planos:
        return set()
    r = c.tapir("GetDatabaseIdFromNavigatorItemId",
                {"navigatorItemIds": [{"navigatorItemId": n["navigatorItemId"]} for n in planos]})
    return {d["databaseId"]["guid"].upper() for d in r.get("databases", []) if "databaseId" in d}


def _subconjunto(c, nombres: list[str]) -> dict:
    """navigatorItemId del subconjunto Revit/<carpetas…>; lo crea si falta (y lo busca luego: P18)."""
    raiz = vistas.arbol(c, "LayoutBook")
    libro = next((n for n in vistas.nodos(raiz) if n.get("type") == "BookItem"), raiz)
    nodo = libro
    for nombre in nombres:
        hallado = next((h.get("navigatorItem", h) for h in nodo.get("children", [])
                        if h.get("navigatorItem", h).get("type") == "SubSetItem"
                        and h.get("navigatorItem", h).get("name") == nombre), None)
        if hallado is None:
            c.tapir("CreateLayoutSubset", {"subsetsData": [{"name": nombre, "parentNavigatorItemId": nodo["navigatorItemId"]}]})
            padre = nodo["navigatorItemId"]["guid"]
            arbol = vistas.nodos(vistas.arbol(c, "LayoutBook"))
            nodo_padre = next(n for n in arbol if n["navigatorItemId"]["guid"] == padre)
            hallado = next((h.get("navigatorItem", h) for h in nodo_padre.get("children", [])
                            if h.get("navigatorItem", h).get("type") == "SubSetItem"
                            and h.get("navigatorItem", h).get("name") == nombre), None)
            if hallado is None:
                raise ErrorBimBridge(f"No se pudo crear el subconjunto «{nombre}» en el Libro de Planos.")
        nodo = hallado
    return nodo["navigatorItemId"]


def elegir_maestro(maestros: list[dict], ancho: float, alto: float) -> tuple[dict | None, str | None]:
    """El Plano Maestro con el tamaño ISO y la orientación de la hoja («A1 Horizontal»); si no hay, el primero, con aviso."""
    if not maestros:
        return None, "La plantilla no tiene Planos Maestros: Archicad crea uno vacío."
    largo, corto = max(ancho, alto), min(ancho, alto)
    iso = next((n for n, (l, c) in ISO.items() if abs(largo - l) <= 3 and abs(corto - c) <= 3), None)
    orientacion = "horizontal" if ancho >= alto else "vertical"
    if iso:
        for m in maestros:
            nombre = _norm(m["name"]).split()
            if nombre and nombre[0] == iso.lower() and orientacion in nombre:
                return m, None
        for m in maestros:
            if _norm(m["name"]).split()[:1] == [iso.lower()]:
                return m, f"No hay Plano Maestro «{iso} {orientacion}»: se usa «{m['name']}»."
    return maestros[0], (f"Ningún Plano Maestro tiene el tamaño de la hoja ({ancho:.0f} × {alto:.0f} mm): "
                         f"se usa «{maestros[0]['name']}».")


def _xy(x: float, y: float) -> dict:
    return {"x": round(float(x), 6), "y": round(float(y), 6)}


# --- aplicar --------------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: HojaPlan
    guid: str | None = None             # GUID de base de datos del Plano
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    dibujos: list["ResultadoDibujo"] = field(default_factory=list)


@dataclass
class ResultadoDibujo:
    plan: DibujoPlan
    guid: str | None = None
    vista: str | None = None            # navigatorItemId de la vista en el Mapa de Vistas
    errores: list[str] = field(default_factory=list)


def _abrir_plano(c, guid: str) -> None:
    c.tapir("ChangeWindow", {"windowType": "Layout", "databaseId": {"guid": guid}})


def _ajustes(p: HojaPlan, esquema: list[dict]) -> dict:
    # El tamaño solo se puede cambiar en los Planos Maestros: aquí va el que se eligió al crearlo.
    datos = {"layoutName": p.hoja["name"], "customLayoutNumbering": True, "customLayoutNumber": p.hoja["number"]}
    valores = {_norm(k): v for k, v in (p.hoja.get("parameters") or {}).items() if v not in (None, "")}
    campos = [{"customSchemeKey": e["customSchemeKey"], "customSchemeValue": str(valores[_norm(e["customSchemeName"])])}
              for e in esquema if _norm(e["customSchemeName"]) in valores]
    if campos:
        datos["customData"] = campos
    return datos


def aplicar(c, plan: PlanPlanos, estado: EstadoMapeo) -> list[Resultado]:
    resultados = [Resultado(p) for p in plan.hojas]
    if not resultados:
        return resultados
    pendientes = [r for r in resultados if r.plan.accion != "sin_cambios" or any(d.accion != "sin_cambios" for d in r.plan.dibujos)]
    for r in resultados:
        if r.plan.anterior is not None:
            r.guid = r.plan.anterior["archicadGuid"]
    if not pendientes:
        for r in resultados:
            r.dibujos = [ResultadoDibujo(d, d.anterior["archicadGuid"] if d.anterior else None) for d in r.plan.dibujos]
        return resultados

    esquema = c.tapir("GetLayoutCustomScheme").get("customScheme", [])
    maestros = [n for n in vistas.nodos(vistas.arbol(c, "LayoutBook")) if n.get("type") == "MasterLayoutItem"]

    # 1 · Planos: los nuevos se crean en su subconjunto; los que cambiaron, se ajustan.
    for r in pendientes:
        p = r.plan
        try:
            if p.accion == "crear":
                ancho, alto = p.tamano
                maestro, aviso = elegir_maestro(maestros, ancho, alto)
                if aviso:
                    r.avisos.append(aviso)
                datos = {"layoutName": p.hoja["name"],
                         "parentNavigatorItemId": _subconjunto(c, [SUBCONJUNTO, *p.hoja.get("browserFolders", [])]),
                         "layoutParameters": {"horizontalSize": ancho, "verticalSize": alto, "leftMargin": 0.0,
                                              "topMargin": 0.0, "rightMargin": 0.0, "bottomMargin": 0.0,
                                              "customLayoutNumbering": True, "customLayoutNumber": p.hoja["number"]}}
                if maestro is not None:
                    datos["masterNavigatorItemId"] = maestro["navigatorItemId"]
                else:
                    datos["masterLayoutName"] = f"Revit {ancho:.0f} x {alto:.0f}"
                item = _lote(c, "CreateLayout", "layoutsData", [datos], "databases", [pendiente(p, tipo="layout")])[0]
                if _error(item):
                    r.errores.append(f"CreateLayout: {_error(item)}")
                    continue
                r.guid = item["databaseId"]["guid"]
            ajustes = _ajustes(p, esquema)
            if p.accion != "sin_cambios" and (p.accion == "actualizar" or "customData" in ajustes):
                hecho = c.tapir("SetLayoutSettings", {"layoutsData": [{**ajustes, "layoutDatabaseId": {"guid": r.guid}}]})
                fallo = _error((hecho.get("executionResults") or [{}])[0])
                if fallo:
                    r.avisos.append(f"No se pudieron poner los datos del Plano: {fallo}")
        except ErrorBimBridge as exc:
            r.errores.append(str(exc))

    # 2 · Vistas colocadas: las que cambiaron se borran con su Plano delante y se colocan de nuevo.
    for r in resultados:
        r.dibujos = [ResultadoDibujo(d) for d in r.plan.dibujos]
        if r.errores or r.guid is None:
            continue
        cambiar: list[ResultadoDibujo] = []
        for rd in r.dibujos:
            d = rd.plan
            entrada = estado.entradas.get(d.colocada["viewUniqueId"])
            rd.vista = entrada["archicadGuid"] if entrada and entrada["kind"] == "navigator" else None
            if d.accion == "sin_cambios" and d.anterior is not None and (
                    (d.anterior.get("sourceGuid") or "").upper() != (rd.vista or "").upper()
                    or d.anterior.get("place") != f"db:{r.guid.upper()}"):
                d.accion = "actualizar"     # su vista se rehízo en el Mapa de Vistas
            if d.accion == "sin_cambios":
                rd.guid = d.anterior["archicadGuid"]
                continue
            if rd.vista is None:
                rd.errores.append(f"Su vista «{(d.vista or {}).get('name', d.nombre)}» no llegó a Archicad: no hay qué colocar.")
                continue
            cambiar.append(rd)
        if not cambiar:
            continue
        try:
            _abrir_plano(c, r.guid)
            viejos = [rd.plan.anterior["archicadGuid"] for rd in cambiar if rd.plan.anterior is not None]
            if viejos:
                c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": g}} for g in viejos]})
            salida = _lote(c, "CreateDrawings", "drawingsData", [rd.plan.datos(rd.vista, r.guid) for rd in cambiar], "elements",
                           [pendiente(rd.plan, tipo="drawing", origen=rd.vista, lugar=f"db:{r.guid.upper()}") for rd in cambiar])
        except ErrorBimBridge as exc:
            for rd in cambiar:
                rd.errores.append(str(exc))
            continue
        numeros = []
        for rd, e in zip(cambiar, salida):
            if _error(e):
                rd.errores.append(f"CreateDrawings: {_error(e)}")
                continue
            rd.guid = e["elementId"]["guid"]
            # Archicad no deja el origen de la vista donde dice position (depende de la vista): se lleva a su sitio
            # moviendo pos, que no mueve el recorte (P18c).
            detalles = {"pos": _xy(rd.plan.esperado["x"], rd.plan.esperado["y"])}
            if rd.plan.colocada.get("untitled"):
                detalles["titleLibraryPartIndex"] = -1     # sin título de dibujo (P19)
            if rd.plan.colocada.get("detailNumber"):
                detalles |= {"numberingType": "CustomNumber", "customNumber": rd.plan.colocada["detailNumber"]}
            numeros.append((rd, {"elementId": {"guid": rd.guid}, "details": {"typeSpecificDetails": detalles}}))
        if numeros:
            try:
                hecho = c.tapir("SetDetailsOfElements", {"elementsWithDetails": [x for _, x in numeros]})
                for (rd, _), e in zip(numeros, hecho.get("executionResults", [])):
                    if _error(e):
                        rd.plan.avisos.append(f"No se pudo colocar ni numerar: {_error(e)}")
            except ErrorBimBridge as exc:
                for rd, _ in numeros:
                    rd.plan.avisos.append(f"No se pudo colocar ni numerar: {exc}")
    vistas.abrir_planta(c)
    return resultados


def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    """Relee los dibujos recién colocados: su origen tiene que estar a ±2 mm del de Revit, y su escala, igual."""
    fallos: dict[int, list[str]] = {}
    nuevos = [rd for r in resultados for rd in r.dibujos if rd.guid and not rd.errores and rd.plan.accion != "sin_cambios"]
    if not nuevos:
        return fallos
    detalles = c.tapir("GetDetailsOfElements", {"elements": [{"elementId": {"guid": rd.guid}} for rd in nuevos]})
    for rd, d in zip(nuevos, detalles.get("detailsOfElements", [])):
        if "error" in d:
            fallos.setdefault(id(rd), []).append(f"No se pudo releer: {d['error'].get('message', '')}")
            continue
        det = d.get("details", {})
        esperado, leido = rd.plan.esperado, det.get("pos")
        if leido is None or math.dist((esperado["x"], esperado["y"]), (leido["x"], leido["y"])) > TOLERANCIA:
            fallos.setdefault(id(rd), []).append(
                f"Quedó con el origen en {leido}, no en ({esperado['x']:.4f}, {esperado['y']:.4f}).")
        escala = det.get("drawingScale")
        if escala and abs(1 / float(escala) - rd.plan.escala) > 0.5:
            fallos.setdefault(id(rd), []).append(f"Quedó a 1:{1 / float(escala):.0f}, no a 1:{rd.plan.escala}.")
    return fallos


def describir(r: Resultado) -> str:
    ancho, alto = r.plan.tamano
    colocadas = sum(1 for d in r.dibujos if d.guid and not d.errores)
    return f"Plano {ancho:.0f} × {alto:.0f} mm con {colocadas} vistas"


def describir_dibujo(rd: ResultadoDibujo, hoja: HojaPlan) -> str:
    return f"Vista a 1:{rd.plan.escala} en el plano {hoja.hoja['number']}"
