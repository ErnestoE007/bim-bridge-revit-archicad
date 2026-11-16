"""Pisos de Archicad a partir de los niveles de Revit, sin destruir los que ya existen.

`SetStories` de Tapir es posicional: el n-ésimo piso de la lista se aplica al n-ésimo piso
del proyecto (contando desde abajo) y borra los que sobran, con sus elementos. Por eso:

1. Se leen los pisos actuales (`GetStories`).
2. Cada nivel de Revit se empareja con un piso existente por nombre y, si no, por cota (±1 mm).
   Los pisos existentes sin nombre (los de una plantilla nueva) toman, en orden, los niveles
   de Revit que queden libres, siempre que el orden se mantenga.
3. Los pisos existentes sin pareja se conservan tal cual.
4. Se envía la lista completa (existentes + nuevos) con el índice fijado, así que nunca sobra
   ninguno y no se borra nada.

Si un piso nuevo cae entre dos existentes, los existentes de encima cambian de posición y sus
elementos quedarían en el piso equivocado: eso se marca como `desplaza` y exige confirmación.
"""
from __future__ import annotations

from dataclasses import dataclass, field

TOLERANCIA_COTA = 0.001  # metros


def _clave_nombre(nombre: str) -> str:
    return " ".join(nombre.split()).casefold()


def _etiqueta(piso: dict) -> str:
    nombre = piso["name"].strip()
    return f"\"{nombre}\"" if nombre else f"El piso sin nombre a {piso['level']:+.3f} m"


@dataclass
class CambioPiso:
    accion: str  # "conservar" | "renombrar" | "mover" | "renombrar-y-mover" | "añadir" | "sin-cambios"
    nombre: str
    cota: float
    nombre_anterior: str | None = None
    cota_anterior: float | None = None
    revit_unique_id: str | None = None

    def describir(self) -> str:
        if self.accion == "añadir":
            return f"Añadir \"{self.nombre}\" a {self.cota:+.3f} m"
        if self.accion == "conservar":
            nombre = f"\"{self.nombre}\"" if self.nombre.strip() else "el piso sin nombre"
            return f"Conservar {nombre} a {self.cota:+.3f} m (no está en Revit)"
        if self.accion == "sin-cambios":
            return f"\"{self.nombre}\" a {self.cota:+.3f} m ya coincide"
        partes = []
        if self.accion in ("renombrar", "renombrar-y-mover"):
            partes.append(f"renombrar \"{self.nombre_anterior}\" → \"{self.nombre}\"")
        if self.accion in ("mover", "renombrar-y-mover"):
            partes.append(f"cota {self.cota_anterior:+.3f} → {self.cota:+.3f} m")
        anterior = (self.nombre_anterior or "").strip()
        if not anterior:
            return f"Piso sin nombre a {self.cota_anterior:+.3f} m: pasa a \"{self.nombre}\"" + (
                f" a {self.cota:+.3f} m" if self.accion == "renombrar-y-mover" else "")
        return f"\"{anterior}\": " + ", ".join(partes)


@dataclass
class PlanPisos:
    cambios: list[CambioPiso] = field(default_factory=list)
    payload: dict | None = None
    # Motivos por los que el plan no puede aplicarse tal cual (orden incompatible).
    bloqueos: list[str] = field(default_factory=list)
    # Motivos por los que hace falta que el usuario confirme antes de aplicar.
    avisos: list[str] = field(default_factory=list)
    # Lo que conviene saber pero no pide confirmación (plantas de Revit a la misma cota, que van en un solo piso).
    notas: list[str] = field(default_factory=list)
    # Archivo de un modelo vinculado: conserva los pisos del anfitrión tal cual (ver `planificar_vinculo`).
    del_anfitrion: bool = False

    @property
    def hay_cambios(self) -> bool:
        return any(c.accion not in ("sin-cambios", "conservar") for c in self.cambios)

    @property
    def requiere_confirmacion(self) -> bool:
        # Renombrar o mover un piso que ya existe, o desplazar elementos, lo decide el usuario.
        return bool(self.avisos) or any(c.accion in ("renombrar", "mover", "renombrar-y-mover") for c in self.cambios)


def niveles_a_pisos(niveles: list[dict]) -> list[dict]:
    """Solo los niveles marcados como planta de edificio, ordenados por cota, uno por cota (ver `fusionados`)."""
    pisos = sorted((n for n in niveles if n.get("isBuildingStory")), key=lambda n: n["elevation"])
    salida: list[dict] = []
    for n in pisos:
        if salida and n["elevation"] - salida[-1]["elevation"] < TOLERANCIA_COTA:
            continue
        salida.append(n)
    return salida


