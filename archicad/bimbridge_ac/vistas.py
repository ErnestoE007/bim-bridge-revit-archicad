"""Fase 14 · Vistas: cada vista de Revit como vista del Mapa de Vistas de Archicad, con su nombre y su escala, dentro
de la carpeta «Revit» (una subcarpeta por tipo).

Cómo se crea (pruebas P16, P16b y P16c, AC29 + Tapir 1.7.1):
- Planta: se clona el piso del Mapa del Proyecto (CloneProjectMapItemToViewMap), se renombra el clon
  (RenameNavigatorItem; el piso conserva su nombre) y se le pone la escala (SetViewSettings drawingScale = 100 para 1:100).
- Sección, alzado y detalle: CreateSections con la línea de la caja de recorte de Revit. Archicad mira a la IZQUIERDA de
  inicio → fin y corta hasta `depth`. La línea va de origen + derecha·min.x a origen + derecha·max.x, con
  derecha = arriba × dirección hacia el observador: así su izquierda es justo hacia donde mira Revit.
  La sección nueva se busca en el Mapa del Proyecto por su nombre entre las que no estaban antes, y se clona.
- CreateSections y DeleteElements fallan si la ventana activa no es una planta: antes se abre la planta con ChangeWindow.
- Vista de dibujo, leyenda y tabla (tablas.py): Hoja de Trabajo (CreateWorksheets) clonada al Mapa de Vistas. Archicad no deja borrar hojas
  de trabajo ni sus clones por la API, así que se reutiliza la que ya se creó (por su ID de referencia).
- Vistas 3D: no se traducen (Tapir no crea Documentos 3D).
Los ajustes que no son de la planta (techos reflejados, planos de áreas) quedan como planta normal y se avisa.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .diario import pendiente
from .estado_mapeo import EstadoMapeo
from .muros import _error, _lote, piso_para, pisos_de

ETIQUETA = "Vistas"
CARPETA = "Revit"
SUBCARPETA = {"FloorPlan": "Plantas", "CeilingPlan": "Plantas", "AreaPlan": "Plantas", "EngineeringPlan": "Plantas",
              "Section": "Secciones", "Elevation": "Alzados", "Detail": "Detalles", "DraftingView": "Hojas de trabajo",
              "Legend": "Hojas de trabajo", "Schedule": "Tablas"}
NOMBRE_TIPO = {"FloorPlan": "Planta", "CeilingPlan": "Plano de techo", "AreaPlan": "Plano de áreas",
               "EngineeringPlan": "Planta de estructura", "Section": "Sección", "Elevation": "Alzado", "Detail": "Detalle",
               "DraftingView": "Vista de dibujo", "Legend": "Leyenda", "ThreeD": "Vista 3D", "Schedule": "Tabla"}
AVISO_PLANTA = {
    "CeilingPlan": "Archicad no tiene plano de techo reflejado: es una planta del piso; ajusta las Opciones de Vista del Modelo a mano.",
    "AreaPlan": "Archicad no tiene planos de áreas: es una planta del piso.",
    "EngineeringPlan": "Es una planta del piso; la combinación de capas de estructura se elige a mano.",
}
SUFIJO_PLANTA = {"CeilingPlan": " (plano de techo)", "AreaPlan": " (plano de áreas)", "EngineeringPlan": " (estructura)"}
PROFUNDIDAD_POR_DEFECTO = 1000.0   # sin plano lejano en Revit (alzados, secciones sin recorte): ver todo


@dataclass
class VistaPlan:
    vista: dict
    accion: str                       # crear | actualizar | sin_cambios
    nivel: dict | None = None
    linea: tuple[dict, dict] | None = None
    profundidad: float | None = None
    anterior: dict | None = None       # entrada del estado de la importación anterior
    avisos: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        return self.vista["uniqueId"]

    @property
    def nombre(self) -> str:
        return self.vista["name"]

    @property
    def tipo(self) -> str:
        return self.vista["viewType"]

    @property
    def nombre_archicad(self) -> str:
        """En Revit una planta de techo puede llamarse igual que la de suelo; en el Mapa de Vistas se distinguen."""
        return self.nombre + SUFIJO_PLANTA.get(self.tipo, "")

    @property
    def escala(self) -> int:
        return int(self.vista["scale"])

    @property
    def forma(self) -> str:
        """planta | seccion | hoja: cómo se crea en Archicad."""
        if self.tipo in AVISO_PLANTA or self.tipo == "FloorPlan":
            return "planta"
        return "hoja" if self.tipo in ("DraftingView", "Legend", "Schedule") else "seccion"

    @property
    def firma(self) -> dict:
        """Lo que decide si hay que rehacerla: todo menos las anotaciones, que van aparte."""
        base = {k: v for k, v in self.vista.items() if k != "annotations"}
        return {**base, "category": self.tipo, "route": self.vista.get("route", "N")}

    @property
    def referencia(self) -> str:
        """ID de referencia de la hoja de trabajo: fijo por vista, para reutilizarla al reimportar."""
        return "RVT-" + self.uid[-8:].upper()


@dataclass
class PlanVistas:
    vistas: list[VistaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    externos: list[tuple[str, str, str]] = field(default_factory=list)   # (uniqueId, nombre, external/…)

    @property
    def todos(self) -> list[VistaPlan]:
        return self.vistas

    @property
    def hay_cambios(self) -> bool:
        return any(p.accion != "sin_cambios" for p in self.vistas)

    def describir(self) -> list[str]:
        lineas = []
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            grupos: dict[str, int] = {}
            for p in self.vistas:
                if p.accion == accion:
                    grupos[SUBCARPETA[p.tipo]] = grupos.get(SUBCARPETA[p.tipo], 0) + 1
            if grupos:
                lineas.append(f"{verbo} en el Mapa de Vistas: " + ", ".join(f"{n} {k.lower()}" for k, n in grupos.items()))
        sin = sum(1 for p in self.vistas if p.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} vistas ya coinciden")
        return lineas


# --- geometría ----------------------------------------------------------------------------------

def linea_de_corte(vista: dict) -> tuple[dict, dict]:
    """Inicio y fin de la línea de sección en planta, de modo que Archicad mire hacia donde mira Revit."""
    o, d, a = vista["origin"], vista["viewDirection"], vista["upDirection"]
    if abs(float(d["z"])) > 0.9:
        raise ValueError("la vista mira en vertical")
    # derecha = arriba × dirección
    dx = a["y"] * d["z"] - a["z"] * d["y"]
    dy = a["z"] * d["x"] - a["x"] * d["z"]
    largo = (dx * dx + dy * dy) ** 0.5
    if largo < 1e-6:
        raise ValueError("la vista mira en vertical")
    dx, dy = dx / largo, dy / largo
    x0, x1 = float(vista["cropBox"]["min"]["x"]), float(vista["cropBox"]["max"]["x"])
    inicio = {"x": round(o["x"] + dx * x0, 6), "y": round(o["y"] + dy * x0, 6)}
    fin = {"x": round(o["x"] + dx * x1, 6), "y": round(o["y"] + dy * x1, 6)}
    return inicio, fin


def profundidad_de(vista: dict) -> float:
    """El plano lejano de Revit; si no recorta (los alzados nunca lo hacen), sin límite práctico. La z de la caja de
    recorte no vale: en un alzado mide 3,048 m aunque se vea todo."""
    if vista.get("farClipOffset"):
        return float(vista["farClipOffset"])
    return PROFUNDIDAD_POR_DEFECTO


# --- plan -----------------------------------------------------------------------------------------

def externo(nombre: str, ruta: Path) -> tuple[str, str]:
    """Mensaje y pista del informe para una vista que llega además como PDF o DWG (Tapir no coloca archivos externos)."""
    if ruta.suffix.lower() == ".pdf":
        mensaje = f"La vista «{nombre}» es 3D: va como PDF para que la tengas en un Plano."
    else:
        mensaje = f"La vista «{nombre}» tiene cotas que no se traducen: va además como DWG, con sus cotas."
    return mensaje, f"Colócalo a mano (en un Plano o en una planta) con Archivo → Contenido Externo → Colocar Dibujo Externo…: {ruta}"


def planificar(vistas: list[dict], modelo: dict, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanVistas:
    """`vivos`: navigatorItemId (en mayúsculas) de los elementos que hay hoy en el Mapa de Vistas."""
    vivos = vivos or set()
    plan = PlanVistas()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    actuales = set()
    alzados = False
    for v in vistas:
        actuales.add(v["uniqueId"])
        nombre, tipo = v["name"], v["viewType"]
        if v.get("externalFile"):
            plan.externos.append((v["uniqueId"], nombre, v["externalFile"]))
        if tipo == "ThreeD":
            plan.omitidos.append((v["uniqueId"], nombre, "Las vistas 3D no se traducen: Archicad no deja crear Documentos 3D "
                                                         "desde fuera. Crea la vista 3D a mano si la necesitas."))
            continue
        if tipo == "Schedule" and not v.get("bimbridgeTable"):
            continue                # la tabla llega por schedules/*.json (tablas.py)
        p = VistaPlan(v, "crear")
        if p.forma == "planta":
            p.nivel = niveles.get(v.get("levelUniqueId", ""))
            if p.nivel is None:
                plan.omitidos.append((v["uniqueId"], nombre, "Su nivel no viene en el paquete."))
                continue
            if tipo in AVISO_PLANTA:
                p.avisos.append(AVISO_PLANTA[tipo])
        elif p.forma == "seccion":
            try:
                p.linea = linea_de_corte(v)
            except ValueError:
                # Una llamada de detalle sobre una planta: mira en vertical.
                plan.omitidos.append((v["uniqueId"], nombre, "Es un detalle en planta: Archicad no lo crea desde fuera. "
                                                             "Usa la herramienta Detalle sobre la planta."))
                continue
            p.profundidad = profundidad_de(v)
            if tipo == "Elevation":
                alzados = True
            if tipo == "Detail":
                p.avisos.append("Archicad lo crea como sección con el ancho del recorte de Revit; recorta la altura a mano.")
        if v.get("templateName"):
            p.avisos.append(f"Plantilla de vista de Revit «{v['templateName']}»: elige la combinación de capas y el juego "
                            "de plumas en Archicad.")
        if estado is not None and (entrada := estado.entradas.get(p.uid)) and entrada["kind"] == "navigator":
            if entrada["archicadGuid"].upper() in vivos:
                p.anterior = entrada
                p.accion = "sin_cambios" if estado.clasificar(p.firma) == "sin_cambios" else "actualizar"
            elif p.forma != "planta":
                # El clon se borró a mano, pero la hoja de trabajo sigue (se vuelve a clonar) o la sección sigue (se
                # borra y se rehace, para no dejarla repetida).
                p.anterior = entrada
        plan.vistas.append(p)
    if alzados:
        plan.avisos.append("Los alzados de Revit llegan como secciones de Archicad (miran igual y con la misma profundidad).")
    if estado is not None:
        for uid, entrada in estado.entradas.items():
            if entrada["kind"] == "navigator" and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} vistas importadas antes ya no están en Revit: no se borran en Archicad.")
    return plan


# --- navegador ----------------------------------------------------------------------------------

def nodos(arbol: dict) -> list[dict]:
    salida, pila = [], [arbol]
    while pila:
        n = pila.pop()
        salida.append(n)
        pila.extend(h.get("navigatorItem", h) for h in reversed(n.get("children", [])))
    return salida


def arbol(c, mapa: str) -> dict:
    return c.tapir("GetNavigatorItemTree", {"navigatorMapId": mapa})["navigatorItemTree"]


def leer_vivos(c) -> set[str]:
    return {n["navigatorItemId"]["guid"].upper() for n in nodos(arbol(c, "PublicViewMap"))}


def _hijo(nodo: dict, nombre: str) -> dict | None:
    for h in nodo.get("children", []):
        h = h.get("navigatorItem", h)
        if h.get("name") == nombre and h.get("type") in ("FolderItem", "UndefinedItem"):
            return h
    return None


def carpeta(c, nombres: list[str]) -> dict:
    """navigatorItemId de la carpeta Revit/<subcarpeta> del Mapa de Vistas; la crea si falta."""
    raiz = arbol(c, "PublicViewMap")
    # P16e: la raíz («???») envuelve la carpeta del proyecto, y ahí es donde CreateViewMapFolder sin padre deja la
    # carpeta nueva. Si se busca en la raíz no se encuentra nunca y Archicad crea «Revit (1)», «Revit (2)»…
    hijos = [h.get("navigatorItem", h) for h in raiz.get("children", [])]
    nodo = hijos[0] if len(hijos) == 1 and hijos[0].get("type") == "FolderItem" else raiz
    padre = None
    for nombre in nombres:
        hallado = _hijo(nodo, nombre) if nodo is not None else None
        if hallado is None:
            datos = {"folderName": nombre}
            if padre is not None:
                datos["parentNavigatorItemId"] = padre
            padre = c.tapir("CreateViewMapFolder", datos)["navigatorItemId"]
            nodo = None
        else:
            padre = hallado["navigatorItemId"]
            nodo = hallado
    return padre


def abrir_planta(c, indice: int = 0) -> None:
    """CreateSections y DeleteElements solo funcionan con una planta delante (P16)."""
    pisos = [n for n in nodos(arbol(c, "ProjectMap")) if n.get("type") == "StoryItem"]
    piso = next((n for n in pisos if n.get("prefix") == str(indice)), pisos[0] if pisos else None)
    if piso is not None:
        c.tapir("ChangeWindow", {"navigatorItemId": piso["navigatorItemId"]})


# --- aplicar --------------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: VistaPlan
    guid: str | None = None            # navigatorItemId de la vista en el Mapa de Vistas
    origen: str | None = None          # GUID de la sección (CutPlane) o navigatorItemId de la hoja de trabajo
    accion: str = "crear"
    piso: int | None = None
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _origen_anterior(p: VistaPlan) -> str | None:
    return p.anterior.get("sourceGuid") if p.anterior else None


def _piso_de_corte(p: VistaPlan, pisos) -> int:
    """El piso donde se dibuja la marca: el que cae dentro de la altura de la vista, el más cercano a la cota 0; si
    ninguno, el de debajo de la vista."""
    z = float(p.vista["origin"]["z"])
    lo, hi = z + float(p.vista["cropBox"]["min"]["y"]), z + float(p.vista["cropBox"]["max"]["y"])
    dentro = [s for s in pisos if lo - 0.01 <= s.cota <= hi + 0.01]
    if dentro:
        return min(dentro, key=lambda s: abs(s.cota)).indice
    debajo = [s for s in pisos if s.cota <= lo + 0.01]
    return (max(debajo, key=lambda s: s.cota) if debajo else min(pisos, key=lambda s: s.cota)).indice


def aplicar(c, plan: PlanVistas) -> list[Resultado]:
    resultados = [Resultado(p, accion=p.accion, avisos=list(p.avisos)) for p in plan.vistas]
    for r in resultados:
        if r.accion == "sin_cambios":
            r.guid = r.plan.anterior["archicadGuid"]
            r.origen = _origen_anterior(r.plan)
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]
    if not pendientes:
        return resultados
    pisos = pisos_de(c.tapir("GetStories")["stories"])
    proyecto = nodos(arbol(c, "ProjectMap"))
    vivos = leer_vivos(c) if any(r.plan.forma == "hoja" and r.plan.anterior for r in pendientes) else set()
    carpetas: dict[str, dict] = {}

    def carpeta_de(tipo: str) -> dict:
        nombre = SUBCARPETA[tipo]
        if nombre not in carpetas:
            carpetas[nombre] = carpeta(c, [CARPETA, nombre])
        return carpetas[nombre]

    # 1 · Lo que se rehace: los clones de plantas y secciones viejos y las secciones viejas se borran.
    viejos_clon = [r for r in pendientes if r.plan.anterior and r.plan.forma != "hoja" and r.accion == "actualizar"]
    if viejos_clon:
        for r, item in zip(viejos_clon, _lote(c, "DeleteNavigatorItems", "navigatorItemIds",
                                               [{"navigatorItemId": {"guid": r.plan.anterior["archicadGuid"]}} for r in viejos_clon],
                                               "executionResults")):
            if (e := _error(item)) is not None:
                r.avisos.append(f"No se pudo borrar la vista anterior: {e}")
    viejas_secciones = [g for r in pendientes if r.plan.forma == "seccion" and (g := _origen_anterior(r.plan))]
    if viejas_secciones:
        abrir_planta(c)
        _lote(c, "DeleteElements", "elements", [{"elementId": {"guid": g}} for g in viejas_secciones], "executionResults")

    # 2 · Origen de cada vista en el Mapa del Proyecto
    origen_item: dict[int, dict] = {}
    pisos_mapa = {n.get("prefix"): n for n in proyecto if n.get("type") == "StoryItem"}
    for r in (r for r in pendientes if r.plan.forma == "planta"):
        piso, _ = piso_para(r.plan.nivel, 0.0, pisos)
        r.piso = piso.indice
        item = pisos_mapa.get(str(piso.indice))
        if item is None:
            r.errores.append(f"No encuentro el piso {piso.indice} «{piso.nombre}» en el Mapa del Proyecto.")
        else:
            origen_item[id(r)] = item["navigatorItemId"]

    secciones = [r for r in pendientes if r.plan.forma == "seccion"]
    if secciones:
        antes = {n["navigatorItemId"]["guid"] for n in proyecto if n.get("type") == "SectionItem"}
        abrir_planta(c)
        datos = []
        for r in secciones:
            r.piso = _piso_de_corte(r.plan, pisos)
            inicio, fin = r.plan.linea
            datos.append({"startCoordinate": inicio, "endCoordinate": fin, "depth": round(r.plan.profundidad, 6),
                          "floorIndex": r.piso, "name": r.plan.nombre_archicad})
        for r, item in zip(secciones, _lote(c, "CreateSections", "sectionsData", datos, "elements",
                                           [pendiente(r.plan, tipo="navigator", es_origen=True) for r in secciones])):
            if (e := _error(item)) is not None:
                r.errores.append(f"CreateSections: {e}")
            else:
                r.origen = item["elementId"]["guid"]
        nuevas = [n for n in nodos(arbol(c, "ProjectMap")) if n.get("type") == "SectionItem"
                  and n["navigatorItemId"]["guid"] not in antes]
        for r in (r for r in secciones if r.origen):
            hallada = next((n for n in nuevas if n.get("name") == r.plan.nombre_archicad), None)
            if hallada is None:
                r.errores.append("La sección se creó, pero no la encuentro en el Mapa del Proyecto.")
            else:
                nuevas.remove(hallada)
                origen_item[id(r)] = hallada["navigatorItemId"]

    hojas = [r for r in pendientes if r.plan.forma == "hoja"]
    if hojas:
        por_referencia = {n.get("uiId"): n for n in proyecto if n.get("type") == "WorksheetDrawingItem"}
        crear = [r for r in hojas if r.plan.referencia not in por_referencia]
        for r, item in zip(crear, _lote(c, "CreateWorksheets", "worksheetsData",
                                        [{"name": r.plan.nombre_archicad, "referenceId": r.plan.referencia} for r in crear], "databases")):
            if (e := _error(item)) is not None:
                r.errores.append(f"CreateWorksheets: {e}")
        if crear:
            por_referencia = {n.get("uiId"): n for n in nodos(arbol(c, "ProjectMap")) if n.get("type") == "WorksheetDrawingItem"}
        for r in hojas:
            if r.errores:
                continue
            item = por_referencia.get(r.plan.referencia)
            if item is None:
                r.errores.append("La hoja de trabajo no aparece en el Mapa del Proyecto.")
                continue
            r.origen = item["navigatorItemId"]["guid"]
            origen_item[id(r)] = item["navigatorItemId"]
            if item.get("name") != r.plan.nombre_archicad:
                respuesta = c.tapir("RenameNavigatorItem", {"navigatorItemId": item["navigatorItemId"], "newName": r.plan.nombre_archicad})
                if (e := _error(respuesta)) is not None:
                    r.avisos.append(f"No se pudo renombrar la hoja de trabajo: {e}")
            if r.plan.anterior and r.plan.anterior["archicadGuid"].upper() in vivos:
                r.guid = r.plan.anterior["archicadGuid"]

    # 3 · Clonar al Mapa de Vistas, renombrar y poner la escala
    clonar = [r for r in pendientes if id(r) in origen_item and not r.errores and r.guid is None]
    for r, item in zip(clonar, _lote(c, "CloneProjectMapItemToViewMap", "viewsData",
                                     [{"navigatorItemId": origen_item[id(r)], "parentNavigatorItemId": carpeta_de(r.plan.tipo)}
                                      for r in clonar], "navigatorItems",
                                     [pendiente(r.plan, tipo="navigator", origen=r.origen) for r in clonar])):
        if (e := _error(item)) is not None:
            r.errores.append(f"CloneProjectMapItemToViewMap: {e}")
        else:
            r.guid = item["navigatorItemId"]["guid"]
    listos = [r for r in pendientes if r.guid and not r.errores]
    for r in listos:
        respuesta = c.tapir("RenameNavigatorItem", {"navigatorItemId": {"guid": r.guid}, "newName": r.plan.nombre_archicad})
        if (e := _error(respuesta)) is not None:
            r.errores.append(f"RenameNavigatorItem: {e}")
    con_escala = [r for r in listos if not r.errores]
    for r, item in zip(con_escala, _lote(c, "SetViewSettings", "navigatorItemIdsWithViewSettings",
                                         [{"navigatorItemId": {"guid": r.guid}, "viewSettings": {"drawingScale": r.plan.escala}}
                                          for r in con_escala], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la escala 1:{r.plan.escala}: {e}")
    abrir_planta(c)
    return resultados


# --- comprobar ------------------------------------------------------------------------------------

def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    salida: dict[int, list[str]] = {}
    hechos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    if not hechos:
        return salida
    por_id = {n["navigatorItemId"]["guid"].upper(): n for n in nodos(arbol(c, "PublicViewMap"))}
    con_escala = hechos
    ajustes = c.tapir("GetViewSettings", {"navigatorItemIds": [{"navigatorItemId": {"guid": r.guid}} for r in con_escala]}
                      ).get("viewSettings", []) if con_escala else []
    escala_de = {id(r): a for r, a in zip(con_escala, ajustes)}
    for r in hechos:
        fallos = []
        nodo = por_id.get(r.guid.upper())
        if nodo is None:
            fallos.append("No aparece en el Mapa de Vistas.")
        elif nodo.get("name") != r.plan.nombre_archicad:
            fallos.append(f"En el Mapa de Vistas se llama «{nodo.get('name')}».")
        if (a := escala_de.get(id(r))) is not None:
            if (e := _error(a)) is not None:
                if r.plan.forma != "hoja":
                    fallos.append(f"No se pudo releer la escala: {e}")
            elif int(a.get("drawingScale", 0)) != r.plan.escala:
                fallos.append(f"La escala es 1:{a.get('drawingScale')} y en Revit 1:{r.plan.escala}.")
        salida[id(r)] = fallos
    return salida


def comando_de(p: VistaPlan) -> str:
    return {"planta": "CloneProjectMapItemToViewMap", "seccion": "CreateSections", "hoja": "CreateWorksheets"}[p.forma]


def describir(r: Resultado) -> str:
    p = r.plan
    texto = f"{NOMBRE_TIPO[p.tipo]} en Revit/{SUBCARPETA[p.tipo]}, escala 1:{p.escala}"
    if p.forma == "seccion":
        a, b = p.linea
        largo = ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5
        texto += f", línea de {largo:.2f} m y profundidad {p.profundidad:.2f} m"
    return texto
