"""Genera los validadores de Tapir a partir de sus archivos de definición.

Lee `command_definitions.js` y `common_schema_definitions.js` (los de la versión de
Tapir instalada) y escribe `bimbridge_ac/generado/tapir_esquemas.json`, que contiene
el esquema de entrada y salida de cada comando, con sus referencias resueltas.

Uso:
    python archicad/tools/generar_validadores.py [--origen vendor/tapir] [--destino ...]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ORIGEN_POR_DEFECTO = RAIZ / "vendor" / "tapir"
DESTINO_POR_DEFECTO = RAIZ / "archicad" / "bimbridge_ac" / "generado" / "tapir_esquemas.json"


def leer_js_como_json(ruta: Path) -> object:
    """Los .js de Tapir son `var nombre = <JSON>;`. Se quita la asignación y se parsea."""
    texto = ruta.read_text(encoding="utf-8")
    inicio = texto.index("=") + 1
    cuerpo = texto[inicio:].strip()
    if cuerpo.endswith(";"):
        cuerpo = cuerpo[:-1]
    try:
        return json.loads(cuerpo)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{ruta.name} no es JSON válido tras quitar la asignación: {exc}") from exc


def reescribir_refs(nodo: object) -> object:
    """Tapir usa `#/Nombre`; en el esquema generado las definiciones viven en `#/$defs/Nombre`."""
    if isinstance(nodo, dict):
        nuevo = {}
        for clave, valor in nodo.items():
            if clave == "$ref" and isinstance(valor, str) and valor.startswith("#/"):
                nuevo[clave] = "#/$defs/" + valor[2:]
            else:
                nuevo[clave] = reescribir_refs(valor)
        return nuevo
    if isinstance(nodo, list):
        return [reescribir_refs(x) for x in nodo]
    return nodo


def refs_usadas(nodo: object, acumulado: set[str]) -> set[str]:
    if isinstance(nodo, dict):
        ref = nodo.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            acumulado.add(ref[len("#/$defs/"):])
        for valor in nodo.values():
            refs_usadas(valor, acumulado)
    elif isinstance(nodo, list):
        for x in nodo:
            refs_usadas(x, acumulado)
    return acumulado


def version_tupla(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in v.split("."))


# Lo que Tapir devuelve de verdad y sus definiciones no recogen (comprobado en Archicad 29 + Tapir 1.7.1).
# Cada corrección: definición → función que la ajusta.
CORRECCIONES = {
    # GetFills devuelve "Image" en las tramas de imagen (CreateFills sí lo documenta): 16-nov-2026, Casa Larrea.
    "FillSubType": lambda d: d["enum"].append("Image") if "Image" not in d["enum"] else None,
}


def generar(origen: Path) -> dict:
    ruta_cmd = origen / "command_definitions.js"
    ruta_defs = origen / "common_schema_definitions.js"
    grupos = leer_js_como_json(ruta_cmd)
    definiciones = reescribir_refs(leer_js_como_json(ruta_defs))
    assert isinstance(grupos, list) and isinstance(definiciones, dict)
    for nombre, corregir in CORRECCIONES.items():
        corregir(definiciones[nombre])

    comandos: dict[str, dict] = {}
    for grupo in grupos:
        for cmd in grupo["commands"]:
            nombre = cmd["name"]
            if nombre in comandos:
                raise SystemExit(f"Comando duplicado en las definiciones: {nombre}")
            comandos[nombre] = {
                "grupo": grupo["name"],
                "version": cmd["version"],
                "descripcion": cmd.get("description", ""),
                "entrada": reescribir_refs(cmd.get("inputScheme")),
                "salida": reescribir_refs(cmd.get("outputScheme")),
            }

    # Toda referencia debe existir; si no, el validador fallaría en tiempo de ejecución.
    faltan = set()
    pendientes = set()
    for c in comandos.values():
        refs_usadas(c["entrada"], pendientes)
        refs_usadas(c["salida"], pendientes)
    refs_usadas(definiciones, pendientes)
    for nombre in pendientes:
        if nombre not in definiciones:
            faltan.add(nombre)
    if faltan:
        raise SystemExit("Referencias sin definición: " + ", ".join(sorted(faltan)))

    version_max = max((c["version"] for c in comandos.values()), key=version_tupla)
    return {
        "generadoPor": "archicad/tools/generar_validadores.py",
        "versionTapirMaxima": version_max,
        "origen": {
            "command_definitions.js": hashlib.sha256(ruta_cmd.read_bytes()).hexdigest(),
            "common_schema_definitions.js": hashlib.sha256(ruta_defs.read_bytes()).hexdigest(),
        },
        "definiciones": definiciones,
        "comandos": comandos,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--origen", type=Path, default=ORIGEN_POR_DEFECTO)
    ap.add_argument("--destino", type=Path, default=DESTINO_POR_DEFECTO)
    args = ap.parse_args(argv)

    datos = generar(args.origen)
    args.destino.parent.mkdir(parents=True, exist_ok=True)
    args.destino.write_text(json.dumps(datos, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"{len(datos['comandos'])} comandos (Tapir hasta {datos['versionTapirMaxima']}) → {args.destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
