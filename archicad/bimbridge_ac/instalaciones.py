"""Tuberías, conductos, bandejas, uniones, accesorios, terminales y equipos de Revit (`elements.mep`) en Archicad.

Todo va como Forma con el cuerpo exacto de Revit, en la capa de instalaciones que diga `config/layers.json`.
Por qué no como tubería o conducto de Archicad (prueba P13, AC29 + Tapir 1.7.1): CreateMEPRoutingElements y
CreateMEPElements responden «Failed to place» con cualquier dato, y dibujar una tubería a mano con la herramienta
Recorrido de Tuberías da «Algunos tipos de elementos no se pueden crear en Archicad»: la licencia no incluye MEP.
La sección y el sistema de Revit quedan en el informe de cada elemento.

El piso sale de dónde está el cuerpo (su altura media), como en el mobiliario; un montante que sube por varias
plantas queda en la de su altura media.
"""
from __future__ import annotations

from . import losas
from .configuracion import Configuracion
from .estado_mapeo import EstadoMapeo
from .mobiliario import (PlanMobiliario, Resultado, aplicar, comprobar, leer_vivos,  # noqa: F401  (los usa importacion)
                         piso_del_cuerpo)
from .muros import FormaPlan, caja_malla

ETIQUETA = "Tuberías y conductos"
LISTA = "mep"

NOMBRES = {
    "OST_PipeCurves": "Tubería", "OST_FlexPipeCurves": "Tubería flexible", "OST_PipeFitting": "Unión de tubería",
    "OST_PipeAccessory": "Accesorio de tubería", "OST_DuctCurves": "Conducto", "OST_FlexDuctCurves": "Conducto flexible",
    "OST_DuctFitting": "Unión de conducto", "OST_DuctAccessory": "Accesorio de conducto",
    "OST_DuctTerminal": "Rejilla o difusor", "OST_MechanicalEquipment": "Equipo mecánico",
    "OST_CableTray": "Bandeja de cables", "OST_Conduit": "Tubo eléctrico",
    "OST_CableTrayFitting": "Unión de bandeja", "OST_ConduitFitting": "Unión de tubo eléctrico",
}
POR_SISTEMA = {"pipe": "Tubería", "duct": "Conducto", "cableTray": "Bandeja de cables", "fitting": "Unión o accesorio",
               "terminal": "Terminal", "equipment": "Equipo"}


def _nombre(e: dict) -> str:
    base = NOMBRES.get(e["category"]) or POR_SISTEMA.get(e.get("system", ""), "Instalación")
    tipo = e.get("typeName")
    return f"{base} «{tipo}»" if tipo else base


def planificar(modelo: dict, config: Configuracion, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanMobiliario:
    vivos = vivos or set()
    plan = PlanMobiliario()
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}
    plantas = sorted((n for n in niveles.values() if n.get("isBuildingStory")), key=lambda n: float(n["elevation"]))
    geometrias = modelo.get("geometries") or {}
    elementos = (modelo.get("elements") or {}).get(LISTA, [])
    actuales: set[str] = set()

    for e in elementos:
        nombre = _nombre(e)
        actuales.add(e["uniqueId"])
        malla = geometrias.get(e.get("geometryKey", ""))
        if malla is None:
            plan.omitidos.append((e["uniqueId"], nombre, "No trae su cuerpo 3D."))
            continue
        nivel = niveles.get(e.get("levelUniqueId", ""))
        donde = piso_del_cuerpo(malla, plantas)
        avisos = []
        if nivel is None and donde is None:
            plan.omitidos.append((e["uniqueId"], nombre, "No tiene nivel y el paquete no trae plantas."))
            continue
        if donde is not None and (nivel is None or donde["uniqueId"] != nivel["uniqueId"]):
            if nivel is not None:
                avisos.append(f"En Revit es del nivel «{nivel['name']}», pero está en «{donde['name']}»: va a ese piso.")
            nivel = donde
            e = {**e, "pisoArchicad": donde["uniqueId"]}
        capa, _ = config.capa_para(e["category"], e.get("typeName"))
        p = FormaPlan(e, nombre, malla, nivel, capa, "crear", avisos=avisos)
        p.accion, p.guid = losas._accion(estado, p.firma, vivos)
        plan.formas.append(p)

    if plan.formas:
        plan.avisos.append("Van como Forma con su forma exacta: esta licencia de Archicad no crea tuberías ni conductos "
                           "nativos. El sistema y la sección de Revit quedan en el informe.")
    categorias = {e["category"] for e in elementos}
    if estado is not None:
        for uid, entrada in estado.entradas.items():
            if entrada["category"] in categorias and uid not in actuales and entrada["archicadGuid"].upper() in vivos:
                plan.eliminados.append((uid, entrada["archicadGuid"]))
    for _uid, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    if plan.eliminados:
        plan.avisos.append(f"{len(plan.eliminados)} elementos importados antes ya no están en Revit: no se borran en Archicad.")
    return plan


def comando_de(_p) -> str:
    return "CreateMorphs"


def _seccion(s: dict | None) -> str | None:
    if not s:
        return None
    if s.get("shape") == "circular":
        return f"Ø {float(s['diameter']) * 1000:.0f} mm"
    if s.get("shape") == "rectangular":
        return f"{float(s['width']) * 1000:.0f} × {float(s['depth']) * 1000:.0f} mm"
    return None


def _largo(eje: dict | None) -> float | None:
    if not eje or eje.get("type") != "line":
        return None
    a, b = eje["start"], eje["end"]
    return sum((float(b[k]) - float(a[k])) ** 2 for k in ("x", "y", "z")) ** 0.5


def describir(r: Resultado) -> str:
    p = r.plan
    e = p.elemento
    partes = [f"Forma con su forma exacta ({len(p.malla['faces'])} caras)"]
    if (s := _seccion(e.get("section"))) is not None:
        partes.append(s)
    if (largo := _largo(e.get("axis"))) is not None:
        partes.append(f"{largo:.2f} m de largo")
    else:
        x0, x1, y0, y1, z0, z1 = caja_malla(p.malla)
        partes.append(f"caja {x1 - x0:.2f} × {y1 - y0:.2f} × {z1 - z0:.2f} m")
    if e.get("systemName"):
        partes.append(f"sistema «{e['systemName']}»")
    partes.append(f"capa «{p.capa}»")
    return ", ".join(partes)
