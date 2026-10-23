"""Información del proyecto: `project` del model.json → campos de Información del proyecto.

Archicad expone sus campos como autotextos (`GetProjectInfoFields`). Los campos estándar se
reconocen por su identificador; lo que no tiene campo estándar se crea como campo propio
(`CreateProjectInfoFields`) con el nombre que tiene en Revit.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Campo del contrato → (identificadores de autotexto posibles, nombre del campo propio si no existe).
# Identificadores comprobados en Archicad 29 en español (16-oct-2026). No hay campo de fecha de emisión.
# Los campos *FULLNAME y *FULLADDRESS los calcula Archicad a partir de las partes y no se
# pueden escribir: SetProjectInfoField no da error pero el valor no se guarda.
CAMPOS_ESTANDAR: dict[str, tuple[tuple[str, ...], str]] = {
    "name": (("PROJECTNAME", "autotext-PROJECTNAME"), "Nombre del proyecto"),
    "number": (("PROJECTNUMBER", "autotext-PROJECTNUMBER"), "Número del proyecto"),
    "clientName": (("CLIENT_GIVENNAME",), "Cliente"),
    "address": (("SITEADDRESS1", "SITE_ADDRESS1", "PROJECT_ADDRESS1"), "Dirección del proyecto"),
    "status": (("PROJECTSTATUS", "PROJECT_STATUS", "autotext-PROJECTSTATUS"), "Estado del proyecto"),
    "issueDate": (("PROJECT_ISSUEDATE", "autotext-PROJECT_ISSUEDATE"), "Fecha de emisión"),
    "author": (("CAD_TECHNICIAN_GIVENNAME",), "Autor"),
    "organizationName": (("CONTACTCOMPANY", "CONTACT_COMPANY"), "Organización"),
    "buildingName": (("BUILDING_NAME", "BUILDINGNAME", "autotext-BUILDING_NAME"), "Nombre del edificio"),
}


@dataclass
class PlanInfo:
    # (id del campo, nombre visible, valor anterior, valor nuevo)
    actualizar: list[tuple[str, str, str, str]] = field(default_factory=list)
    # (nombre del campo nuevo, valor)
    crear: list[tuple[str, str]] = field(default_factory=list)
    sin_cambios: list[str] = field(default_factory=list)

    def describir(self) -> list[str]:
        lineas = [f"{nombre}: \"{antes}\" → \"{nuevo}\"" for _id, nombre, antes, nuevo in self.actualizar]
        lineas += [f"Campo nuevo \"{nombre}\" = \"{valor}\"" for nombre, valor in self.crear]
        return lineas


def _texto(valor: object) -> str:
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    return "" if valor is None else str(valor)


def planificar(campos_archicad: list[dict], proyecto: dict) -> PlanInfo:
    """`campos_archicad`: `fields` de GetProjectInfoFields. `proyecto`: `project` del model.json."""
    plan = PlanInfo()
    por_id = {c["projectInfoId"]: c for c in campos_archicad}
    por_nombre = {c["projectInfoName"].casefold(): c for c in campos_archicad}

    deseados: list[tuple[tuple[str, ...], str, str]] = []
    for clave, (ids, nombre) in CAMPOS_ESTANDAR.items():
        if clave in proyecto:
            deseados.append((ids, nombre, _texto(proyecto[clave])))
    for nombre, valor in (proyecto.get("custom") or {}).items():
        deseados.append(((), nombre, _texto(valor)))

    for ids, nombre, valor in deseados:
        # Un valor vacío en Revit no borra lo que ya hay en Archicad.
        if not valor.strip():
            continue
        campo = next((por_id[i] for i in ids if i in por_id), None) or por_nombre.get(nombre.casefold())
        if campo is None:
            plan.crear.append((nombre, valor))
        elif campo["projectInfoValue"] == valor:
            plan.sin_cambios.append(campo["projectInfoName"])
        else:
            plan.actualizar.append((campo["projectInfoId"], campo["projectInfoName"], campo["projectInfoValue"], valor))
    return plan


def errores_creacion(respuesta: dict) -> list[str]:
    """CreateProjectInfoFields devuelve un error por campo dentro de `fields`, sin fallar el comando."""
    return [f["error"].get("message", "error sin mensaje") for f in respuesta.get("fields", [])
            if isinstance(f, dict) and "error" in f]


def comprobar(campos_finales: list[dict], plan: PlanInfo) -> dict[str, str]:
    """Lo que se pidió escribir y no quedó en Archicad: nombre del campo → motivo."""
    por_id = {c["projectInfoId"]: c for c in campos_finales}
    por_nombre = {c["projectInfoName"].casefold(): c for c in campos_finales}
    fallos = {}
    for campo_id, nombre, _antes, nuevo in plan.actualizar:
        actual = por_id.get(campo_id, {}).get("projectInfoValue", "")
        if actual != nuevo:
            fallos[nombre] = f"\"{nombre}\" no se guardó en Archicad (sigue \"{actual}\")."
    for nombre, valor in plan.crear:
        if por_nombre.get(nombre.casefold(), {}).get("projectInfoValue") != valor:
            # Pasó en Archicad 29 con Tapir 1.7.1: la primera importación crea el campo, pero
            # GetProjectInfoFields no lista los campos propios creados así y los siguientes intentos fallan.
            fallos[nombre] = (f"No puedo comprobar el campo propio \"{nombre}\": Archicad no lo devuelve en la lista. "
                              "Míralo en Archivo → Info → Info Proyecto; si no está, añádelo ahí con ese nombre.")
    return fallos


def payloads(plan: PlanInfo) -> list[tuple[str, dict]]:
    """Comandos a enviar, en orden."""
    llamadas: list[tuple[str, dict]] = []
    for campo_id, _nombre, _antes, nuevo in plan.actualizar:
        llamadas.append(("SetProjectInfoField", {"projectInfoId": campo_id, "projectInfoValue": nuevo}))
    # Crear va al final: en Archicad 29 Tapir 1.7.1 puede rechazarlo, y no debe impedir lo demás.
    if plan.crear:
        llamadas.append(("CreateProjectInfoFields", {"projectInfoFields": [
            {"projectInfoName": n, "projectInfoValue": v} for n, v in plan.crear]}))
    return llamadas
