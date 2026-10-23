"""Utilidades compartidas por los guiones de las pruebas de viabilidad (Fase 0).

Cada guion se ejecuta con Archicad 29 abierto y un proyecto de pruebas vacío:
    python archicad/spikes/p4_lado_exterior_muro.py
y guarda lo que encontró en docs/spikes/resultados/<prueba>.json.

Los payloads se construyen en funciones puras (probadas en tests/test_spikes.py), así que
todo lo que se envía a Tapir ya pasó el validador antes de tocar Archicad.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
# La consola de Windows puede no ser UTF-8: no reventar por un acento o un ✓.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(RAIZ / "archicad"))

from bimbridge_ac.cliente import ClienteArchicad  # noqa: E402
from bimbridge_ac.errores import ErrorBimBridge  # noqa: E402

RESULTADOS = RAIZ / "docs" / "spikes" / "resultados"


def cliente() -> ClienteArchicad:
    # En las pruebas de viabilidad queremos ver la respuesta real aunque no coincida con
    # el esquema; las diferencias se anotan como hallazgo en vez de abortar.
    return ClienteArchicad(validar_respuestas=False)


def llamar(c: ClienteArchicad, registro: list, comando: str, parametros: dict | None = None) -> dict:
    respuesta = c.tapir(comando, parametros)
    registro.append({
        "comando": comando,
        "parametros": parametros,
        "respuesta": respuesta,
        "difiereDelEsquema": [str(p) for p in c.validador.problemas_salida(comando, respuesta)],
    })
    return respuesta


def guardar(prueba: str, conclusion: str, datos: dict, llamadas: list) -> Path:
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    ruta = RESULTADOS / f"{prueba}.json"
    ruta.write_text(json.dumps({
        "prueba": prueba,
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "conclusion": conclusion,
        "datos": datos,
        "llamadas": llamadas,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{prueba}: {conclusion}\nResultado guardado en {ruta}")
    return ruta


def ejecutar(principal) -> int:
    """Envuelve el main de cada guion: los errores se muestran completos, nunca se silencian."""
    try:
        c = cliente()
        info = c.comprobar_requisitos()
        print(f"Archicad {info['archicad'].get('version')} · Tapir {info['tapir']}")
        principal(c)
        return 0
    except ErrorBimBridge as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def guid_de(resultado: dict, clave: str = "elements") -> str:
    """Primer GUID de una lista ElementIdsOrErrors / DatabaseIdsOrErrors. Lanza si fue un error."""
    item = resultado[clave][0]
    if "error" in item:
        raise ErrorBimBridge(f"Archicad devolvió un error: {item['error']}")
    return (item.get("elementId") or item.get("databaseId"))["guid"]


def buscar_nodos(arbol: dict, tipo: str) -> list[dict]:
    """Todos los nodos del árbol del navegador de un tipo (p. ej. 'StoryItem')."""
    salida = []
    pila = [arbol]
    while pila:
        n = pila.pop()
        if n.get("type") == tipo:
            salida.append(n)
        for h in n.get("children", []):
            pila.append(h.get("navigatorItem", h))
    return salida
