"""Fase 2 · Lleva a Archicad el proyecto, los pisos y la ubicación de un paquete .bimbridge.

Uso (con Archicad 29 abierto y un proyecto):
    py -3.11 importar_proyecto.py <paquete.bimbridge>          muestra los cambios y pide confirmación
    py -3.11 importar_proyecto.py <paquete.bimbridge> --ver    solo muestra los cambios
    py -3.11 importar_proyecto.py --campos                     lista los campos de Información del proyecto

Nunca borra pisos. Antes de tocar nada enseña qué cambia y espera un "s".
El informe queda junto al paquete (report.json y report.html).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bimbridge_ac import info_proyecto, pisos, ubicacion  # noqa: E402
from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402
from bimbridge_ac.contrato import leer_paquete, validar_paquete  # noqa: E402
from bimbridge_ac.errores import ErrorBimBridge  # noqa: E402
from bimbridge_ac.informe import Informe  # noqa: E402


def _seccion(titulo: str, lineas: list[str]) -> None:
    print(f"\n{titulo}")
    if not lineas:
        print("  (sin cambios)")
    for linea in lineas:
        print(f"  • {linea}")


def _confirmar(pregunta: str) -> bool:
    respuesta = input(f"\n{pregunta} Escribe s y pulsa Enter para seguir: ").strip().casefold()
    return respuesta in ("s", "si", "sí")


def main(argv: list[str]) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("paquete", type=Path, nargs="?")
    args.add_argument("--ver", action="store_true", help="solo muestra los cambios, no aplica nada")
    args.add_argument("--campos", action="store_true", help="lista los campos de Información del proyecto de Archicad")
    opciones = args.parse_args(argv)

    if opciones.campos:
        for campo in ClienteArchicad().tapir("GetProjectInfoFields")["fields"]:
            print(f"{campo['projectInfoId']} | {campo['projectInfoName']} | {campo.get('projectInfoValue', '')}")
        return 0
    if opciones.paquete is None:
        args.error("falta la ruta del paquete .bimbridge")
    if not opciones.paquete.exists():
        print(f"✗ No encuentro el paquete: {opciones.paquete}")
        return 1

    paquete = leer_paquete(opciones.paquete)
    validacion = validar_paquete(paquete)
    if not validacion.es_valido:
        for archivo, problemas in validacion.problemas_por_archivo.items():
            for p in problemas:
                print(f"✗ {archivo} · {p}")
        print("El paquete no cumple el contrato; no se toca Archicad.")
        return 1
    modelo = paquete.model
    manifest = paquete.manifest

    c = ClienteArchicad()
    requisitos = c.comprobar_requisitos()
    informe = Informe(bimbridge_file=str(opciones.paquete), source_file_name=manifest["source"]["fileName"],
                      archicad_version=str(requisitos["archicad"].get("version", "")), tapir_version=requisitos["tapir"])

    # --- Vista previa -------------------------------------------------------------------
    estado_pisos = c.tapir("GetStories")
    plan_pisos = pisos.planificar(estado_pisos["stories"], modelo["levels"])
    _seccion("Pisos", [cambio.describir() for cambio in plan_pisos.cambios])
    omitidos = [n["name"] for n in modelo["levels"] if not n.get("isBuildingStory")]
    if omitidos:
        print("  No se crean (no son planta de edificio en Revit): " + ", ".join(omitidos))
    for aviso in plan_pisos.avisos:
        print(f"  ⚠ {aviso}")
    for bloqueo in plan_pisos.bloqueos:
        print(f"  ✗ {bloqueo}")

    geo_actual = c.tapir("GetGeoLocation")
    geo_payload = ubicacion.payload_geolocalizacion(modelo["location"])
    _seccion("Ubicación", ubicacion.diferencias(geo_actual, geo_payload))

    plan_info = info_proyecto.planificar(c.tapir("GetProjectInfoFields")["fields"], modelo["project"])
    _seccion("Información del proyecto", plan_info.describir())

    if opciones.ver:
        print("\nSolo vista previa: no se ha cambiado nada.")
        return 0
    if plan_pisos.bloqueos:
        print("\nLos pisos no se pueden aplicar así; corrige lo marcado con ✗ y vuelve a ejecutar.")
        return 1
    pregunta = "¿Aplico estos cambios en Archicad?"
    if plan_pisos.avisos:
        pregunta = "⚠ Hay pisos existentes que cambiarían de posición. ¿Aplico de todos modos?"
    if not _confirmar(pregunta):
        print("Cancelado: no se ha cambiado nada.")
        informe.terminar(cancelado=True)
        informe.guardar(opciones.paquete.parent)
        return 0

    # --- Aplicar ------------------------------------------------------------------------
    try:
        if plan_pisos.hay_cambios:
            c.tapir("SetStories", plan_pisos.payload)
        for cambio in plan_pisos.cambios:
            if cambio.accion == "conservar":
                continue
            estado = {"añadir": "created", "sin-cambios": "unchanged"}.get(cambio.accion, "updated")
            informe.agregar(estado, "Pisos", cambio.describir(), revit_unique_id=cambio.revit_unique_id,
                            name=cambio.nombre, command="SetStories")
        for nombre in omitidos:
            informe.agregar("skipped", "Pisos", "No es planta de edificio en Revit.", name=nombre)

        c.tapir("SetGeoLocation", geo_payload)
        informe.agregar("updated", "Ubicación", "; ".join(ubicacion.diferencias(geo_actual, geo_payload)) or "Sin cambios",
                        command="SetGeoLocation")

        # Un campo que Archicad rechace no detiene el resto; la comprobación final lo cuenta.
        for comando, parametros in info_proyecto.payloads(plan_info):
            try:
                respuesta = c.tapir(comando, parametros)
            except ErrorBimBridge as exc:
                informe.agregar("error", "Información del proyecto", str(exc), command=comando)
                print(f"  (Archicad: {exc})")
                continue
            if comando == "CreateProjectInfoFields":
                for error in info_proyecto.errores_creacion(respuesta):
                    informe.agregar("error", "Información del proyecto", f"Respuesta de Archicad: {error}",
                                    command=comando)
                    print(f"  (Archicad: {error})")
    except ErrorBimBridge as exc:
        informe.agregar("error", "Proyecto", str(exc))
        informe.terminar()
        rutas = informe.guardar(opciones.paquete.parent)
        print(f"\n✗ {exc}\nInforme: {rutas[1]}")
        return 1

    # --- Comprobar ----------------------------------------------------------------------
    fallos = pisos.comprobar(c.tapir("GetStories")["stories"], modelo["levels"])
    for fallo in fallos:
        informe.agregar("error", "Pisos", fallo)
    fallos_info = info_proyecto.comprobar(c.tapir("GetProjectInfoFields")["fields"], plan_info)
    for _id, nombre, antes, nuevo in plan_info.actualizar:
        if nombre not in fallos_info:
            informe.agregar("updated", "Información del proyecto", f"\"{antes}\" → \"{nuevo}\"", name=nombre)
    for nombre, valor in plan_info.crear:
        if nombre not in fallos_info:
            informe.agregar("created", "Información del proyecto", f"\"{valor}\"", name=nombre)
    for nombre, fallo in fallos_info.items():
        informe.agregar("error", "Información del proyecto", fallo, name=nombre)
    informe.terminar()
    rutas = informe.guardar(opciones.paquete.parent)
    if fallos:
        print("\n✗ Los pisos no coinciden:")
        for fallo in fallos:
            print(f"  • {fallo}")
    else:
        print("\n✓ Pisos, ubicación e información del proyecto aplicados. Los pisos coinciden con Revit (±1 mm).")
    if fallos_info:
        print("\n⚠ Información del proyecto que no quedó guardada:")
        for fallo in fallos_info.values():
            print(f"  • {fallo}")
    print(f"Informe: {rutas[1]}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
