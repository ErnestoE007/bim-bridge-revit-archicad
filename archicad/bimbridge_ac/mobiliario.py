"""Fase 11 · Mobiliario, aparatos sanitarios y modelos genéricos de Revit en Archicad.

Dos caminos por ejemplar:
- Objeto GDL, si `config/family_to_gdl.json` tiene mapeo para su familia y el objeto existe de verdad en la biblioteca
  cargada (GetAvailableLibraryParts). Si el nombre no está en la biblioteca, se avisa y va como Forma.
- Forma con su cuerpo exacto (el que Revit manda en `geometryKey`) en todos los demás casos, y siempre para las
  familias in situ. Nunca una caja.

Cómo se coloca un objeto (prueba P12, AC29 + Tapir 1.7.1):
- CreateObjects no aplica `dimensions` a la geometría: el objeto sale con sus medidas por defecto. A, B y ZZYZX se
  cambian después con SetGDLParametersOfElements, y no todos los objetos los respetan (una mesa de comedor fija su
  fondo y su alto).
- Cada objeto tiene su origen en un sitio (esquina, centro, centro de un lado), así que no basta con el punto de
  inserción de Revit: tras crearlo se mide su caja y se mueve (MoveElements) para que su centro y su base coincidan
  con los del cuerpo de Revit. Si el tamaño no cuadra, se avisa.

El piso de Archicad sale de dónde está el cuerpo (su altura media), no del nivel de Revit: un mueble que en Revit
cuelga del Sótano con un desfase de +3 m está en Planta baja, y ahí tiene que verse en la planta. Si no coinciden, se
avisa.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import losas
from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import pendiente
from .estado_mapeo import EstadoMapeo
from .muros import FormaPlan, _error, _id, _lote, caja_malla, cuerpo_forma, piso_para, pisos_de

ETIQUETA = "Mobiliario y familias"
LISTAS = ("familyInstances", "genericForms")
TOLERANCIA = 0.02            # metros: centro y medidas de la caja (los objetos GDL redondean)
TOLERANCIA_FORMA = 0.001

Caja = tuple[float, float, float, float, float, float]   # x mín, x máx, y mín, y máx, z mín, z máx


@dataclass
class ObjetoPlan:
    """Ejemplar de Revit → objeto de la biblioteca de Archicad."""
    elemento: dict
    nombre: str
    nivel: dict
    capa: str
    objeto: str              # nombre del objeto GDL
    malla: dict              # cuerpo de Revit: de él sale la caja que tiene que ocupar el objeto
    accion: str
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def caja(self) -> Caja:
        return caja_malla(self.malla)

    @property
    def firma(self) -> dict:
        return {**self.elemento, "destino": {"objeto": self.objeto, "capa": self.capa, "caja": [round(v, 4) for v in self.caja]}}


@dataclass
class PlanMobiliario:
    objetos: list[ObjetoPlan] = field(default_factory=list)
    formas: list[FormaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str]] = field(default_factory=list)
    eliminados: list[tuple[str, str]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def todos(self) -> list:
        return [*self.objetos, *self.formas]

    @property
    def hay_cambios(self) -> bool:
        return any(p.accion != "sin_cambios" for p in self.todos)

    def describir(self) -> list[str]:
        lineas = []
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            n_obj = sum(1 for p in self.objetos if p.accion == accion)
            n_forma = sum(1 for p in self.formas if p.accion == accion)
            partes = []
            if n_obj:
                partes.append(f"{n_obj} como objeto de la biblioteca")
            if n_forma:
                partes.append(f"{n_forma} como Forma con su cuerpo exacto")
            if partes:
                lineas.append(f"{verbo} {' y '.join(partes)}")
        sin = sum(1 for p in self.todos if p.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} ya coinciden")
        return lineas


def _nombre(e: dict) -> str:
    familia = e.get("familyName") or "Modelo in situ"
    tipo = e.get("typeName")
    return f"{familia} «{tipo}»" if tipo else familia


def hay_mapeos(modelo: dict, config: Configuracion) -> bool:
    return any(config.gdl_para(e.get("familyName", ""), e.get("typeName")) is not None
               for e in (modelo.get("elements") or {}).get("familyInstances", []))


def leer_biblioteca(c) -> set[str]:
    """Nombres de los objetos que la biblioteca cargada tiene de verdad."""
    partes = c.tapir("GetAvailableLibraryParts", {"filterByTypeId": "Object"}).get("libraryParts", [])
    return {p["documentName"] for p in partes if p.get("documentName")}


def leer_vivos(c) -> set[str]:
    vivos = set()
    for tipo in ("Object", "Morph"):
        vivos |= {e["elementId"]["guid"].upper() for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", [])}
    return vivos


def planificar(modelo: dict, config: Configuracion, biblioteca: set[str], estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanMobiliario:
    vivos = vivos or set()
    plan = PlanMobiliario()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    plantas = sorted((n for n in niveles.values() if n.get("isBuildingStory")), key=lambda n: float(n["elevation"]))
    geometrias = modelo.get("geometries") or {}
    elementos = modelo.get("elements") or {}
    actuales: set[str] = set()
    sin_objeto: dict[str, int] = {}

    for lista in LISTAS:
        for e in elementos.get(lista, []):
            nombre = _nombre(e)
            actuales.add(e["uniqueId"])
            nivel = niveles.get(e.get("levelUniqueId", ""))
            if nivel is None:
                plan.omitidos.append((e["uniqueId"], nombre, "Su nivel no está en el paquete."))
                continue
            malla = geometrias.get(e.get("geometryKey", ""))
            if malla is None:
                plan.omitidos.append((e["uniqueId"], nombre, "No trae su cuerpo 3D."))
                continue
            avisos = []
            donde = piso_del_cuerpo(malla, plantas)
            if donde is not None and donde["uniqueId"] != nivel["uniqueId"]:
                avisos.append(f"En Revit cuelga del nivel «{nivel['name']}», pero está en «{donde['name']}»: va a ese piso.")
                nivel = donde
                # El piso entra en la firma: si cambia, el elemento se vuelve a crear en el piso bueno.
                e = {**e, "pisoArchicad": donde["uniqueId"]}
            capa, _ = config.capa_para(e["category"], e.get("typeName"))
            mapeo = config.gdl_para(e.get("familyName", ""), e.get("typeName")) if lista == "familyInstances" else None
            if mapeo is not None and mapeo["libraryPartName"] not in biblioteca:
                sin_objeto[mapeo["libraryPartName"]] = sin_objeto.get(mapeo["libraryPartName"], 0) + 1
                mapeo = None
            p: ObjetoPlan | FormaPlan
            if mapeo is not None:
                p = ObjetoPlan(e, nombre, nivel, capa, mapeo["libraryPartName"], malla, "crear", avisos=avisos)
                plan.objetos.append(p)
            else:
                p = FormaPlan(e, nombre, malla, nivel, capa, "crear", avisos=avisos)
                plan.formas.append(p)
            p.accion, p.guid = losas._accion(estado, p.firma, vivos)

    for objeto, n in sin_objeto.items():
        plan.avisos.append(f"El objeto «{objeto}» del mapeo no está en la biblioteca cargada de Archicad: "
                           f"{n} {'ejemplar va' if n == 1 else 'ejemplares van'} como Forma con su cuerpo exacto. "
                           "Corrige el mapeo en Revit (paso 2 de Exportar a Archicad).")
    if estado is not None:
        categorias = _categorias(elementos)
        for uid, entrada in estado.entradas.items():
            if (entrada["category"] in categorias and uid not in actuales
                    and entrada["archicadGuid"].upper() in vivos):
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} elementos importados antes ya no están en Revit: no se borran en Archicad.")
    return plan


def piso_del_cuerpo(malla: dict, plantas: list[dict]) -> dict | None:
    """La planta en la que está la altura media del cuerpo (la más alta cuya cota no la supera)."""
    if not plantas:
        return None
    z0, z1 = caja_malla(malla)[4:]
    medio = (z0 + z1) / 2
    debajo = [n for n in plantas if float(n["elevation"]) <= medio + 1e-6]
    return debajo[-1] if debajo else plantas[0]


def _categorias(elementos: dict) -> set[str]:
    return {e["category"] for lista in LISTAS for e in elementos.get(lista, [])}


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: ObjetoPlan | FormaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _caja_leida(item: dict) -> Caja:
    b = item["boundingBox3D"]
    return b["xMin"], b["xMax"], b["yMin"], b["yMax"], b["zMin"], b["zMax"]


def _centro(c: Caja) -> tuple[float, float]:
    return (c[0] + c[1]) / 2, (c[2] + c[3]) / 2


def payload_objeto(p: ObjetoPlan, piso_indice: int) -> dict:
    loc = p.elemento["location"]
    return {"libraryPartName": p.objeto, "floorIndex": piso_indice,
            "coordinates": {"x": float(loc["x"]), "y": float(loc["y"]), "z": float(loc["z"])},
            "angle": float(p.elemento.get("rotation") or 0.0), "reflected": bool(p.elemento.get("mirrored"))}


def parametros_gdl(p: ObjetoPlan) -> list[dict]:
    """A, B y ZZYZX con la caja de la familia de Revit (ancho, fondo, alto)."""
    s = p.elemento["size"]
    return [{"name": n, "value": float(s[k])} for n, k in (("A", "x"), ("B", "y"), ("ZZYZX", "z")) if float(s[k]) > 0]


def movimiento(p: ObjetoPlan, leida: Caja) -> dict[str, float]:
    """Lo que hay que mover el objeto para que su caja quede centrada sobre la del cuerpo de Revit y apoye a su cota."""
    (ex, ey), (lx, ly) = _centro(p.caja), _centro(leida)
    return {"x": round(ex - lx, 6), "y": round(ey - ly, 6), "z": round(p.caja[4] - leida[4], 6)}


def aplicar(c, plan: PlanMobiliario) -> list[Resultado]:
    capas = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Layer",))["Layer"]}
    pisos = pisos_de(c.tapir("GetStories")["stories"])
    resultados = [Resultado(p, p.guid, p.accion, avisos=list(p.avisos)) for p in plan.todos]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]

    # Ni un objeto ni una Forma tienen nada que dependa de ellos: cambiar es borrar y volver a crear.
    viejos = [r for r in pendientes if r.accion == "actualizar"]
    for r, item in zip(viejos, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejos], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")
    pendientes = [r for r in pendientes if not r.errores]

    def piso(r: Resultado) -> int:
        return piso_para(r.plan.nivel, 0.0, pisos)[0].indice

    formas = [r for r in pendientes if isinstance(r.plan, FormaPlan)]
    datos = [{"basePoint": {"x": 0.0, "y": 0.0, "z": 0.0}, "floorIndex": piso(r), "body": cuerpo_forma(r.plan.malla)}
             for r in formas]
    for r, item in zip(formas, _lote(c, "CreateMorphs", "morphsData", datos, "elements", [pendiente(r.plan) for r in formas])):
        if (e := _error(item)) is not None:
            r.errores.append(f"CreateMorphs: {e}")
            r.guid = None
        else:
            r.guid = r.plan.guid = item["elementId"]["guid"]

    objetos = [r for r in pendientes if isinstance(r.plan, ObjetoPlan)]
    for r, item in zip(objetos, _lote(c, "CreateObjects", "objectsData", [payload_objeto(r.plan, piso(r)) for r in objetos],
                                      "elements", [pendiente(r.plan) for r in objetos])):
        if (e := _error(item)) is not None:
            r.errores.append(f"CreateObjects: {e}")
            r.guid = None
        else:
            r.guid = r.plan.guid = item["elementId"]["guid"]
    objetos = [r for r in objetos if r.guid]
    if objetos:
        _ajustar_objetos(c, objetos)

    creados = [r for r in pendientes if r.guid]
    con_capa = [r for r in creados if _clave(r.plan.capa) in capas]
    for r in creados:
        if _clave(r.plan.capa) not in capas:
            r.avisos.append(f"No encuentro la capa «{r.plan.capa}».")
    for r, item in zip(con_capa, _lote(c, "SetDetailsOfElements", "elementsWithDetails",
                                       [{"elementId": {"guid": r.guid}, "details": {"layerIndex": capas[_clave(r.plan.capa)]}}
                                        for r in con_capa], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa «{r.plan.capa}»: {e}")
    return resultados


def _ajustar_objetos(c, objetos: list[Resultado]) -> None:
    """Medidas de Revit en A, B y ZZYZX, y después mover cada objeto a donde está el cuerpo de Revit."""
    con_medidas = [r for r in objetos if parametros_gdl(r.plan)]
    for r, item in zip(con_medidas, _lote(c, "SetGDLParametersOfElements", "elementsWithGDLParameters",
                                          [{"elementId": {"guid": r.guid}, "gdlParameters": parametros_gdl(r.plan)}
                                           for r in con_medidas], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"El objeto no aceptó las medidas de Revit ({e}).")
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": [_id(r.guid) for r in objetos]}).get("boundingBoxes3D", [])
    mover = []
    for r, item in zip(objetos, cajas):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo medir el objeto para colocarlo ({e}): queda en el punto de inserción de Revit.")
            continue
        v = movimiento(r.plan, _caja_leida(item))
        if max(abs(x) for x in v.values()) > 1e-6:
            mover.append((r, v))
    for (r, _v), item in zip(mover, _lote(c, "MoveElements", "elementsWithMoveVectors",
                                         [{"elementId": {"guid": r.guid}, "moveVector": v} for r, v in mover],
                                         "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo mover el objeto a su sitio ({e}).")


# --- comprobar ---------------------------------------------------------------------------------

def revisar(p: ObjetoPlan | FormaPlan, leida: Caja) -> tuple[list[str], list[str]]:
    """(fallos, avisos). La Forma tiene que ocupar la caja de Revit al milímetro; el objeto, estar centrado y
    apoyado (±2 cm). Que un objeto de la biblioteca no adopte el tamaño de Revit solo avisa."""
    esperada = caja_malla(p.malla)
    if isinstance(p, FormaPlan):
        fuera = max(abs(a - b) for a, b in zip(leida, esperada))
        return ([] if fuera <= TOLERANCIA_FORMA else [f"La caja de la Forma se desvía {fuera * 1000:.0f} mm de la de Revit."]), []
    fallos, avisos = [], []
    (ex, ey), (lx, ly) = _centro(esperada), _centro(leida)
    desvio = max(abs(ex - lx), abs(ey - ly), abs(esperada[4] - leida[4]))
    if desvio > TOLERANCIA:
        fallos.append(f"El objeto quedó {desvio * 100:.0f} cm fuera de donde está en Revit.")
    medidas_e = (esperada[1] - esperada[0], esperada[3] - esperada[2], esperada[5] - esperada[4])
    medidas_l = (leida[1] - leida[0], leida[3] - leida[2], leida[5] - leida[4])
    if any(abs(a - b) > TOLERANCIA for a, b in zip(medidas_e, medidas_l)):
        avisos.append(f"«{p.objeto}» ocupa {_medidas(medidas_l)} y en Revit {_medidas(medidas_e)}: el objeto de la "
                      "biblioteca no adopta todas las medidas. Si tiene que coincidir, quita su mapeo y irá como Forma.")
    return fallos, avisos


def _medidas(m: tuple[float, float, float]) -> str:
    return " × ".join(f"{v:.2f}" for v in m) + " m"


def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    salida: dict[int, list[str]] = {}
    nuevos = [r for r in resultados if r.guid and not r.errores and r.accion != "sin_cambios"]
    if not nuevos:
        return salida
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": [_id(r.guid) for r in nuevos]}).get("boundingBoxes3D", [])
    for r, item in zip(nuevos, cajas):
        if (e := _error(item)) is not None:
            salida[id(r)] = [f"No se pudo releer: {e}"]
            continue
        fallos, avisos = revisar(r.plan, _caja_leida(item))
        r.avisos.extend(avisos)
        salida[id(r)] = fallos
    return salida


def comando_de(p) -> str:
    return "CreateMorphs" if isinstance(p, FormaPlan) else "CreateObjects"


def describir(r: Resultado) -> str:
    p = r.plan
    x0, x1, y0, y1, z0, z1 = caja_malla(p.malla)
    medidas = f"{x1 - x0:.2f} × {y1 - y0:.2f} × {z1 - z0:.2f} m"
    if isinstance(p, ObjetoPlan):
        return f"Objeto «{p.objeto}» de la biblioteca, caja {medidas}, capa «{p.capa}»"
    in_situ = " (modelo in situ)" if p.elemento.get("isInPlace") else ""
    return f"Forma con su cuerpo exacto{in_situ}: {len(p.malla['faces'])} caras, caja {medidas}, capa «{p.capa}»"
