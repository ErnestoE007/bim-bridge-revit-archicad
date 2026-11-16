"""Fase 3 · Crea en Archicad las capas, materiales, compuestos y categorías de zona del paquete.

Uso (con Archicad 29 abierto y el proyecto donde se importó la Fase 2):
    py -3.11 importar_atributos.py <paquete.bimbridge>          muestra lo que se crea y pide confirmación
    py -3.11 importar_atributos.py <paquete.bimbridge> --ver    solo muestra lo que se crearía

Nunca modifica ni borra atributos que ya existen: si hay uno con el mismo nombre, se reutiliza.
El informe queda junto al paquete (report.json y report.html).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bimbridge_ac import atributos  # noqa: E402
from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402
from bimbridge_ac.configuracion import cargar_configuracion  # noqa: E402
from bimbridge_ac.contrato import carpeta_de_archivos, leer_paquete, validar_paquete  # noqa: E402
from bimbridge_ac.errores import ErrorBimBridge  # noqa: E402
from bimbridge_ac.informe import Informe  # noqa: E402


def main(argv: list[str]) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("paquete", type=Path)
    args.add_argument("--ver", action="store_true", help="solo muestra lo que se crearía, no aplica nada")
    opciones = args.parse_args(argv)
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

    config = cargar_configuracion()
    c = ClienteArchicad()
    requisitos = c.comprobar_requisitos()
    informe = Informe(bimbridge_file=str(opciones.paquete), source_file_name=paquete.manifest["source"]["fileName"],
                      archicad_version=str(requisitos["archicad"].get("version", "")), tapir_version=requisitos["tapir"])

    # --- Vista previa -------------------------------------------------------------------
    cabeceras = atributos.leer_cabeceras(c)
    existentes = atributos.Existentes.desde_cabeceras(cabeceras)
    nombres_tipos = [t["name"] for t in paquete.model.get("types", [])]
    candidatos = nombres_tipos + [f"{n} ({u})" for n in nombres_tipos for u in atributos.NOMBRE_USO.values()]
    prefijo = config.materials.get("namePrefix", "")
    candidatos += [prefijo + n for n in candidatos]
    existentes.capas_compuesto = atributos.leer_capas_compuestos(c, cabeceras, candidatos)
    plan = atributos.planificar(paquete.model, paquete.manifest, config, existentes)
    atributos.filtrar_completar(c, plan)
    capas_necesarias, _ = atributos.capas_del_modelo(paquete.model, paquete.manifest, config)

    for titulo, lineas in plan.describir().items():
        print(f"\n{titulo}")
        if not lineas:
            print("  (nada que crear)")
        for linea in lineas:
            print(f"  • {linea}")
    for aviso in plan.avisos:
        print(f"  ⚠ {aviso}")

    if opciones.ver:
        print("\nSolo vista previa: no se ha cambiado nada.")
        return 0
    if plan.hay_cambios:
        respuesta = input("\n¿Creo estos atributos en Archicad? Escribe s y pulsa Enter para seguir: ").strip().casefold()
        if respuesta not in ("s", "si", "sí"):
            print("Cancelado: no se ha cambiado nada.")
            informe.terminar(cancelado=True)
            informe.guardar(opciones.paquete.parent)
            return 0

    # --- Aplicar ------------------------------------------------------------------------
    try:
        carpeta = carpeta_de_archivos(opciones.paquete)
        errores = atributos.aplicar(c, plan, carpeta) if plan.hay_cambios else []
        actualizados, fallos = atributos.completar_apariencia(c, plan, carpeta)
        errores += fallos
    except ErrorBimBridge as exc:
        informe.agregar("error", "Atributos", str(exc))
        informe.terminar()
        rutas = informe.guardar(opciones.paquete.parent)
        print(f"\n✗ {exc}\nInforme: {rutas[1]}")
        return 1
    for error in errores:
        informe.agregar("error", "Atributos", error)

    for n in plan.capas:
        informe.agregar("created", "Capas", name=n, command="CreateLayers")
    for m in plan.materiales:
        informe.agregar("created", "Materiales", m.relleno and f"Relleno: {m.relleno}" or "",
                        revit_unique_id=m.revit_unique_id or None, name=m.nombre, command="CreateBuildingMaterials")
    for comp in plan.compuestos:
        informe.agregar("created", "Compuestos", f"{len(comp.capas)} capas, {comp.espesor * 1000:.0f} mm",
                        revit_unique_id=comp.tipos_revit[0], name=comp.nombre, command="CreateComposites")
    for nombre in plan.reutilizados:
        informe.agregar("unchanged", "Compuestos", "Ya existía igual.", name=nombre)
    for z in plan.categorias_zona:
        informe.agregar("created", "Categorías de zona", name=z["name"], command="CreateZoneCategories")
    for aviso in plan.avisos:
        informe.agregar("skipped", "Atributos", aviso)

    # --- Comprobar ----------------------------------------------------------------------
    fallos = atributos.comprobar(c, plan, capas_necesarias)
    for fallo in fallos:
        informe.agregar("error", "Atributos", fallo)
    informe.terminar()
    rutas = informe.guardar(opciones.paquete.parent)
    if errores or fallos:
        print("\n✗ Hay atributos que no quedaron bien:")
        for linea in errores + fallos:
            print(f"  • {linea}")
    else:
        print(f"\n✓ Atributos listos: {len(capas_necesarias)} capas y {len(plan.compuestos_esperados)} compuestos "
              "con las capas y el espesor de Revit.")
    print(f"Informe: {rutas[1]}")
    return 1 if errores or fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
