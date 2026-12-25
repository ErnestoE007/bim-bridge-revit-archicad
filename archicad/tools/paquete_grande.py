"""Fabrica un paquete .bimbridge grande repitiendo el Caso Patrón (o el paquete que se le dé) en una cuadrícula.

Uso:
    py -3.11 tools\\paquete_grande.py <salida.bimbridge> [--elementos 20000] [--base <paquete.bimbridge>]

Sirve para medir la importación con muchos elementos sin tener un modelo de Revit de ese tamaño
(luego: medir_importacion.py <salida.bimbridge>). Los tipos, materiales y niveles son los del paquete base; cada copia
lleva UniqueId propios y está desplazada, así que nada se solapa. No lleva vistas, planos, tablas ni vínculos.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BASE = RAIZ / "caso_patron" / "paquete"
PASO = 60.0                       # m entre copias: el terreno del Caso Patrón mide 40 × 30
DIRECCIONES = {"orientation", "facingOrientation", "handOrientation", "basisX", "basisY", "basisZ", "size"}
COLECCIONES_FUERA = {"skipped", "ifc"}


def _uids(nodo: object, salida: set[str]) -> None:
    if isinstance(nodo, dict):
        if isinstance(nodo.get("uniqueId"), str):
            salida.add(nodo["uniqueId"])
        for v in nodo.values():
            _uids(v, salida)
    elif isinstance(nodo, list):
        for v in nodo:
            _uids(v, salida)


def _copia(nodo: object, uid: dict[str, str], clave: dict[str, str], dx: float, dy: float, campo: str = "") -> object:
    if isinstance(nodo, dict):
        if "x" in nodo and "y" in nodo:
            return dict(nodo) if campo in DIRECCIONES else {**nodo, "x": round(nodo["x"] + dx, 6), "y": round(nodo["y"] + dy, 6)}
        # El contorno de un hueco en muro va en coordenadas del muro (distancia y altura): no se desplaza.
        fijo = nodo.get("category") == "OST_SWallRectOpening"
        return {k: _copia(v, uid, clave, 0.0 if fijo else dx, 0.0 if fijo else dy, k) for k, v in nodo.items()}
    if isinstance(nodo, list):
        return [_copia(v, uid, clave, dx, dy, campo) for v in nodo]
    if isinstance(nodo, str):
        return clave.get(nodo, nodo) if campo == "geometryKey" else uid.get(nodo, nodo)
    return nodo


def _uid_de_copia(uid: str, n: int) -> str:
    """El episodio (GUID) cambia con la copia y el número de elemento se conserva."""
    guid, elemento = uid.rsplit("-", 1)
    return f"{guid[:-6]}{(int(guid[-6:], 16) ^ n):06x}-{elemento}"


def construir(modelo: dict, elementos: int) -> dict:
    base = {k: v for k, v in modelo["elements"].items() if k not in COLECCIONES_FUERA}
    por_copia = sum(len(v) for v in base.values())
    copias = -(-elementos // por_copia)
    lado = int(copias ** 0.5) + 1
    uids: set[str] = set()
    _uids(base, uids)
    geometrias = modelo.get("geometries") or {}
    salida = {k: v for k, v in modelo.items() if k not in ("elements", "geometries", "links", "groups", "ifcFile")}
    salida["elements"] = {k: [] for k in base}
    salida["geometries"] = {}
    for n in range(copias):
        dx, dy = PASO * (n % lado), PASO * (n // lado)
        mapa = {u: _uid_de_copia(u, n) for u in uids}
        claves = {k: f"{k}__{n}" for k in geometrias}
        for k, v in base.items():
            salida["elements"][k] += _copia(v, mapa, claves, dx, dy)
        for k, malla in geometrias.items():
            salida["geometries"][claves[k]] = _copia(malla, {}, {}, dx, dy)
    for nodo in (e for lista in salida["elements"].values() for e in lista):
        nodo.pop("groupUniqueId", None)
    return salida


def escribir(destino: Path, elementos: int = 20_000, base: Path = BASE) -> int:
    """Escribe el paquete y devuelve cuántos elementos lleva."""
    modelo = construir(json.loads((base / "model.json").read_text(encoding="utf-8")), elementos)
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    if (base / "textures").is_dir():
        shutil.copytree(base / "textures", destino / "textures")
    datos = json.dumps(modelo, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (destino / "model.json").write_bytes(datos)
    manifiesto = copy.deepcopy(json.loads((base / "manifest.json").read_text(encoding="utf-8")))
    fuera = ("views", "sheets", "schedule")
    manifiesto["contents"] = [e for e in manifiesto["contents"] if e["kind"] not in fuera and (destino / e["path"]).exists()]
    for e in manifiesto["contents"]:
        if e["path"] == "model.json":
            e["sha256"] = hashlib.sha256(datos).hexdigest()
    manifiesto["source"]["documentUniqueId"] = "20000000-0000-4000-8000-0000000" + f"{elementos:05x}"[-5:]
    manifiesto["source"]["fileName"] = f"{destino.stem}.rvt"
    (destino / "manifest.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
    return sum(len(v) for v in modelo["elements"].values())


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Fabrica un paquete .bimbridge grande para medir la importación.")
    p.add_argument("salida", type=Path)
    p.add_argument("--elementos", type=int, default=20_000)
    p.add_argument("--base", type=Path, default=BASE)
    a = p.parse_args(argv)
    if a.salida.suffix != ".bimbridge":
        p.error("la salida debe acabar en .bimbridge")
    if a.salida.exists() and not (a.salida / "manifest.json").exists():
        p.error(f"{a.salida} existe y no es un paquete: no se toca")
    n = escribir(a.salida, a.elementos, a.base)
    print(f"{a.salida}: {n} elementos, {(a.salida / 'model.json').stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