def fusionados(niveles: list[dict]) -> list[tuple[dict, dict]]:
    """(nivel, el que se queda) de las plantas de Revit a la misma cota que otra anterior. Archicad no admite dos
    pisos a la misma cota (Casa Larrea MEP: «NPT 0.00» y «Nivel 1» a ±0.000): van en un solo piso, y lo de esa
    planta va en él (piso_para busca por cota si no encuentra el nombre)."""
    queda = {n["elevation"]: n for n in niveles_a_pisos(niveles)}
    salida = []
    for n in sorted((n for n in niveles if n.get("isBuildingStory")), key=lambda n: n["elevation"]):
        destino = next(q for z, q in queda.items() if abs(z - n["elevation"]) < TOLERANCIA_COTA)
        if destino is not n:
            salida.append((n, destino))
    return salida


def planificar(existentes: list[dict], niveles: list[dict]) -> PlanPisos:
    """`existentes`: la lista `stories` de GetStories. `niveles`: `levels` del model.json."""
    plan = PlanPisos()
    actuales = sorted(existentes, key=lambda s: s["index"])
    deseados = niveles_a_pisos(niveles)

    nombres_revit = [_clave_nombre(n["name"]) for n in deseados]
    if len(set(nombres_revit)) != len(nombres_revit):
        plan.bloqueos.append("Revit tiene dos plantas de edificio con el mismo nombre.")
    for nivel, destino in fusionados(niveles):
        plan.notas.append(f"\"{nivel['name']}\" está a la misma cota que \"{destino['name']}\" "
                          f"({nivel['elevation']:+.3f} m): Archicad no admite dos pisos a la misma cota, así que lo "
                          f"de \"{nivel['name']}\" va en el piso \"{destino['name']}\".")

    # 1. Emparejar: primero por nombre, luego por cota entre los que quedan libres.
    pareja: dict[int, dict] = {}  # índice del piso existente → nivel de Revit
    libres = list(deseados)
    for piso in actuales:
        for nivel in libres:
            if _clave_nombre(nivel["name"]) == _clave_nombre(piso["name"]):
                pareja[piso["index"]] = nivel
                libres.remove(nivel)
                break
    for piso in actuales:
        if piso["index"] in pareja:
            continue
        for nivel in libres:
            if abs(nivel["elevation"] - piso["level"]) <= TOLERANCIA_COTA:
                pareja[piso["index"]] = nivel
                libres.remove(nivel)
                break

    # Pisos sin nombre: se emparejan en orden con los niveles libres, sin cruzar a ningún piso con nombre.
    sin_nombre = [p for p in actuales if p["index"] not in pareja and not p["name"].strip()]
    if sin_nombre and libres:
        def _entre(piso):
            debajo = [pareja[p["index"]]["elevation"] if p["index"] in pareja else p["level"]
                      for p in actuales if p["index"] < piso["index"] and p["name"].strip()]
            encima = [pareja[p["index"]]["elevation"] if p["index"] in pareja else p["level"]
                      for p in actuales if p["index"] > piso["index"] and p["name"].strip()]
            return max(debajo, default=float("-inf")), min(encima, default=float("inf"))
        for piso in sin_nombre:
            bajo, alto = _entre(piso)
            candidato = next((n for n in libres if bajo < n["elevation"] < alto), None)
            if candidato is not None:
                pareja[piso["index"]] = candidato
                libres.remove(candidato)

    # 2. Lista final: cada existente con su cota y nombre de destino, más los nuevos.
    filas = []  # (cota destino, nombre destino, piso existente o None, nivel o None)
    for piso in actuales:
        nivel = pareja.get(piso["index"])
        if nivel is None:
            filas.append((piso["level"], piso["name"], piso, None))
        else:
            filas.append((nivel["elevation"], nivel["name"], piso, nivel))
    for nivel in libres:
        filas.append((nivel["elevation"], nivel["name"], None, nivel))
    filas.sort(key=lambda f: f[0])

    for a, b in zip(filas, filas[1:]):
        if b[0] - a[0] < TOLERANCIA_COTA:
            plan.bloqueos.append(f"\"{a[1]}\" y \"{b[1]}\" quedarían a la misma cota ({a[0]:+.3f} m).")

    # El orden de los pisos existentes no puede cambiar: sus elementos van con el índice.
    orden_existentes = [f[2]["index"] for f in filas if f[2] is not None]
    if orden_existentes != sorted(orden_existentes):
        plan.bloqueos.append("Con las cotas de Revit, los pisos existentes cambiarían de orden; ajusta los pisos a mano.")

    # 3. Índices: el piso existente más bajo conserva el suyo; los nuevos de debajo van por debajo.
    if actuales:
        primero_existente = next(i for i, f in enumerate(filas) if f[2] is not None)
        indice_inicial = filas[primero_existente][2]["index"] - primero_existente
    else:
        indice_inicial = 0

    for posicion, (cota, nombre, piso, nivel) in enumerate(filas):
        indice = indice_inicial + posicion
        uid = nivel["uniqueId"] if nivel else None
        if piso is None:
            plan.cambios.append(CambioPiso("añadir", nombre, cota, revit_unique_id=uid))
            continue
        if indice != piso["index"]:
            plan.avisos.append(
                f"{_etiqueta(piso)} pasaría de la posición {piso['index']} a la {indice}: "
                "sus elementos se moverían de piso. Inserta el piso nuevo a mano o confirma solo si el proyecto está vacío."
            )
        if nivel is None:
            plan.cambios.append(CambioPiso("conservar", nombre, cota))
            continue
        renombra = piso["name"] != nombre
        mueve = abs(piso["level"] - cota) > TOLERANCIA_COTA / 10
        accion = {(False, False): "sin-cambios", (True, False): "renombrar",
                  (False, True): "mover", (True, True): "renombrar-y-mover"}[(renombra, mueve)]
        plan.cambios.append(CambioPiso(accion, nombre, cota, piso["name"], piso["level"], uid))

    disp = {s["index"]: s.get("dispOnSections", True) for s in actuales}
    plan.payload = {"stories": [
        {"index": indice_inicial + i, "name": nombre, "level": round(cota, 6),
         "dispOnSections": disp.get(piso["index"], True) if piso else True}
        for i, (cota, nombre, piso, _nivel) in enumerate(filas)
    ]}
    return plan


