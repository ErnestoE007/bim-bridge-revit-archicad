"""Fase 18 · Reimportación: lo borrado en Revit, lo editado a mano en Archicad y la reserva en Teamwork.

- Borrados en Revit: un elemento del estado de mapeo que ya no viene en el paquete, de una categoría que sí se
  exportó (model.exportedCategories; los paquetes de antes no lo traen y se usan las que vienen), y que sigue vivo
  en Archicad. Solo se borra si el usuario marca la casilla en la vista previa.
- Editados a mano: al acabar cada importación se guarda una huella de lo que Archicad tiene de cada elemento (caja
  3D al milímetro, piso y capa). Si al reimportar la huella ya no coincide y el elemento se va a rehacer o borrar,
  se avisa antes: lo editado a mano se pierde.
- Teamwork: antes de cambiar o borrar, se reservan esos elementos (ReserveElements).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from .estado_mapeo import EstadoMapeo

ETIQUETA = "Eliminados en Revit"
CAMPO_HUELLA = "archicadHash"

# Lo que se elige al exportar (categoría del asistente de Revit) → categorías que deja en el estado de mapeo.
SUBCATEGORIAS = {
    "OST_Stairs": ("OST_StairsRun", "OST_StairsLandings"),
    "VINCULOS": ("OST_RvtLinks",),
}

NOMBRES = {
    "OST_Walls": "muros", "OST_Doors": "puertas", "OST_Windows": "ventanas", "OST_Floors": "suelos",
    "OST_Ceilings": "techos", "OST_Roofs": "cubiertas", "OST_Columns": "pilares", "OST_StructuralColumns": "pilares",
    "OST_StructuralFraming": "vigas", "OST_StructuralFoundation": "cimentaciones", "OST_Stairs": "escaleras",
    "OST_StairsRun": "tramos de escalera", "OST_StairsLandings": "descansos", "OST_StairsRailing": "barandillas",
    "OST_Rooms": "habitaciones", "OST_Toposolid": "terrenos", "OST_Topography": "terrenos",
    "OST_Furniture": "muebles", "OST_PlumbingFixtures": "aparatos sanitarios", "OST_GenericModel": "modelos genéricos",
    "OST_PipeCurves": "tuberías", "OST_DuctCurves": "conductos", "OST_SWallRectOpening": "huecos en muro",
    "OST_ShaftOpening": "huecos de patinillo", "OST_FloorOpening": "huecos en suelo", "OST_RvtLinks": "modelos vinculados",
    "OST_Rebar": "armaduras", "OST_LightingFixtures": "luminarias", "OST_LightingDevices": "interruptores", "OST_ElectricalFixtures": "tomacorrientes",
    "OST_ElectricalEquipment": "equipos eléctricos", "OST_Sprinklers": "rociadores", "OST_Casework": "mobiliario fijo",
}


def _ids(nodo, uids: set[str], categorias: set[str]) -> None:
    """Todos los UniqueId y categorías del paquete, también los de dentro (tramos y descansos de una escalera…)."""
    if isinstance(nodo, dict):
        if isinstance(nodo.get("uniqueId"), str):
            uids.add(nodo["uniqueId"])
        if isinstance(nodo.get("category"), str):
            categorias.add(nodo["category"])
        for v in nodo.values():
            _ids(v, uids, categorias)
    elif isinstance(nodo, list):
        for v in nodo:
            _ids(v, uids, categorias)


def categorias_cubiertas(modelo: dict) -> set[str]:
    uids: set[str] = set()
    presentes: set[str] = set()
    _ids(modelo.get("elements") or {}, uids, presentes)
    elegidas = set(modelo.get("exportedCategories") or [])
    cubiertas = presentes | elegidas
    for padre, hijas in SUBCATEGORIAS.items():
        if padre in cubiertas:
            cubiertas |= set(hijas)
    if modelo.get("links"):
        cubiertas.add("OST_RvtLinks")
    return cubiertas


def uids_del_paquete(modelo: dict) -> set[str]:
    uids: set[str] = set()
    _ids(modelo.get("elements") or {}, uids, set())
    uids |= {l["uniqueId"] for l in modelo.get("links") or []}
    return uids


@dataclass
class Borrable:
    uid: str
    guid: str
    categoria: str

    @property
    def nombre(self) -> str:
        return NOMBRES.get(self.categoria, self.categoria).rstrip("s") if self.categoria else "elemento"


@dataclass
class PlanEliminados:
    elementos: list[Borrable] = field(default_factory=list)
    editados: list[str] = field(default_factory=list)          # descripciones de lo editado a mano que se va a pisar
    borrar: bool = False                                        # lo marca el usuario en la vista previa

    def resumen(self) -> str:
        cuenta: dict[str, int] = {}
        for b in self.elementos:
            n = NOMBRES.get(b.categoria, b.categoria or "otros")
            cuenta[n] = cuenta.get(n, 0) + 1
        return ", ".join(f"{v} {k}" for k, v in sorted(cuenta.items(), key=lambda kv: (-kv[1], kv[0])))

    def describir(self) -> list[str]:
        if not self.elementos:
            return []
        return [f"{len(self.elementos)} elementos importados antes ya no están en Revit ({self.resumen()}). "
                "Solo se borran en Archicad si marcas «Borrar también en Archicad»."]

    @property
    def avisos(self) -> list[str]:
        if not self.editados:
            return []
        return [f"Editado a mano en Archicad desde la última importación; se rehace con lo de Revit y se pierde lo "
                f"editado: {d}" for d in self.editados]


def planificar(modelo: dict, estado: EstadoMapeo | None, vivos: set[str]) -> PlanEliminados:
    plan = PlanEliminados()
    if not estado:
        return plan
    actuales = uids_del_paquete(modelo)
    cubiertas = categorias_cubiertas(modelo)
    vivos = {g.upper() for g in vivos}
    for uid, e in estado.entradas.items():
        if e["kind"] != "element" or uid.split("#")[0] in actuales:
            continue
        if e["category"] in cubiertas and e["archicadGuid"].upper() in vivos:
            plan.elementos.append(Borrable(uid, e["archicadGuid"], e["category"]))
    return plan


def sin_los_borrables(planes, plan: PlanEliminados) -> None:
    """Los avisos de cada etapa sobre lo borrado en Revit los sustituye esta sección: se quitan."""
    for p in planes:
        if not getattr(p, "eliminados", None):
            continue
        n = len(p.eliminados)
        p.eliminados = []
        p.avisos = [a for a in p.avisos if not (a.startswith(f"{n} ") and "ya no están en" in a)]


def aplicar(c, plan: PlanEliminados, estado: EstadoMapeo | None) -> list[tuple[Borrable, str | None]]:
    """Borra y devuelve (elemento, error o None). Borrar un muro borra sus puertas: lo que ya no existe cuenta como
    borrado."""
    if not plan.elementos:
        return []
    r = c.tapir("DeleteElements", {"elements": [{"elementId": {"guid": b.guid}} for b in plan.elementos]})
    resultados = r.get("executionResults") or [{"success": True}] * len(plan.elementos)
    quedan = {e["elementId"]["guid"].upper() for e in c.tapir("GetAllElements").get("elements", [])}
    salida = []
    for b, item in zip(plan.elementos, resultados):
        if b.guid.upper() in quedan:
            salida.append((b, (item.get("error") or {}).get("message") or "Archicad no lo borró."))
            continue
        if estado is not None:
            estado.olvidar(b.uid)
        salida.append((b, None))
    return salida


# --- huellas de lo que hay en Archicad ------------------------------------------------------------------------

def _lotes(lista: list, n: int = 500):
    for i in range(0, len(lista), n):
        yield lista[i:i + n]


SOLO_CAJA = "caja:"


def huellas(c, guids: list[str], solo_caja: set[str] | frozenset = frozenset()) -> dict[str, str]:
    """GUID → huella de lo que Archicad tiene ahora: caja 3D al milímetro, tipo, piso y capa.

    `solo_caja`: GUID (mayúsculas) de Formas. GetDetailsOfElements devuelve de una Forma su malla entera: con la Casa
    Larrea leer 452 elementos tardó 41 s y 12 Formas grandes 30 s. De ellas basta la caja; su huella lleva el
    prefijo «caja:» para no confundirla con una completa de antes."""
    salida: dict[str, str] = {}
    for lote in _lotes(guids):
        elementos = [{"elementId": {"guid": g}} for g in lote]
        cajas = c.tapir("Get3DBoundingBoxes", {"elements": elementos}).get("boundingBoxes3D", [])
        con_detalle = [e for g, e in zip(lote, elementos) if g.upper() not in solo_caja]
        leidos = iter(c.tapir("GetDetailsOfElements", {"elements": con_detalle}).get("detailsOfElements", [])
                      if con_detalle else [])
        detalles = [None if g.upper() in solo_caja else next(leidos, None) for g in lote]
        for g, caja, det in zip(lote, cajas, detalles):
            if g.upper() in solo_caja:
                b = caja.get("boundingBox3D") if isinstance(caja, dict) else None
                datos = {"caja": {k: round(v, 3) for k, v in sorted(b.items())} if b else None}
                salida[g.upper()] = SOLO_CAJA + hashlib.sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()[:59]
                continue
            b = caja.get("boundingBox3D") if isinstance(caja, dict) else None
            datos = {
                "caja": {k: round(v, 3) for k, v in sorted(b.items())} if b else None,
                "tipo": det.get("type") if isinstance(det, dict) else None,
                "piso": det.get("floorIndex") if isinstance(det, dict) else None,
                "capa": det.get("layerIndex") if isinstance(det, dict) else None,
            }
            salida[g.upper()] = hashlib.sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()
    return salida


def guardar_huellas(c, estado: EstadoMapeo, vivos: set[str]) -> None:
    """Al acabar: la huella de cada elemento importado que sigue vivo, para notar luego si se editó a mano."""
    vivos = {g.upper() for g in vivos}
    entradas = [(u, e) for u, e in estado.entradas.items()
                if e["kind"] == "element" and e["archicadGuid"].upper() in vivos and e["command"] != "CreateHotlinkInstances"]
    calculadas = huellas(c, [e["archicadGuid"] for _u, e in entradas], _formas(e for _u, e in entradas))
    for _u, e in entradas:
        if (h := calculadas.get(e["archicadGuid"].upper())) is not None:
            e[CAMPO_HUELLA] = h


def editados(c, estado: EstadoMapeo, uids: dict[str, str]) -> list[str]:
    """De `uids` (UniqueId → nombre para el usuario), los que se editaron a mano desde la última importación."""
    con_huella = {u: estado.entradas[u] for u in uids if u in estado.entradas and estado.entradas[u].get(CAMPO_HUELLA)}
    ahora = huellas(c, [e["archicadGuid"] for e in con_huella.values()], _formas(con_huella.values()))
    # Una huella completa de antes y una «solo caja» de ahora no se comparan: no es que se editara.
    return [uids[u] for u, e in con_huella.items()
            if ahora.get(e["archicadGuid"].upper()) not in (None, e[CAMPO_HUELLA])
            and ahora[e["archicadGuid"].upper()].startswith(SOLO_CAJA) == e[CAMPO_HUELLA].startswith(SOLO_CAJA)]


def _formas(entradas) -> set[str]:
    return {e["archicadGuid"].upper() for e in entradas if e.get("command") == "CreateMorphs"}


# --- Teamwork --------------------------------------------------------------------------------------------------

def reservar(c, guids: list[str]) -> list[str]:
    """Reserva en Teamwork lo que se va a cambiar o borrar. Devuelve avisos de lo que no se pudo reservar."""
    if not guids:
        return []
    r = c.tapir("ReserveElements", {"elements": [{"elementId": {"guid": g}} for g in guids]})
    if isinstance(r, dict) and r.get("success") is False:
        return [f"No se pudieron reservar los elementos en Teamwork: {(r.get('error') or {}).get('message', r)}"]
    fallidos = [g for g, item in zip(guids, (r or {}).get("executionResults") or []) if item.get("success") is False]
    if fallidos:
        return [f"{len(fallidos)} elementos están reservados por otro usuario de Teamwork: no se cambiarán."]
    return []
