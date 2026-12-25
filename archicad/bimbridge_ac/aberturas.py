"""Fase 6 · Puertas, ventanas y huecos en los muros ya importados.

Dónde va cada puerta o ventana (prueba P7, 17-oct-2026, AC 29 + Tapir 1.7.1):
- `centerOffset` se mide desde el inicio del muro de Archicad sobre su línea de referencia (la cara exterior,
  «Outside»); en un muro curvo es longitud de arco. No se usa `distanceAlongHost` de Revit tal cual: el muro
  de Archicad puede ir en sentido contrario o por la otra cara. Se proyecta el centro de Revit sobre el muro
  tal como quedó en Archicad (se relee).
- Hacia dónde abre: con `oSide` falso la hoja abre hacia la derecha del muro (inicio→fin), con verdadero
  hacia la izquierda. De Revit llega `facingOrientation`: la hoja abre hacia ese lado.
- Bisagra: con `oSide` y `reflected` iguales queda en el lado del inicio del muro; distintos, en el del fin.
  De Revit llega `handOrientation`: desde el centro, la bisagra queda hacia ese lado.
- Ancho y alto: los del paquete (parámetro o geometría de Revit), por encima de los del favorito.
- Alféizar: el de Revit se mide desde el nivel; el de Archicad desde la base del muro.

Huecos en muro: CreateOpenings con el punto de base en el centro horizontal del hueco, en el eje del muro, a la
cota de su borde inferior (comprobado en AC 29 el 17-oct-2026). Archicad no deja cambiar la capa de un hueco
por SetDetailsOfElements: se queda en la de la herramienta Hueco. Patinillos y huecos de suelo: llegan con las losas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .diario import pendiente
from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo, huella
from .muros import Linea, _dist, _error, _id, _lote, _p, linea_desde_archicad, pisos_de

ETIQUETA = "Puertas, ventanas y huecos"
TOLERANCIA = 0.001
TIPO_ARCHICAD = {"OST_Doors": "Door", "OST_Windows": "Window"}
COMANDO = {"OST_Doors": ("CreateDoors", "doorsData"), "OST_Windows": ("CreateWindows", "windowsData")}
NOMBRE = {"OST_Doors": "Puerta", "OST_Windows": "Ventana", "OST_SWallRectOpening": "Hueco en muro",
          "OST_ShaftOpening": "Patinillo", "OST_FloorOpening": "Hueco en suelo", "OST_RoofOpening": "Hueco en cubierta"}

Punto = tuple[float, float]


# --- geometría ---------------------------------------------------------------------------------

@dataclass
class Situacion:
    """Dónde cae un punto sobre la línea de referencia de un muro de Archicad."""
    distancia: float          # desde el inicio, sobre la línea (arco en curvos)
    largo: float              # largo de la línea
    tangente: Punto           # sentido inicio→fin en ese punto
    punto: Punto              # el punto proyectado sobre la línea


def situar(linea: Linea, p: Punto) -> Situacion:
    if not linea.es_arco:
        largo = _dist(linea.beg, linea.end)
        a = ((linea.end[0] - linea.beg[0]) / largo, (linea.end[1] - linea.beg[1]) / largo)
        t = (p[0] - linea.beg[0]) * a[0] + (p[1] - linea.beg[1]) * a[1]
        return Situacion(t, largo, a, (linea.beg[0] + a[0] * t, linea.beg[1] + a[1] * t))
    c, r = linea.centro, linea.radio
    t0 = math.atan2(linea.beg[1] - c[1], linea.beg[0] - c[0])
    t = math.atan2(p[1] - c[1], p[0] - c[0])
    signo = 1.0 if linea.angulo > 0 else -1.0
    delta = (signo * (t - t0)) % (2 * math.pi)
    # Un punto un poco antes del inicio da casi 2π: mejor una distancia negativa pequeña (se rechaza después).
    if delta > abs(linea.angulo) + (2 * math.pi - abs(linea.angulo)) / 2:
        delta -= 2 * math.pi
    tangente = (-math.sin(t) * signo, math.cos(t) * signo)
    return Situacion(r * delta, r * abs(linea.angulo), tangente, (c[0] + r * math.cos(t), c[1] + r * math.sin(t)))


def lados(tangente: Punto, cara: Punto, mano: Punto) -> tuple[bool, bool]:
    """(oSide, reflected) para que abra hacia `cara` con la bisagra hacia `mano` (P7)."""
    derecha = (tangente[1], -tangente[0])
    abre_a_la_derecha = cara[0] * derecha[0] + cara[1] * derecha[1] > 0
    bisagra_al_fin = mano[0] * tangente[0] + mano[1] * tangente[1] > 0
    o_side = not abre_a_la_derecha
    return o_side, o_side != bisagra_al_fin


def punto_en_curva(curva: dict, distancia: float) -> Punto:
    """Punto de la curva del contrato a esa distancia del inicio (arco en curvos)."""
    s = _p(curva["start"])
    if curva["type"] == "line":
        e = _p(curva["end"])
        largo = _dist(s, e)
        return (s[0] + (e[0] - s[0]) * distancia / largo, s[1] + (e[1] - s[1]) * distancia / largo)
    c = _p(curva["center"])
    a0 = math.atan2(s[1] - c[1], s[0] - c[0])
    a = a0 + math.copysign(distancia / curva["radius"], curva["arcAngle"])
    return (c[0] + curva["radius"] * math.cos(a), c[1] + curva["radius"] * math.sin(a))


# --- plan --------------------------------------------------------------------------------------

@dataclass
class AberturaPlan:
    elemento: dict
    nombre: str
    categoria: str               # OST_Doors | OST_Windows | OST_SWallRectOpening …
    anfitrion: dict | None       # muro de Revit del paquete
    capa: str
    favorito: str | None
    accion: str                  # "crear" | "actualizar" | "sin_cambios"
    guid: str | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def es_hueco(self) -> bool:
        return self.categoria not in TIPO_ARCHICAD

    @property
    def firma(self) -> dict:
        # Si el muro cambia, la puerta se recoloca aunque ella no haya cambiado.
        destino = {"capa": self.capa, "favorito": self.favorito,
                   "muro": huella(self.anfitrion) if self.anfitrion else None}
        return {**self.elemento, "destino": destino}


@dataclass
class PlanAberturas:
    aberturas: list[AberturaPlan] = field(default_factory=list)
    omitidos: list[tuple[str, str, str, str]] = field(default_factory=list)   # (UniqueId, categoría, nombre, motivo)
    avisos: list[str] = field(default_factory=list)

    @property
    def hay_cambios(self) -> bool:
        return any(a.accion != "sin_cambios" for a in self.aberturas)

    def describir(self) -> list[str]:
        lineas = []
        for categoria, plural in (("OST_Doors", "puertas"), ("OST_Windows", "ventanas")):
            for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
                n = sum(1 for a in self.aberturas if a.categoria == categoria and a.accion == accion)
                if n:
                    lineas.append(f"{verbo} {n} {plural if n != 1 else plural[:-1]}")
        for verbo, accion in (("Crear", "crear"), ("Actualizar", "actualizar")):
            n = sum(1 for a in self.aberturas if a.es_hueco and a.accion == accion)
            if n:
                lineas.append(f"{verbo} {n} hueco{'s' if n != 1 else ''} en muro")
        sin = sum(1 for a in self.aberturas if a.accion == "sin_cambios")
        if sin:
            lineas.append(f"{sin} ya coinciden")
        return lineas


def _nombre(e: dict) -> str:
    base = NOMBRE.get(e["category"], e["category"])
    if e.get("mark"):
        return f"{base} «{e['mark']}»"
    if e.get("typeName"):
        return f"{base} {e['typeName']} · {e['uniqueId'][-8:]}"
    return f"{base} · {e['uniqueId'][-8:]}"


def elegir_favorito(categoria: str, e: dict, config: Configuracion, favoritos: list[str]) -> tuple[str | None, str | None]:
    """(favorito que existe en Archicad o None, aviso)."""
    def existente(nombre: str | None) -> str | None:
        return next((f for f in favoritos if nombre and _clave(f) == _clave(nombre)), None)

    favorito, por_defecto = config.favorito_para(categoria, e.get("typeName", ""), e.get("familyName"))
    defecto = config.type_to_favorite["defaults"].get(categoria)
    if favorito and not por_defecto:
        if (f := existente(favorito)) is not None:
            return f, None
        if (f := existente(defecto)) is not None:
            return f, f"El favorito «{favorito}» no existe en Archicad: uso «{f}» con el ancho y alto de Revit."
        return None, f"El favorito «{favorito}» no existe en Archicad: uso la herramienta por defecto con el ancho y alto de Revit."
    if (f := existente(defecto)) is not None:
        return f, None
    tipo = f"{e.get('familyName', '')} {e.get('typeName', '')}".strip()
    return None, f"Sin favorito para «{tipo}»: uso la herramienta por defecto de Archicad con el ancho y alto de Revit."


def planificar(modelo: dict, config: Configuracion, favoritos: dict[str, list[str]],
               estado: EstadoMapeo | None = None, vivos: set[str] | None = None) -> PlanAberturas:
    """`favoritos`: Door/Window → favoritos de Archicad. `vivos`: GUID (mayúsculas) de puertas, ventanas y huecos."""
    vivos = vivos or set()
    plan = PlanAberturas()
    elementos = modelo.get("elements") or {}
    muros = {m["uniqueId"]: m for m in elementos.get("walls", [])}

    for e in [*elementos.get("doors", []), *elementos.get("windows", []), *elementos.get("openings", [])]:
        nombre = _nombre(e)
        categoria = e["category"]
        uid = e["uniqueId"]
        anfitrion = muros.get(e.get("hostUniqueId") or "")
        if categoria not in TIPO_ARCHICAD and categoria != "OST_SWallRectOpening":
            motivo = ("Sin muro anfitrión: llega a Archicad con las losas." if not e.get("hostUniqueId")
                      else "Hueco fuera de un muro: llega a Archicad con su anfitrión.")
            plan.omitidos.append((uid, categoria, nombre, motivo))
            continue
        if anfitrion is None:
            plan.omitidos.append((uid, categoria, nombre, "Su muro no está en el paquete (¿no se marcaron los muros?)."))
            continue
        if anfitrion.get("route") == "G" or anfitrion.get("kind") == "Curtain":
            plan.omitidos.append((uid, categoria, nombre, "Está en un muro cortina, que llega como Forma: va dentro de ella."))
            continue
        capa, _ = config.capa_para(categoria, e.get("typeName"))
        favorito, aviso = (None, None)
        if categoria in TIPO_ARCHICAD:
            favorito, aviso = elegir_favorito(categoria, e, config, favoritos.get(TIPO_ARCHICAD[categoria], []))
        a = AberturaPlan(e, nombre, categoria, anfitrion, capa, favorito, "crear", avisos=[aviso] if aviso else [])
        if categoria in TIPO_ARCHICAD and not (e.get("facingOrientation") and e.get("handOrientation")):
            a.avisos.append("El paquete no dice hacia dónde abre (exporta de nuevo con la versión actual): "
                            "se deduce de las casillas de volteo de Revit.")
        if estado is not None:
            guid = estado.guid_de(uid)
            if guid is not None and guid.upper() in vivos:
                a.guid = guid
                a.accion = "sin_cambios" if estado.clasificar(a.firma) == "sin_cambios" else "actualizar"
        plan.aberturas.append(a)

    for _uid, _cat, nombre, motivo in plan.omitidos:
        plan.avisos.append(f"{nombre}: {motivo}")
    por_texto: dict[str, list[str]] = {}
    for a in plan.aberturas:
        for t in a.avisos:
            por_texto.setdefault(t, []).append(a.nombre)
    for texto, nombres in por_texto.items():
        plan.avisos.append(f"{nombres[0]}: {texto}" if len(nombres) == 1 else f"{texto} ({len(nombres)} elementos)")
    return plan


def leer_favoritos(c) -> dict[str, list[str]]:
    return {t: c.tapir("GetFavoritesByType", {"elementType": t}).get("favorites", []) for t in ("Door", "Window")}


def leer_vivos(c) -> set[str]:
    vivos = set()
    for tipo in ("Door", "Window", "Opening"):
        for e in c.tapir("GetElementsByType", {"elementType": tipo}).get("elements", []):
            vivos.add(e["elementId"]["guid"].upper())
    return vivos


# --- resolver contra Archicad --------------------------------------------------------------------

@dataclass
class MuroArchicad:
    guid: str
    linea: Linea
    piso: int
    base: float               # cota absoluta de la base del muro
    espesor: float


@dataclass
class Resuelta:
    plan: AberturaPlan
    muro: MuroArchicad
    datos: dict               # doorsData / windowsData / openingsData sin ownerId
    esperado: dict            # lo que debe releerse (puertas y ventanas)


def _orientacion_por_volteo(e: dict, anfitrion: dict) -> tuple[Punto, Punto]:
    """Paquetes sin facingOrientation: sin voltear, la cara mira al exterior del muro y la mano es la cara girada -90°."""
    o = _p(anfitrion["orientation"])
    cara = (-o[0], -o[1]) if e.get("facingFlipped") else o
    mano = (-o[1], o[0]) if e.get("handFlipped") else (o[1], -o[0])
    return cara, mano


def resolver(a: AberturaPlan, muro: MuroArchicad, niveles: dict[str, dict]) -> Resuelta:
    """Payload de Archicad para una abertura. Lanza ValueError si no se puede colocar."""
    e = a.elemento
    if a.es_hueco:
        puntos = [_p(p) for p in e["boundary"]["points"]]
        d0, d1 = min(p[0] for p in puntos), max(p[0] for p in puntos)
        z0, z1 = min(p[1] for p in puntos), max(p[1] for p in puntos)
        if not e.get("isRectangular", True):
            a.avisos.append("Hueco no rectangular: va como el rectángulo que lo contiene.")
        centro_revit = punto_en_curva(a.anfitrion["locationCurve"], (d0 + d1) / 2)
        s = situar(muro.linea, centro_revit)
        if s.distancia < -TOLERANCIA or s.distancia > s.largo + TOLERANCIA:
            raise ValueError("cae fuera de su muro en Archicad")
        izquierda = (-s.tangente[1], s.tangente[0])
        base = (s.punto[0] + izquierda[0] * muro.espesor / 2, s.punto[1] + izquierda[1] * muro.espesor / 2)
        datos = {"basePoint": {"x": round(base[0], 6), "y": round(base[1], 6), "z": round(z0, 6)},
                 "width": round(d1 - d0, 6), "height": round(z1 - z0, 6)}
        return Resuelta(a, muro, datos, {})

    loc = e["location"]
    s = situar(muro.linea, (loc["x"], loc["y"]))
    medio = e["width"] / 2
    if s.distancia < medio - TOLERANCIA or s.distancia > s.largo - medio + TOLERANCIA:
        raise ValueError(f"cae fuera de su muro en Archicad (a {s.distancia:.3f} m del inicio de un muro de {s.largo:.3f} m)")
    if e.get("facingOrientation") and e.get("handOrientation"):
        cara, mano = _p(e["facingOrientation"]), _p(e["handOrientation"])
    else:
        cara, mano = _orientacion_por_volteo(e, a.anfitrion)
    o_side, reflejada = lados(s.tangente, cara, mano)
    nivel = niveles.get(e.get("levelUniqueId") or "") or niveles.get(a.anfitrion.get("levelUniqueId", ""))
    cota_nivel = nivel["elevation"] if nivel else loc.get("z", 0.0) - e["sillHeight"]
    alfeizar = cota_nivel + e["sillHeight"] - muro.base
    datos = {"centerOffset": round(max(s.distancia, 0.0), 6), "width": round(e["width"], 6),
             "height": round(e["height"], 6), "sillHeight": round(alfeizar, 6), "oSide": o_side, "reflected": reflejada}
    if a.favorito:
        datos["favoriteName"] = a.favorito
    esperado = {k: datos[k] for k in ("centerOffset", "width", "height", "sillHeight", "oSide", "reflected")}
    return Resuelta(a, muro, datos, esperado)


def leer_muros(c, guids: list[str]) -> dict[str, MuroArchicad]:
    """Muros anfitriones tal como están en Archicad: GUID (mayúsculas) → muro."""
    if not guids:
        return {}
    cotas = {p.indice: p.cota for p in pisos_de(c.tapir("GetStories")["stories"])}
    leidos = c.tapir("GetDetailsOfElements", {"elements": [_id(g) for g in guids]}).get("detailsOfElements", [])
    salida = {}
    for g, det in zip(guids, leidos):
        if _error(det) is not None or "details" not in det:
            continue
        d = det["details"]
        linea = linea_desde_archicad(_p(d["begCoordinate"]), _p(d["endCoordinate"]), float(d.get("arcAngle") or 0.0))
        piso = int(det.get("floorIndex", 0))
        salida[g.upper()] = MuroArchicad(g, linea, piso, cotas.get(piso, 0.0) + float(d.get("bottomOffset") or 0.0),
                                         float(d.get("begThickness") or 0.0))
    return salida


def miembros_de_apilados(muros_paquete: list[dict]) -> dict[str, list[dict]]:
    """UniqueId de cada muro apilado → sus miembros."""
    apilados: dict[str, list[dict]] = {}
    for m in muros_paquete:
        if padre := m.get("stackedParentUniqueId"):
            apilados.setdefault(padre, []).append(m)
    return apilados


def muro_anfitrion(a: AberturaPlan, guid_muros: dict[str, str], apilados: dict[str, list[dict]]) -> str | None:
    """GUID del muro de Archicad que aloja la abertura. En un apilado, el miembro a la altura de su centro.
    `apilados`: ver miembros_de_apilados."""
    uid = a.anfitrion["uniqueId"]
    if a.anfitrion.get("kind") != "Stacked":
        return guid_muros.get(uid)
    e = a.elemento
    if a.es_hueco:
        zs = [p["y"] for p in e["boundary"]["points"]]
        z = (min(zs) + max(zs)) / 2 - a.anfitrion.get("baseOffset", 0.0)
    else:
        z = e["sillHeight"] + e["height"] / 2 - a.anfitrion.get("baseOffset", 0.0)
    for m in sorted(apilados.get(uid, []), key=lambda m: m.get("baseOffset", 0.0)):
        if m.get("baseOffset", 0.0) - TOLERANCIA <= z <= m.get("baseOffset", 0.0) + m["height"] + TOLERANCIA:
            return guid_muros.get(m["uniqueId"])
    return None


# --- aplicar -------------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: AberturaPlan
    guid: str | None
    accion: str
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    resuelta: Resuelta | None = None


def aplicar(c, plan: PlanAberturas, modelo: dict, guid_muros: dict[str, str]) -> list[Resultado]:
    """`guid_muros`: UniqueId de cada muro de Revit → GUID del muro de Archicad (de la etapa de muros)."""
    resultados = [Resultado(a, a.guid, a.accion, avisos=list(a.avisos)) for a in plan.aberturas]
    pendientes = [r for r in resultados if r.accion != "sin_cambios"]
    if not pendientes:
        return resultados
    apilados = miembros_de_apilados((modelo.get("elements") or {}).get("walls", []))
    niveles = {n["uniqueId"]: n for n in modelo.get("levels", [])}

    anfitriones: dict[int, str] = {}
    for r in pendientes:
        guid = muro_anfitrion(r.plan, guid_muros, apilados)
        if guid is None:
            r.errores.append("Su muro no se creó en Archicad: no hay dónde ponerla.")
        else:
            anfitriones[id(r)] = guid
    muros_ac = leer_muros(c, sorted({g for g in anfitriones.values()}))
    for r in pendientes:
        if r.errores:
            continue
        muro = muros_ac.get(anfitriones[id(r)].upper())
        if muro is None:
            r.errores.append("No se pudo releer su muro de Archicad.")
            continue
        try:
            r.resuelta = resolver(r.plan, muro, niveles)
        except ValueError as exc:
            r.errores.append(f"No se puede colocar: {exc}.")
        r.avisos = list(dict.fromkeys(r.avisos + r.plan.avisos))

    # Cambiar es borrar y volver a crear: nada en Archicad depende de una puerta.
    viejas = [r for r in pendientes if r.accion == "actualizar" and r.resuelta is not None]
    for r, item in zip(viejas, _lote(c, "DeleteElements", "elements", [_id(r.guid) for r in viejas], "executionResults")):
        if (e := _error(item)) is not None:
            r.errores.append(f"DeleteElements: {e}")

    listos = [r for r in pendientes if r.resuelta is not None and not r.errores]
    for categoria, (comando, clave) in COMANDO.items():
        grupo = [r for r in listos if r.plan.categoria == categoria]
        datos = [dict(r.resuelta.datos, ownerWallId={"guid": r.resuelta.muro.guid}) for r in grupo]
        _crear(c, grupo, comando, clave, datos)
    huecos = [r for r in listos if r.plan.es_hueco]
    _crear(c, huecos, "CreateOpenings", "openingsData",
           [dict(r.resuelta.datos, ownerElementId={"guid": r.resuelta.muro.guid}) for r in huecos])

    capas = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Layer",))["Layer"]}
    creados = [r for r in listos if r.guid and not r.errores and not r.plan.es_hueco]
    con_capa = [r for r in creados if _clave(r.plan.capa) in capas]
    for r in creados:
        if _clave(r.plan.capa) not in capas:
            r.avisos.append(f"No encuentro la capa «{r.plan.capa}»: se queda en la capa por defecto.")
    for r, item in zip(con_capa, _lote(c, "SetDetailsOfElements", "elementsWithDetails",
                                       [{"elementId": {"guid": r.guid}, "details": {"layerIndex": capas[_clave(r.plan.capa)]}}
                                        for r in con_capa], "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa «{r.plan.capa}»: {e}")
    return resultados


def _crear(c, grupo: list[Resultado], comando: str, clave: str, datos: list[dict]) -> None:
    for r, item in zip(grupo, _lote(c, comando, clave, datos, "elements", [pendiente(r.plan) for r in grupo])):
        if (e := _error(item)) is not None:
            r.errores.append(f"{comando}: {e}")
            r.guid = None
        else:
            r.guid = item["elementId"]["guid"]


# --- comprobar -----------------------------------------------------------------------------------

def comprobar(c, resultados: list[Resultado]) -> dict[int, list[str]]:
    """Relee las puertas y ventanas creadas: posición, medidas, alféizar y sentido, ±1 mm. Clave: id() del resultado."""
    salida: dict[int, list[str]] = {}
    revisar = [r for r in resultados if r.resuelta is not None and r.resuelta.esperado and r.guid and not r.errores]
    if not revisar:
        return salida
    leidos = c.tapir("GetDetailsOfElements", {"elements": [_id(r.guid) for r in revisar]}).get("detailsOfElements", [])
    for r, det in zip(revisar, leidos):
        if (e := _error(det)) is not None:
            salida[id(r)] = [f"No se pudo releer: {e}"]
            continue
        salida[id(r)] = revisar_abertura(r.resuelta.esperado, det.get("details", {}))
    return salida


def revisar_abertura(esperado: dict, d: dict) -> list[str]:
    fallos = []
    textos = {"centerOffset": "La posición sobre el muro", "width": "El ancho", "height": "El alto",
              "sillHeight": "El alféizar"}
    for clave, texto in textos.items():
        if clave in d and abs(float(d[clave]) - esperado[clave]) > TOLERANCIA:
            fallos.append(f"{texto} quedó en {float(d[clave]):.3f} m y debía ser {esperado[clave]:.3f} m.")
    if d.get("oSide") is not None and bool(d["oSide"]) != esperado["oSide"]:
        fallos.append("Abre hacia el lado contrario al de Revit.")
    if d.get("reflected") is not None and bool(d["reflected"]) != esperado["reflected"]:
        fallos.append("La bisagra quedó en el lado contrario al de Revit.")
    return fallos


def describir(r: Resultado) -> str:
    a = r.plan
    e = a.elemento
    if a.es_hueco:
        d = r.resuelta.datos if r.resuelta else {}
        return f"Hueco de {d.get('width', 0):.2f} × {d.get('height', 0):.2f} m" if d else "Hueco"
    fuente = {"typeParameter": "", "instanceParameter": " (del ejemplar)", "geometry": " (medido en la geometría)"}
    texto = f"{e['width']:.2f} × {e['height']:.2f} m{fuente.get(e.get('widthSource'), '')}"
    if a.categoria == "OST_Windows":
        texto += f", alféizar {e['sillHeight']:.2f} m"
    if a.favorito:
        texto += f", favorito «{a.favorito}»"
    return texto + f", capa «{a.capa}»"


__all__ = ["ETIQUETA", "PlanAberturas", "AberturaPlan", "planificar", "aplicar", "comprobar", "leer_favoritos",
           "leer_vivos", "situar", "lados", "resolver", "ErrorBimBridge"]