def planificar_vinculo(existentes: list[dict], niveles: list[dict]) -> PlanPisos:
    """Pisos del archivo de un modelo vinculado: los mismos del anfitrión, sin tocar. Archicad coloca un módulo
    vinculado haciendo coincidir los pisos por su posición, no por su cota: si el vínculo tiene un piso más (Casa
    Larrea: «EST_Nivel_CIMIENTOS» a −1,50 y «EST_Nivel 2.1» a +5,10), todo lo de encima sube un piso. Lo de un nivel
    de Revit sin piso a su cota va en el piso de debajo, a su altura real (`muros.piso_para`)."""
    plan = PlanPisos(del_anfitrion=True)
    actuales = sorted(existentes, key=lambda s: s["index"])
    for nivel in niveles_a_pisos(niveles):
        piso = next((p for p in actuales if abs(p["level"] - nivel["elevation"]) <= TOLERANCIA_COTA), None)
        if piso is not None:
            continue
        debajo = [p for p in actuales if p["level"] <= nivel["elevation"] + TOLERANCIA_COTA]
        destino = max(debajo, key=lambda p: p["level"]) if debajo else (actuales[0] if actuales else None)
        if destino is not None:
            plan.notas.append(f"\"{nivel['name']}\" ({nivel['elevation']:+.3f} m) no es un piso del proyecto: lo suyo "
                              f"va en \"{destino['name'].strip() or destino['level']}\" a su altura real, para que el "
                              "módulo vinculado caiga en su sitio.")
    return plan


def comprobar(pisos_finales: list[dict], niveles: list[dict]) -> list[str]:
    """Criterio de aceptación: cada planta de Revit existe con el mismo nombre y cota (±1 mm)."""
    fallos = []
    por_nombre = {_clave_nombre(s["name"]): s for s in pisos_finales}
    for nivel in niveles_a_pisos(niveles):
        piso = por_nombre.get(_clave_nombre(nivel["name"]))
        if piso is None:
            fallos.append(f"Falta el piso \"{nivel['name']}\".")
        elif abs(piso["level"] - nivel["elevation"]) > TOLERANCIA_COTA:
            fallos.append(f"\"{nivel['name']}\" está a {piso['level']:+.4f} m y en Revit a {nivel['elevation']:+.4f} m.")
    for nivel, destino in fusionados(niveles):
        if not any(abs(s["level"] - nivel["elevation"]) <= TOLERANCIA_COTA for s in pisos_finales):
            fallos.append(f"No hay piso a la cota de \"{nivel['name']}\" ({nivel['elevation']:+.3f} m).")
    for nivel in niveles:
        if not nivel.get("isBuildingStory") and _clave_nombre(nivel["name"]) in por_nombre:
            fallos.append(f"\"{nivel['name']}\" no es planta de edificio y aparece como piso.")
    return fallos
