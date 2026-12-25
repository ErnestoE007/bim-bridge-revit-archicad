"""Genera el paquete .bimbridge del Caso Patrón escrito a mano (Fase 1).

En la Fase 1 todavía no hay exportador: este script describe, en el formato del contrato
v4, el mismo modelo que se construirá en Revit (ver especificacion.md). Sirve para probar
el validador y como referencia de lo que el exportador tendrá que producir.

Salida:
    caso_patron/paquete/        manifest.json, model.json, views.json, sheets.json, schedules/*.json
    caso_patron/expected.json   cantidades conocidas para comparar automáticamente
    caso_patron/caso_patron.bimbridge  el mismo contenido comprimido

Uso:  python caso_patron/generar_paquete.py
"""
from __future__ import annotations

import hashlib
import json
import struct
import zlib
import math
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SALIDA = AQUI / "paquete"

# GUID del documento de Revit del Caso Patrón (inventado, fijo para que la salida sea estable).
DOC = "3f2a9c1e-5b7d-4e8a-9c0f-1a2b3c4d5e6f"
_contador = 0x1000


def uid() -> str:
    """UniqueId con el formato de Revit: GUID del documento + '-' + ElementId en hex."""
    global _contador
    _contador += 1
    return f"{DOC}-{_contador:08x}"


_contador_tardio = 0x8000


def uid_tardio() -> str:
    """Para lo añadido después (cimentaciones): no desplaza los UniqueId que ya usan las pruebas."""
    global _contador_tardio
    _contador_tardio += 1
    return f"{DOC}-{_contador_tardio:08x}"


def p2(x, y):
    return {"x": round(x, 6), "y": round(y, 6)}


def p3(x, y, z):
    return {"x": round(x, 6), "y": round(y, 6), "z": round(z, 6)}


def linea(a, b):
    return {"type": "line", "start": p2(*a), "end": p2(*b)}


def arco(centro, radio, ang_ini, ang_fin):
    """Arco de ang_ini a ang_fin (radianes). Positivo = antihorario."""
    cx, cy = centro
    return {
        "type": "arc",
        "start": p2(cx + radio * math.cos(ang_ini), cy + radio * math.sin(ang_ini)),
        "end": p2(cx + radio * math.cos(ang_fin), cy + radio * math.sin(ang_fin)),
        "center": p2(cx, cy),
        "radius": radio,
        "arcAngle": round(ang_fin - ang_ini, 9),
    }


def rect(x0, y0, x1, y1):
    return {"points": [p2(x0, y0), p2(x1, y0), p2(x1, y1), p2(x0, y1)]}


def caja(sx, sy, sz, origen=(0, 0, 0)):
    """Malla cerrada de una caja con una esquina en `origen` (8 vértices, 6 caras)."""
    ox, oy, oz = origen
    v = [p3(ox + x, oy + y, oz + z) for z in (0, sz) for y in (0, sy) for x in (0, sx)]
    caras = [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
    return {"vertices": v, "faces": caras, "isClosed": True}


def tramo_recto(a, b, ancho, alto=None, lados=None):
    """Malla cerrada de un tramo recto de `a` a `b`: prisma de `lados` caras (tubería, Ø = ancho) o rectangular."""
    d = [b[i] - a[i] for i in range(3)]
    largo = math.sqrt(sum(x * x for x in d))
    d = [x / largo for x in d]
    ref = (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)
    u = [d[1] * ref[2] - d[2] * ref[1], d[2] * ref[0] - d[0] * ref[2], d[0] * ref[1] - d[1] * ref[0]]
    nu = math.sqrt(sum(x * x for x in u))
    u = [x / nu for x in u]
    v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    if lados:
        perfil = [(ancho / 2 * math.cos(2 * math.pi * k / lados), ancho / 2 * math.sin(2 * math.pi * k / lados))
                  for k in range(lados)]
    else:
        perfil = [(-ancho / 2, -alto / 2), (ancho / 2, -alto / 2), (ancho / 2, alto / 2), (-ancho / 2, alto / 2)]
    n = len(perfil)
    vertices = [p3(*(round(o[i] + pu * u[i] + pv * v[i], 6) for i in range(3))) for o in (a, b) for pu, pv in perfil]
    caras = [list(range(n))[::-1], list(range(n, 2 * n))] + [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)]
    return {"vertices": vertices, "faces": caras, "isClosed": True}


def caja_girada(sx, sy, sz, centro, giro):
    """Caja de un mueble en coordenadas del modelo: centrada en planta en `centro`, girada `giro` y apoyada en su z."""
    m = caja(sx, sy, sz, (-sx / 2, -sy / 2, 0))
    cx, cy, cz = centro
    c, s = math.cos(giro), math.sin(giro)
    m["vertices"] = [p3(round(cx + v["x"] * c - v["y"] * s, 6), round(cy + v["x"] * s + v["y"] * c, 6), round(cz + v["z"], 6))
                     for v in m["vertices"]]
    return m


def construir() -> dict[str, object]:
    # --- niveles -----------------------------------------------------------------
    niveles = {
        "Sótano": (-3.0, True),
        "Planta baja": (0.0, True),
        "Planta 1": (3.2, True),
        "Planta 2": (6.4, True),
        "Ref. alero": (8.9, False),  # nivel de referencia: no es planta, debe ignorarse
    }
    nivel = {n: uid() for n in niveles}
    levels = [{"uniqueId": nivel[n], "name": n, "elevation": e, "isBuildingStory": s} for n, (e, s) in niveles.items()]

    # --- materiales --------------------------------------------------------------
    def material(nombre, r, g, b, **extra):
        return {"uniqueId": uid(), "name": nombre, "color": {"red": r, "green": g, "blue": b}, **extra}

    def rejilla(angulo, separacion, corrimiento=0.0, segmentos=(), x=0.0, y=0.0):
        return {"angle": angulo, "origin": {"x": x, "y": y}, "offset": separacion, "shift": corrimiento,
                "segments": list(segmentos)}

    # Aparejo de ladrillo de modelo: tendeles cada 7,5 cm y llagas a soga (24 cm, corridas media pieza).
    trama_ladrillo = {"name": "Ladrillo", "target": "model", "solid": False, "grids": [
        rejilla(0.0, 0.075), rejilla(math.pi / 2, 0.12, 0.075, (0.075, 0.075))]}
    # Aislante de dibujo: diagonales a 45° cada 2 mm en el papel. No existe en Archicad: se crea.
    trama_aislante = {"name": "Aislante", "target": "drafting", "solid": False,
                      "grids": [rejilla(math.pi / 4, 0.002)]}
    mats = {
        "ladrillo": material("Ladrillo macizo", 0.70, 0.33, 0.22, cutForegroundPattern="Ladrillo",
                             cutPattern=trama_ladrillo),
        "hormigon": material("Hormigón armado", 0.66, 0.66, 0.64, cutForegroundPattern="Hormigón"),
        # El yeso lleva la imagen de su apariencia, copiada en el paquete con su tamaño real.
        "yeso": material("Yeso", 0.95, 0.95, 0.93, textureName="Yeso fino.png",
                         texture={"file": "textures/Yeso_fino.png", "width": 0.6, "height": 0.6, "rotation": 0.0}),
        # El dibujo de la lana lo calcula Revit: no hay imagen que copiar.
        "aislante": material("Lana mineral", 0.98, 0.85, 0.40, cutForegroundPattern="Aislante", cutPattern=trama_aislante,
                             proceduralMap="ruido"),
        "vidrio": material("Vidrio", 0.70, 0.85, 0.90, transparency=0.8),
        # La imagen de la madera no se encontró en el equipo de Revit: solo viaja su nombre.
        "madera": material("Madera roble", 0.60, 0.45, 0.28, textureName="Roble natural.png"),
        "teja": material("Teja cerámica", 0.65, 0.25, 0.15),
        "terreno": material("Tierra", 0.45, 0.36, 0.25),
    }
    M = {k: v["uniqueId"] for k, v in mats.items()}

    # --- tipos -------------------------------------------------------------------
    def tipo(cat, familia, nombre, kind, **extra):
        return {"uniqueId": uid(), "category": cat, "familyName": familia, "name": nombre, "kind": kind, **extra}

    tipos = {
        "ladrillo25": tipo("OST_Walls", "Muro básico", "Ladrillo 25", "Basic", width=0.25, layers=[
            {"function": "Finish1", "materialUniqueId": M["yeso"], "thickness": 0.015, "isCore": False},
            {"function": "Structure", "materialUniqueId": M["ladrillo"], "thickness": 0.15, "isCore": True},
            {"function": "Insulation", "materialUniqueId": M["aislante"], "thickness": 0.07, "isCore": False},
            {"function": "Finish2", "materialUniqueId": M["yeso"], "thickness": 0.015, "isCore": False},
        ]),
        "tabique10": tipo("OST_Walls", "Muro básico", "Tabique 10", "Basic", width=0.10, layers=[
            {"function": "Structure", "materialUniqueId": M["ladrillo"], "thickness": 0.10, "isCore": True},
        ]),
        "apilado": tipo("OST_Walls", "Muro apilado", "Zócalo hormigón + ladrillo", "Stacked", width=0.30),
        "zocalo": tipo("OST_Walls", "Muro básico", "Hormigón 30", "Basic", width=0.30, layers=[
            {"function": "Structure", "materialUniqueId": M["hormigon"], "thickness": 0.30, "isCore": True},
        ]),
        "cortina": tipo("OST_Walls", "Muro cortina", "Fachada vidrio 1,5 m", "Curtain"),
        "losa20": tipo("OST_Floors", "Suelo", "Losa HA 20", "System", width=0.20, layers=[
            {"function": "Structure", "materialUniqueId": M["hormigon"], "thickness": 0.20, "isCore": True},
        ]),
        "cielo": tipo("OST_Ceilings", "Techo compuesto", "Yeso 1,5", "System", width=0.015),
        "cubierta": tipo("OST_Roofs", "Cubierta básica", "Teja 25", "System", width=0.25),
        "col_rect": tipo("OST_StructuralColumns", "Pilar hormigón rectangular", "30 x 30", "Family"),
        "col_circ": tipo("OST_StructuralColumns", "Pilar hormigón circular", "Ø40", "Family"),
        "viga": tipo("OST_StructuralFraming", "Viga hormigón rectangular", "25 x 50", "Family"),
        "puerta": tipo("OST_Doors", "Puerta simple", "90 x 210", "Family"),
        "ventana": tipo("OST_Windows", "Ventana fija", "120 x 120", "Family"),
        "ventana_sin": tipo("OST_Windows", "Ventana corredera (sin WINDOW_WIDTH)", "Estándar", "Family"),
        "mesa": tipo("OST_Furniture", "Mesa rectangular", "160 x 80", "Family"),
        "silla": tipo("OST_Furniture", "Silla oficina", "Estándar", "Family"),
        "sofa": tipo("OST_Furniture", "Sofá 3 plazas", "210", "Family"),
        "cama": tipo("OST_Furniture", "Cama doble", "150 x 190", "Family"),
        "inodoro": tipo("OST_PlumbingFixtures", "Inodoro", "Suspendido", "Family"),
        "escalera": tipo("OST_Stairs", "Escalera ensamblada", "Hormigón", "System"),
        "barandilla": tipo("OST_StairsRailing", "Barandilla", "900 mm tubo", "System"),
        "topo": tipo("OST_Toposolid", "Toposólido", "Terreno 1 m", "System"),
    }
    for clave, familia, nombre, kind in (("zapata", "Zapata aislada rectangular", "120 x 120 x 50", "Family"),
                                         ("zapata_corrida", "Zapata de muro", "Corrida 60 x 40", "System")):
        tipos[clave] = {"uniqueId": uid_tardio(), "category": "OST_StructuralFoundation", "familyName": familia,
                        "name": nombre, "kind": kind}
    T = {k: v["uniqueId"] for k, v in tipos.items()}

    geometrias: dict[str, dict] = {}

    # --- muros (Planta baja: rectángulo de 12 x 8) --------------------------------
    PB, P1 = nivel["Planta baja"], nivel["Planta 1"]
    muros = []

    def muro(curva, linea_ubic, tipo_k, ancho, orient, flipped=False, nivel_uid=PB, altura=3.2, **extra):
        m = {
            "uniqueId": uid(), "category": "OST_Walls", "route": "N", "kind": "Basic",
            "typeUniqueId": T[tipo_k], "familyName": tipos[tipo_k]["familyName"], "typeName": tipos[tipo_k]["name"],
            "levelUniqueId": nivel_uid, "locationCurve": curva, "locationLine": linea_ubic, "width": ancho,
            "orientation": p2(*orient), "flipped": flipped, "baseOffset": 0.0, "height": altura,
            "topLevelUniqueId": nivel["Planta 1"] if nivel_uid == PB else None, "topOffset": 0.0,
            "heightSource": "topConstraint", "isStructural": False,
            "parameters": {"Marca": None, "Función": "Exterior", "Resistencia al fuego": "EI 120"},
        }
        m.update(extra)
        muros.append(m)
        return m

    # Las 6 líneas de ubicación, una por muro.
    m_sur = muro(linea((0, 0), (12, 0)), "WallCenterline", "ladrillo25", 0.25, (0, -1))
    m_este = muro(linea((12, 0), (12, 8)), "FinishFaceExterior", "ladrillo25", 0.25, (1, 0))
    m_norte = muro(linea((12, 8), (0, 8)), "FinishFaceInterior", "ladrillo25", 0.25, (0, 1), flipped=True)
    m_oeste = muro(linea((0, 8), (0, 0)), "CoreFaceExterior", "ladrillo25", 0.25, (-1, 0))
    m_int1 = muro(linea((6, 0), (6, 8)), "CoreCenterline", "tabique10", 0.10, (1, 0),
                  parameters={"Marca": "T1", "Función": "Interior", "Resistencia al fuego": None})
    m_int2 = muro(linea((0, 4), (6, 4)), "CoreFaceInterior", "tabique10", 0.10, (0, -1), flipped=True,
                  parameters={"Marca": "T2", "Función": "Interior", "Resistencia al fuego": None})
    # Curvos en los dos sentidos (Planta 1).
    m_curvo_ccw = muro(arco((6, 8), 3.0, 0.0, math.pi / 2), "WallCenterline", "ladrillo25", 0.25, (0, 1),
                       nivel_uid=P1, topLevelUniqueId=nivel["Planta 2"])
    m_curvo_cw = muro(arco((6, 8), 3.0, math.pi, math.pi / 2), "WallCenterline", "ladrillo25", 0.25, (0, 1),
                      nivel_uid=P1, topLevelUniqueId=nivel["Planta 2"])
    # Unido a cubierta: altura sacada de la geometría.
    m_unido = muro(linea((0, 0), (0, -4)), "WallCenterline", "ladrillo25", 0.25, (-1, 0), nivel_uid=nivel["Planta 2"],
                   altura=2.85, heightSource="geometry", topLevelUniqueId=None)
    # Apilado: el padre y sus dos miembros.
    apilado = muro(linea((14, 0), (14, 8)), "WallCenterline", "apilado", 0.30, (1, 0), kind="Stacked")
    for tipo_k, base, alto in (("zocalo", 0.0, 1.0), ("ladrillo25", 1.0, 2.2)):
        muro(linea((14, 0), (14, 8)), "WallCenterline", tipo_k, tipos[tipo_k]["width"], (1, 0), kind="StackedMember",
             stackedParentUniqueId=apilado["uniqueId"], baseOffset=base, altura=alto, heightSource="unconnected",
             topLevelUniqueId=None)
    # Muro cortina: viaja como Forma con su cuerpo, en coordenadas del modelo.
    geometrias["muro_cortina"] = caja(6.0, 0.05, 3.2, origen=(0, 11.975, 0))
    muro(linea((0, 12), (6, 12)), "WallCenterline", "cortina", 0.05, (0, 1), kind="Curtain", route="G",
         geometryKey="muro_cortina")

    # --- puertas y ventanas -----------------------------------------------------------
    def abertura(cat, tipo_k, host, dist, ancho, alto, alfeizar, facing, hand, fuente="typeParameter"):
        h = host["locationCurve"]
        a, b = h["start"], h["end"]
        largo = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        t = dist / largo
        # Sin voltear, la cara mira al exterior del muro y la mano es la cara girada -90° (ejes de la familia).
        o = host["orientation"]
        cara = (-o["x"], -o["y"]) if facing else (o["x"], o["y"])
        mano = (-o["y"], o["x"]) if hand else (o["y"], -o["x"])
        return {
            "uniqueId": uid(), "category": cat, "route": "N", "typeUniqueId": T[tipo_k],
            "familyName": tipos[tipo_k]["familyName"], "typeName": tipos[tipo_k]["name"],
            "levelUniqueId": host["levelUniqueId"], "hostUniqueId": host["uniqueId"],
            "location": p3(a["x"] + (b["x"] - a["x"]) * t, a["y"] + (b["y"] - a["y"]) * t, alfeizar),
            "distanceAlongHost": dist, "width": ancho, "height": alto, "widthSource": fuente,
            "heightSource": fuente, "sillHeight": alfeizar, "facingFlipped": facing, "handFlipped": hand,
            "mirrored": False, "facingOrientation": p2(*cara), "handOrientation": p2(*mano),
            "parameters": {"Marca": None, "Fabricante": "Genérico"},
        }

    # Cuatro puertas que abren hacia los cuatro lados.
    puertas = [
        abertura("OST_Doors", "puerta", m_sur, 3.0, 0.9, 2.1, 0.0, False, False),
        abertura("OST_Doors", "puerta", m_sur, 9.0, 0.9, 2.1, 0.0, True, False),
        abertura("OST_Doors", "puerta", m_int1, 2.0, 0.9, 2.1, 0.0, False, True),
        abertura("OST_Doors", "puerta", m_int1, 6.0, 0.9, 2.1, 0.0, True, True),
    ]
    for i, d in enumerate(puertas, 1):
        d["mark"] = f"P{i}"
    ventanas = [
        abertura("OST_Windows", "ventana", m_este, 2.0, 1.2, 1.2, 0.9, False, False),
        abertura("OST_Windows", "ventana", m_norte, 4.0, 1.2, 1.2, 0.9, False, False),
        # Familia sin WINDOW_WIDTH: el ancho sale del hueco en la geometría.
        abertura("OST_Windows", "ventana_sin", m_oeste, 4.0, 1.5, 1.1, 1.0, False, False, fuente="geometry"),
    ]
    for i, w in enumerate(ventanas, 1):
        w["mark"] = f"V{i}"

    huecos = [
        {"uniqueId": uid(), "category": "OST_SWallRectOpening", "route": "N", "hostUniqueId": m_este["uniqueId"],
         "levelUniqueId": PB, "boundary": rect(5.0, 0.5, 6.0, 2.5), "isRectangular": True,
         "bottomElevation": 0.5, "topElevation": 2.5},
        {"uniqueId": uid(), "category": "OST_ShaftOpening", "route": "N", "hostUniqueId": None,
         "levelUniqueId": PB, "boundary": rect(8.0, 5.0, 9.0, 6.0), "isRectangular": True,
         "bottomElevation": 0.0, "topElevation": 9.6},
    ]

    # --- losas, cielos rasos y cubiertas -----------------------------------------------
    def losa(cat, tipo_k, nivel_uid, contorno, offset, ref, espesor, **extra):
        return {"uniqueId": uid(), "category": cat, "route": "N", "typeUniqueId": T[tipo_k],
                "familyName": tipos[tipo_k]["familyName"], "typeName": tipos[tipo_k]["name"],
                "levelUniqueId": nivel_uid, "outline": contorno, "offset": offset, "referenceFace": ref,
                "thickness": espesor, "isShapeEdited": False, **extra}

    # Losa con un hueco y un lado en arco (de (12,8) a (0,8) por el norte, semicírculo aplanado).
    exterior = {"points": [p2(0, 0), p2(12, 0), p2(12, 8), p2(0, 8)],
                "arcs": [{"begIndex": 2, "endIndex": 3, "arcAngle": round(math.pi / 3, 9)}]}
    geometrias["losa_pendiente"] = caja(4.0, 3.0, 0.2, (14.5, 0.0, -0.2))
    # Área de Revit: 12 × 8 + segmento circular del arco (radio 12, 60°) − hueco de 1 m².
    area_p1 = round(96 + 72 * (math.pi / 3 - math.sin(math.pi / 3)) - 1, 4)
    losas = [
        losa("OST_Floors", "losa20", P1, [exterior, rect(8.0, 5.0, 9.0, 6.0)], 0.0, "top", 0.20, area=area_p1,
             parameters={"Área": area_p1, "Volumen": round(area_p1 * 0.2, 4)}),
        losa("OST_Floors", "losa20", nivel["Planta baja"], [rect(14.5, 0, 18.5, 3)], 0.0, "top", 0.20,
             isShapeEdited=True, slopeAngle=round(math.radians(5), 9), route="G", geometryKey="losa_pendiente"),
    ]
    cielos = [losa("OST_Ceilings", "cielo", PB, [rect(0.125, 0.125, 5.95, 7.875)], 2.7, "bottom", 0.015,
                   area=round(5.825 * 7.75, 5))]

    def borde(a, b, define, pendiente=None):
        # Boceto dibujado a mano (como el botón «Construir Caso Patrón»): el contorno ya es el alero.
        e = {"curve": linea(a, b), "definesSlope": define, "overhang": 0.0}
        if pendiente is not None:
            e["slopeAngle"] = round(math.radians(pendiente), 9)
        return e

    N2 = nivel["Planta 2"]
    geometrias["cubierta_extrusion"] = caja(4.0, 6.0, 1.5)
    cubiertas = [
        {"uniqueId": uid(), "category": "OST_Roofs", "route": "N", "typeUniqueId": T["cubierta"], "kind": "footprint",
         "familyName": "Cubierta básica", "typeName": "Teja 25", "levelUniqueId": N2, "baseOffset": 3.0, "thickness": 0.25,
         "edges": [borde((-0.5, -0.5), (12.5, -0.5), True, 30), borde((12.5, -0.5), (12.5, 8.5), True, 30),
                   borde((12.5, 8.5), (-0.5, 8.5), True, 30), borde((-0.5, 8.5), (-0.5, -0.5), True, 30)],
         # Revit corta el alero a plomo: la cara inferior toca la cota base (6,4 + 3,0) sobre el contorno y la
         # cumbrera queda a 4,5·tg 30° más el espesor medido en vertical.
         "boundingBox": {"min": p3(-0.5, -0.5, 9.4),
                         "max": p3(12.5, 8.5, 9.4 + 4.5 * math.tan(math.radians(30)) + 0.25 / math.cos(math.radians(30)))}},
        {"uniqueId": uid(), "category": "OST_Roofs", "route": "N", "typeUniqueId": T["cubierta"], "kind": "footprint",
         "familyName": "Cubierta básica", "typeName": "Teja 25", "levelUniqueId": PB, "baseOffset": 3.2, "thickness": 0.25,
         "edges": [borde((13.5, -0.5), (18.5, -0.5), True, 15), borde((18.5, -0.5), (18.5, 8.5), False),
                   borde((18.5, 8.5), (13.5, 8.5), False), borde((13.5, 8.5), (13.5, -0.5), False)],
         "boundingBox": {"min": p3(13.5, -0.5, 3.2),
                         "max": p3(18.5, 8.5, 3.2 + 9 * math.tan(math.radians(15)) + 0.25 / math.cos(math.radians(15)))}},
        {"uniqueId": uid(), "category": "OST_Roofs", "route": "G", "typeUniqueId": T["cubierta"], "kind": "extrusion",
         "familyName": "Cubierta básica", "typeName": "Teja 25", "levelUniqueId": P1, "baseOffset": 3.2, "thickness": 0.25,
         "geometryKey": "cubierta_extrusion"},
    ]

    # --- estructura ------------------------------------------------------------------
    def columna(tipo_k, x, y, rot, seccion, media, **extra):
        # media: semiancho de la caja en planta (x, y) respecto al pie del pilar
        return {"uniqueId": uid(), "category": "OST_StructuralColumns", "route": "N", "typeUniqueId": T[tipo_k],
                "familyName": tipos[tipo_k]["familyName"], "typeName": tipos[tipo_k]["name"], "levelUniqueId": PB,
                "location": p3(x, y, 0.0), "rotation": round(rot, 9), "section": seccion, "baseOffset": 0.0,
                "height": 3.2, "topLevelUniqueId": P1, "topOffset": 0.0, "isStructural": True,
                "materialUniqueId": M["hormigon"],
                "boundingBox": {"min": p3(x - media[0], y - media[1], 0.0), "max": p3(x + media[2], y + media[3], 3.2)},
                **extra}

    girado = 0.15 * (math.cos(math.radians(30)) + math.sin(math.radians(30)))
    # Inclinado: sección perpendicular al eje cortada en horizontal, se alarga 1/sen(θ) a lo largo de la inclinación.
    largo_inclinado = 0.15 / math.sin(math.atan2(3.2, 0.8))
    columnas = [
        columna("col_rect", 3.0, 2.0, math.radians(30), {"shape": "rectangular", "width": 0.3, "depth": 0.3},
                (girado, girado, girado, girado)),
        columna("col_circ", 9.0, 2.0, 0.0, {"shape": "circular", "diameter": 0.4}, (0.2, 0.2, 0.2, 0.2)),
        columna("col_rect", 3.0, 6.0, 0.0, {"shape": "rectangular", "width": 0.3, "depth": 0.3},
                (largo_inclinado, 0.15, 0.8 + largo_inclinado, 0.15),
                slanted={"type": "line", "start": p3(3.0, 6.0, 0.0), "end": p3(3.8, 6.0, 3.2)}),
    ]

    def viga(z, a, b):
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        en_x = a[1] == b[1]
        # A lo largo del eje, recortada 0,15 en cada pilar; de través, media sección.
        dx, dy = (-0.15, 0.125) if en_x else (0.125, -0.15)
        return {"uniqueId": uid(), "category": "OST_StructuralFraming", "route": "N", "typeUniqueId": T["viga"],
                "familyName": "Viga hormigón rectangular", "typeName": "25 x 50", "levelUniqueId": P1,
                "axis": {"type": "line", "start": p3(a[0], a[1], z), "end": p3(b[0], b[1], z)},
                "section": {"shape": "rectangular", "width": 0.25, "depth": 0.5}, "rotation": 0.0,
                "zJustification": "Top", "yJustification": "Center", "zOffset": 0.0, "yOffset": 0.0,
                "materialUniqueId": M["hormigon"],
                # Revit recorta la viga en la cara de los pilares: la caja en planta es más corta que el eje.
                "boundingBox": {"min": p3(x0 - dx, y0 - dy, z - 0.5), "max": p3(x1 + dx, y1 + dy, z)}}

    def zapata(x, y, lado, canto, cara):
        return {"uniqueId": uid_tardio(), "category": "OST_StructuralFoundation", "route": "N", "typeUniqueId": T["zapata"],
                "familyName": "Zapata aislada rectangular", "typeName": "120 x 120 x 50", "levelUniqueId": PB,
                "kind": "isolated", "location": p3(x, y, cara), "rotation": 0.0, "width": lado, "length": lado,
                "thickness": canto, "topElevation": cara, "materialUniqueId": M["hormigon"],
                "boundingBox": {"min": p3(x - lado / 2, y - lado / 2, cara - canto), "max": p3(x + lado / 2, y + lado / 2, cara)}}

    cimentaciones = [
        zapata(9.0, 2.0, 1.2, 0.5, 0.0),
        {"uniqueId": uid_tardio(), "category": "OST_StructuralFoundation", "route": "N", "typeUniqueId": T["zapata_corrida"],
         "familyName": "Zapata de muro", "typeName": "Corrida 60 x 40", "levelUniqueId": PB, "kind": "wall",
         "thickness": 0.4, "topElevation": -0.2, "width": 0.6, "materialUniqueId": M["hormigon"],
         "outline": [{"points": [p2(-0.3, -0.3), p2(12.3, -0.3), p2(12.3, 0.3), p2(-0.3, 0.3)]}],
         "boundingBox": {"min": p3(-0.3, -0.3, -0.6), "max": p3(12.3, 0.3, -0.2)}},
    ]

    vigas = [viga(3.2, (3, 2), (9, 2)), viga(3.0, (3, 2), (3, 6)), viga(6.4, (0, 4), (12, 4))]
    vigas[2]["levelUniqueId"] = N2

    # --- escaleras y barandilla ------------------------------------------------------------
    def tramo(path, contrahuellas, z0, z1):
        return {"uniqueId": uid(), "path": [p2(*q) for q in path], "width": 1.0, "riserCount": contrahuellas,
                "baseElevation": z0, "topElevation": z1}

    escaleras = [
        {"uniqueId": uid(), "category": "OST_Stairs", "route": "N", "typeUniqueId": T["escalera"],
         "levelUniqueId": nivel["Sótano"], "topLevelUniqueId": PB, "baseElevation": -3.0, "topElevation": 0.0,
         "actualRiserHeight": 0.1765, "actualTreadDepth": 0.28,
         "runs": [tramo([(20, 0.5), (20, 0.5 + 16 * 0.28)], 17, -3.0, 0.0)]},
        {"uniqueId": uid(), "category": "OST_Stairs", "route": "N", "typeUniqueId": T["escalera"],
         "levelUniqueId": PB, "topLevelUniqueId": P1, "baseElevation": 0.0, "topElevation": 3.2,
         "actualRiserHeight": 0.1778, "actualTreadDepth": 0.28,
         "runs": [tramo([(22.5, 0.5), (22.5, 0.5 + 8 * 0.28)], 9, 0.0, 1.6),
                  tramo([(24.5, 2.74), (24.5, 2.74 - 8 * 0.28)], 9, 1.6, 3.2)],
         "landings": [{"uniqueId": uid(), "outline": rect(22.0, 2.74, 25.0, 3.74), "elevation": 1.6, "thickness": 0.2}]},
    ]
    geometrias["barandilla_900"] = caja(0.05, 4.48, 0.9)
    barandillas = [
        {"uniqueId": uid(), "category": "OST_StairsRailing", "route": "G", "typeUniqueId": T["barandilla"],
         "levelUniqueId": nivel["Sótano"], "hostUniqueId": escaleras[0]["uniqueId"], "height": 0.9,
         "path": [{"type": "line", "start": p3(20.5, 0.5, -3.0), "end": p3(20.5, 4.98, 0.0)}],
         "geometryKey": "barandilla_900"},
    ]

    # --- habitaciones -------------------------------------------------------------------
    def habitacion(numero, nombre, bucle, area, depto):
        pts = bucle["points"]
        perim = sum(math.hypot(pts[i]["x"] - pts[i - 1]["x"], pts[i]["y"] - pts[i - 1]["y"]) for i in range(len(pts)))
        return {"uniqueId": uid(), "category": "OST_Rooms", "route": "N", "levelUniqueId": PB, "name": nombre,
                "number": numero, "department": depto, "occupancy": None, "boundaryLocation": "Finish",
                "boundary": [bucle], "area": round(area, 4), "perimeter": round(perim, 4), "volume": None,
                "baseOffset": 0.0, "upperLimitUniqueId": P1, "limitOffset": 0.0, "unboundedHeight": 3.2,
                "parameters": {"Departamento": depto, "Acabado de suelo": "Porcelanato"}}

    # Interior de acabado: muros de 0,25 m (exterior) y 0,10 m (tabiques).
    def area_rect(x0, y0, x1, y1):
        return (x1 - x0) * (y1 - y0)

    salas = [
        ("1", "Estar", (0.125, 4.05, 5.95, 7.875), "Social"),
        ("2", "Cocina", (0.125, 0.125, 5.95, 3.95), "Servicio"),
        ("3", "Dormitorio", (6.05, 4.0, 11.875, 7.875), "Privado"),
        ("4", "Baño", (6.05, 0.125, 8.0, 3.95), "Servicio"),
        ("5", "Estudio", (8.0, 0.125, 11.875, 3.95), "Privado"),
        ("6", "Garaje", (14.15, 0.0, 18.0, 8.0), "Servicio"),
    ]
    habitaciones = [habitacion(n, nom, rect(*r), area_rect(*r), d) for n, nom, r, d in salas]

    # --- topografía, mobiliario y modelo in situ -----------------------------------------------
    topo = [{
        "uniqueId": uid(), "category": "OST_Toposolid", "route": "N", "typeUniqueId": T["topo"],
        "levelUniqueId": nivel["Sótano"], "thickness": 1.0,
        "boundary": [p3(-10, -10, -0.5), p3(30, -10, -0.2), p3(30, 20, 0.3), p3(-10, 20, 0.0)],
        "points": [p3(5, 5, -0.1), p3(15, 10, 0.4), p3(25, 15, 0.8), p3(0, 15, 0.1), p3(20, 0, -0.3)],
    }]

    def mueble(tipo_k, x, y, rot, size, cat="OST_Furniture"):
        # Como el exportador de Revit: todo ejemplar lleva su cuerpo en coordenadas del modelo.
        geometrias[f"familia_{tipo_k}"] = caja_girada(*size, (x, y, 0.0), rot)
        return {"uniqueId": uid(), "category": cat, "route": "G",
                "typeUniqueId": T[tipo_k], "familyName": tipos[tipo_k]["familyName"], "typeName": tipos[tipo_k]["name"],
                "levelUniqueId": PB, "location": p3(x, y, 0.0), "rotation": round(rot, 9), "mirrored": False,
                "facingFlipped": False, "handFlipped": False, "size": p3(*size), "geometryKey": f"familia_{tipo_k}"}

    muebles = [
        mueble("mesa", 3.0, 5.5, 0.0, (1.6, 0.8, 0.75)),
        mueble("silla", 3.0, 6.3, math.pi, (0.5, 0.5, 0.9)),
        mueble("sofa", 1.5, 7.2, math.radians(45), (2.1, 0.9, 0.8)),
        mueble("cama", 9.0, 6.0, math.radians(90), (1.5, 1.9, 0.5)),
        mueble("inodoro", 7.0, 1.0, 0.0, (0.4, 0.55, 0.4), cat="OST_PlumbingFixtures"),
    ]
    geometrias["in_situ_jardinera"] = caja(3.0, 0.6, 0.5, (1.0, -1.5, 0.0))
    formas = [{
        "uniqueId": uid(), "category": "OST_GenericModel", "route": "G", "levelUniqueId": PB, "isInPlace": True,
        "familyName": "Jardinera in situ", "geometryKey": "in_situ_jardinera",
        # El cuerpo ya va en coordenadas del modelo (como lo exporta Revit): transformación identidad.
        "transform": {"origin": p3(0, 0, 0), "basisX": p3(1, 0, 0), "basisY": p3(0, 1, 0), "basisZ": p3(0, 0, 1)},
    }]

    # --- tuberías y conductos (en Archicad, Formas: la licencia no crea MEP nativo, P13) -------------------
    def instalacion(categoria, sistema, a, b, seccion, nombre_sistema=None, tipo=None):
        clave = f"mep_{len(mep) + 1}"
        if seccion["shape"] == "circular":
            geometrias[clave] = tramo_recto(a, b, seccion["diameter"], lados=8)
        else:
            geometrias[clave] = tramo_recto(a, b, seccion["width"], seccion["depth"])
        e = {"uniqueId": uid(), "category": categoria, "route": "G", "system": sistema, "levelUniqueId": PB,
             "axis": {"type": "line", "start": p3(*a), "end": p3(*b)}, "section": seccion,
             "systemName": nombre_sistema, "geometryKey": clave}
        if tipo:
            e["typeName"] = tipo
        mep.append(e)

    mep: list[dict] = []
    agua = {"shape": "circular", "diameter": 0.028}
    instalacion("OST_PipeCurves", "pipe", (6.3, 0.3, 0.4), (6.3, 3.7, 0.4), agua, "Agua fría doméstica 1", "Cobre")
    instalacion("OST_PipeCurves", "pipe", (6.3, 3.7, 0.4), (6.3, 3.7, 2.8), agua, "Agua fría doméstica 1", "Cobre")
    instalacion("OST_PipeCurves", "pipe", (7.6, 0.3, 0.15), (7.6, 3.7, 0.15), {"shape": "circular", "diameter": 0.11},
                "Saneamiento 1", "PVC")
    instalacion("OST_DuctCurves", "duct", (1.0, 6.5, 2.45), (5.0, 6.5, 2.45),
                {"shape": "rectangular", "width": 0.4, "depth": 0.3}, "Aire de impulsión 1")
    instalacion("OST_DuctCurves", "duct", (5.5, 6.0, 2.45), (5.5, 4.6, 2.45), {"shape": "circular", "diameter": 0.25},
                "Aire de impulsión 1")

    # --- opciones de diseño, grupo y vínculo ------------------------------------------------
    opciones = [
        {"uniqueId": uid(), "setName": "Distribución dormitorio", "name": "A - Cama al norte", "isPrimary": True},
        {"uniqueId": uid(), "setName": "Distribución dormitorio", "name": "B - Cama al este", "isPrimary": False},
    ]
    muebles[3]["designOptionUniqueId"] = opciones[0]["uniqueId"]
    grupo = {"uniqueId": uid(), "name": "Mesa con silla", "memberUniqueIds": [muebles[0]["uniqueId"], muebles[1]["uniqueId"]]}
    for m in muebles[:2]:
        m["groupUniqueId"] = grupo["uniqueId"]
    vinculo = {"uniqueId": uid(), "fileName": "Caso Patron - Estructura vecina.rvt", "bimbridgeFile": None,
               "transform": {"origin": p3(30, 0, 0), "basisX": p3(1, 0, 0), "basisY": p3(0, 1, 0), "basisZ": p3(0, 0, 1)}}

    # --- armado del pilar girado (3, 2): 4 varillas de 14 en las esquinas y estribos de 10 cada 15 cm ---------
    def en_pilar(x, y, z):
        c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
        return [round(3.0 + x * c - y * s, 6), round(2.0 + x * s + y * c, 6), z]

    def armadura(tipo, diametro, estilo, forma, formas_varilla):
        largo = sum(len(b.get("offsets", [0])) * sum(math.dist(p, q) for p, q in zip(b["points"], b["points"][1:]))
                    for b in formas_varilla)
        return {"uniqueId": uid_tardio(), "category": "OST_Rebar", "route": "H", "familyName": "Barra de armadura",
                "typeName": tipo, "diameter": diametro, "style": estilo, "shapeName": forma,
                "totalLength": round(largo, 4), "reinforcedElementUniqueId": columnas[0]["uniqueId"], "bars": formas_varilla}

    e0 = en_pilar(-0.093, -0.093, 0.04)
    esquinas = [en_pilar(sx * 0.093, sy * 0.093, 0.04) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    # El estribo: las cuatro esquinas chaflanadas y los dos extremos separados, como sale de Revit con sus dobleces.
    r, b = 0.105, 0.03
    vuelta = [(-r + b, -r), (r - b, -r), (r, -r + b), (r, r - b), (r - b, r), (-r + b, r), (-r, r - b), (-r, -r + b)]
    armaduras = [
        armadura("14 mm", 0.014, "standard", "00", [
            {"points": [e0, [e0[0], e0[1], 3.16]], "offsets": [[round(p[i] - e0[i], 6) for i in range(3)] for p in esquinas]}]),
        armadura("10 mm", 0.01, "stirrupTie", "T1", [
            {"points": [en_pilar(x, y, 0.05) for x, y in vuelta], "offsets": [[0.0, 0.0, round(0.15 * i, 4)] for i in range(21)]}]),
    ]

    omitidos = [{"uniqueId": uid(), "category": "OST_FabricReinforcement",
                 "reason": "Las mallas electrosoldadas no se trasladan.", "manualProcedure": None}]

    model = {
        "schemaVersion": "4.0.0",
        "project": {"name": "Caso Patrón", "number": "CP-001", "clientName": "Banco de pruebas", "address": "Calle Falsa 123",
                    "status": "Diseño", "issueDate": "2026-10-15", "author": "BIM Bridge",
                    "custom": {"Arquitecto responsable": "E. Escobar"}},
        "location": {"origin": "projectBasePoint", "originInInternal": p3(0, 0, 0), "angleToTrueNorth": round(math.radians(12), 9),
                     "latitude": -12.0464, "longitude": -77.0428, "elevation": 150.0, "placeName": "Lima", "timeZone": -5},
        "levels": levels,
        "materials": list(mats.values()),
        "types": list(tipos.values()),
        "parameterDefinitions": [
            {"name": "Marca", "builtIn": "ALL_MODEL_MARK", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": True},
            {"name": "Función", "builtIn": "FUNCTION_PARAM", "dataType": "autodesk.spec:spec.int64-2.0.0", "storageType": "Integer", "unit": "", "isInstance": False},
            {"name": "Resistencia al fuego", "builtIn": "FIRE_RATING", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": False},
            {"name": "Fabricante", "builtIn": "ALL_MODEL_MANUFACTURER", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": False},
            {"name": "Área", "builtIn": "HOST_AREA_COMPUTED", "dataType": "autodesk.spec.aec:area-2.0.0", "storageType": "Double", "unit": "m2", "isInstance": True},
            {"name": "Volumen", "builtIn": "HOST_VOLUME_COMPUTED", "dataType": "autodesk.spec.aec:volume-2.0.0", "storageType": "Double", "unit": "m3", "isInstance": True},
            {"name": "Departamento", "builtIn": "ROOM_DEPARTMENT", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": True},
            {"name": "Acabado de suelo", "builtIn": "ROOM_FINISH_FLOOR", "dataType": "autodesk.spec:spec.string-2.0.0", "storageType": "String", "unit": "", "isInstance": True},
        ],
        "phases": [{"name": "Existente", "sequence": 1}, {"name": "Nueva construcción", "sequence": 2}],
        "designOptions": opciones,
        "groups": [grupo],
        "links": [vinculo],
        "geometries": geometrias,
        "elements": {
            "walls": muros, "doors": puertas, "windows": ventanas, "openings": huecos, "floors": losas,
            "ceilings": cielos, "roofs": cubiertas, "columns": columnas, "beams": vigas, "foundations": cimentaciones,
            "stairs": escaleras, "railings": barandillas, "rooms": habitaciones, "topography": topo,
            "familyInstances": muebles, "genericForms": formas, "mep": mep, "rebars": armaduras, "skipped": omitidos,
        },
    }

    # --- vistas y anotaciones ---------------------------------------------------------------
    def vista(nombre, tipo_v, escala, ruta="N", **extra):
        return {"uniqueId": uid(), "name": nombre, "viewType": tipo_v, "route": ruta, "scale": escala, **extra}

    crop = lambda a, b: {"min": p3(*a), "max": p3(*b), "active": True}  # noqa: E731
    v_pb = vista("Planta baja", "FloorPlan", 100, levelUniqueId=PB, templateName="Arquitectura 1:100", annotations=[
        {"uniqueId": uid(), "kind": "text", "position": p2(1.0, 9.0), "text": "VIVIENDA CASO PATRÓN", "height": 0.0035, "angle": 0.0, "justification": "Left"},
        {"uniqueId": uid(), "kind": "tag", "position": p2(3.0, -0.8), "taggedUniqueId": puertas[0]["uniqueId"], "text": "P1", "hasLeader": False},
        {"uniqueId": uid(), "kind": "tag", "position": p2(3.0, 5.0), "taggedUniqueId": habitaciones[0]["uniqueId"], "text": "Estar 22,30 m²", "hasLeader": False},
        {"uniqueId": uid(), "kind": "dimension", "dimensionType": "linear", "points": [p2(0, 0), p2(12, 0)],
         "referenceUniqueIds": [m_oeste["uniqueId"], m_este["uniqueId"]], "linePosition": p2(6, -1.5), "valueText": "12,00"},
        {"uniqueId": uid(), "kind": "dimension", "dimensionType": "spotElevation", "points": [p2(2, 2), p2(2.5, 2.5)], "valueText": "±0,00"},
        {"uniqueId": uid(), "kind": "keynote", "position": p2(12.5, 4.0), "key": "04 21 13", "text": "Fábrica de ladrillo", "taggedUniqueId": m_este["uniqueId"]},
    ])
    v_p1 = vista("Planta 1", "FloorPlan", 100, levelUniqueId=P1, templateName="Arquitectura 1:100")
    v_s1 = vista("Sección A-A", "Section", 50, origin=p3(6, 4, 0), viewDirection=p3(0, 1, 0), upDirection=p3(0, 0, 1),
                 cropBox=crop((-8, -4, 0), (8, 10, 6)), farClipOffset=10.0)
    v_s2 = vista("Sección B-B", "Section", 50, origin=p3(3, 4, 0), viewDirection=p3(1, 0, 0), upDirection=p3(0, 0, 1),
                 cropBox=crop((-5, -4, 0), (5, 10, 6)), farClipOffset=12.0)
    v_alz = vista("Alzado Sur", "Elevation", 100, origin=p3(6, -10, 0), viewDirection=p3(0, 1, 0), upDirection=p3(0, 0, 1),
                  cropBox=crop((-10, -4, 0), (10, 12, 30)), farClipOffset=30.0)
    v_det = vista("Detalle encuentro muro-losa", "Detail", 5, origin=p3(0, 0, 3.2), viewDirection=p3(0, 1, 0),
                  upDirection=p3(0, 0, 1), cropBox=crop((-0.5, 2.7, 0), (0.5, 3.7, 1)), annotations=[
        {"uniqueId": uid(), "kind": "detailCurve", "curve": linea((-0.3, 3.2), (0.3, 3.2)), "lineStyle": "Líneas finas"},
        {"uniqueId": uid(), "kind": "filledRegion", "outline": [rect(-0.125, 2.9, 0.125, 3.2)], "regionType": "Ladrillo", "foregroundPattern": "Ladrillo"},
    ])
    v_dib = vista("Detalle tipo de carpintería", "DraftingView", 10, ruta="2D", annotations=[
        {"uniqueId": uid(), "kind": "detailCurve", "curve": linea((0, 0), (0.9, 0)), "lineStyle": "Líneas anchas"},
        {"uniqueId": uid(), "kind": "detailCurve", "curve": arco((0, 0), 0.9, 0.0, math.pi / 2), "lineStyle": "Líneas finas"},
        {"uniqueId": uid(), "kind": "text", "position": p2(0.1, -0.2), "text": "Hoja de 90 cm", "height": 0.0025},
    ])
    v_ley = vista("Leyenda de muros", "Legend", 50, ruta="2D", annotations=[
        {"uniqueId": uid(), "kind": "text", "position": p2(0, 0), "text": "Ladrillo 25", "height": 0.0025},
        {"uniqueId": uid(), "kind": "filledRegion", "outline": [rect(-0.6, -0.05, -0.1, 0.2)], "regionType": "Ladrillo"},
    ])
    v_3d = vista("{3D}", "ThreeD", 100, ruta="X")
    views = {"schemaVersion": "4.0.0", "views": [v_pb, v_p1, v_s1, v_s2, v_alz, v_det, v_dib, v_ley, v_3d]}

    # --- tablas de planificación -------------------------------------------------------------
    def campo(nombre, param=None, builtin=None, calculado=False, formula=None, totales="none"):
        return {"name": nombre, "heading": nombre, "parameterName": param or (None if calculado else nombre),
                "builtIn": builtin, "isCalculated": calculado, "formula": formula, "isHidden": False, "totals": totales}

    def ancho(n):
        return [0.025] * n

    t_puertas = {
        "schemaVersion": "4.0.0", "uniqueId": uid(), "name": "Tabla de puertas", "category": "OST_Doors", "isItemized": True,
        "fields": [campo("Marca", builtin="ALL_MODEL_MARK"), campo("Ancho", builtin="DOOR_WIDTH"), campo("Altura", builtin="DOOR_HEIGHT"),
                   campo("Superficie de paso", calculado=True, formula="Ancho * Altura")],
        "sortGroup": [{"field": "Marca", "order": "Ascending"}], "showGrandTotal": True,
        "table": {"header": [["Tabla de puertas"], ["Marca", "Ancho", "Altura", "Superficie de paso"]],
                  "body": [[d["mark"], "0,90", "2,10", "1,89 m²"] for d in puertas] + [["Total: 4", "", "", ""]],
                  "columnWidths": ancho(4)},
        "csvFile": "schedules/Tabla de puertas.csv", "rowElements": [[d["uniqueId"]] for d in puertas],
    }

    def largo_muro(m):
        c = m["locationCurve"]
        if c["type"] == "line":
            return math.hypot(c["end"]["x"] - c["start"]["x"], c["end"]["y"] - c["start"]["y"])
        return abs(c["arcAngle"]) * c["radius"]

    muros_tabla = [m for m in muros if m["kind"] != "StackedMember"]
    t_muros = {
        "schemaVersion": "4.0.0", "uniqueId": uid(), "name": "Tabla de muros", "category": "OST_Walls", "isItemized": False,
        "fields": [campo("Tipo", builtin="ELEM_TYPE_PARAM"), campo("Recuento", builtin=None, totales="total"),
                   campo("Longitud", builtin="CURVE_ELEM_LENGTH", totales="total")],
        "filters": [{"field": "Función", "operator": "Equal", "value": "Exterior"}],
        "sortGroup": [{"field": "Tipo", "order": "Ascending", "showHeader": True, "showFooter": True}], "showGrandTotal": True,
        "table": {"header": [["Tabla de muros"], ["Tipo", "Recuento", "Longitud"]],
                  "body": [["Ladrillo 25", "7", f"{sum(largo_muro(m) for m in muros_tabla if m['typeUniqueId'] == T['ladrillo25']):.2f}".replace('.', ',')],
                           ["Total general", str(len(muros_tabla)), ""]],
                  "columnWidths": ancho(3)},
        "csvFile": "schedules/Tabla de muros.csv",
    }
    t_hab = {
        "schemaVersion": "4.0.0", "uniqueId": uid(), "name": "Tabla de habitaciones", "category": "OST_Rooms", "isItemized": True,
        "fields": [campo("Número", builtin="ROOM_NUMBER"), campo("Nombre", builtin="ROOM_NAME"),
                   campo("Área", builtin="ROOM_AREA", totales="total"), campo("Departamento", builtin="ROOM_DEPARTMENT")],
        "sortGroup": [{"field": "Número", "order": "Ascending"}], "showGrandTotal": True,
        "table": {"header": [["Tabla de habitaciones"], ["Número", "Nombre", "Área", "Departamento"]],
                  "body": [[h["number"], h["name"], f"{h['area']:.2f} m²".replace('.', ','), h["department"]] for h in habitaciones]
                  + [["", "Total", f"{sum(h['area'] for h in habitaciones):.2f} m²".replace('.', ','), ""]],
                  "columnWidths": ancho(4)},
        "csvFile": "schedules/Tabla de habitaciones.csv", "rowElements": [[h["uniqueId"]] for h in habitaciones],
    }
    tablas = [t_puertas, t_muros, t_hab]

    # --- hojas ---------------------------------------------------------------------------------
    def vp(vista_, cx, cy, w, h, origen=True):
        # viewOrigin: dónde cae en la hoja el origen del plano 2D de la vista (aquí, 2 cm dentro de la esquina).
        d = {"uniqueId": uid(), "viewUniqueId": vista_["uniqueId"], "center": p2(cx, cy),
             "outline": {"min": p2(cx - w / 2, cy - h / 2), "max": p2(cx + w / 2, cy + h / 2)}, "rotation": "None",
             "title": vista_["name"]}
        if origen:
            d["viewOrigin"] = p2(cx - w / 2 + 0.02, cy - h / 2 + 0.02)
        return d

    A1 = {"familyName": "Cajetín A1", "typeName": "A1 horizontal", "width": 0.841, "height": 0.594}
    A3 = {"familyName": "Cajetín A3", "typeName": "A3 horizontal", "width": 0.420, "height": 0.297}
    revs = [{"sequence": 1, "number": "A", "date": "2026-10-01", "description": "Anteproyecto", "issuedBy": "EE"},
            {"sequence": 2, "number": "B", "date": "2026-10-15", "description": "Revisión cliente", "issuedBy": "EE"}]
    sheets = {"schemaVersion": "4.0.0", "sheets": [
        {"uniqueId": uid(), "number": "A-101", "name": "Plantas", "browserFolders": ["Arquitectura", "Plantas"], "titleBlock": A1,
         "parameters": {"Dibujado por": "EE", "Revisado por": "JE", "Aprobado por": "JE", "Fecha de emisión": "2026-10-15"},
         "viewports": [vp(v_pb, 0.22, 0.32, 0.16, 0.12), vp(v_p1, 0.55, 0.32, 0.16, 0.12)], "schedules": [], "revisions": revs},
        {"uniqueId": uid(), "number": "A-201", "name": "Secciones y alzados", "browserFolders": ["Arquitectura", "Secciones"], "titleBlock": A1,
         "parameters": {"Dibujado por": "EE"},
         "viewports": [vp(v_s1, 0.20, 0.40, 0.30, 0.14), vp(v_s2, 0.20, 0.18, 0.30, 0.14), vp(v_alz, 0.58, 0.30, 0.25, 0.18)],
         "schedules": [], "revisions": revs[:1]},
        {"uniqueId": uid(), "number": "A-501", "name": "Detalles", "browserFolders": ["Arquitectura", "Detalles"], "titleBlock": A3,
         "parameters": {}, "viewports": [vp(v_det, 0.10, 0.15, 0.10, 0.10), vp(v_dib, 0.24, 0.15, 0.10, 0.10)],
         "schedules": [], "revisions": []},
        {"uniqueId": uid(), "number": "A-601", "name": "Tablas y leyendas", "browserFolders": ["Arquitectura"], "titleBlock": A3,
         "parameters": {}, "viewports": [vp(v_ley, 0.32, 0.20, 0.08, 0.08, origen=False)],
         "schedules": [{"uniqueId": uid(), "scheduleUniqueId": t["uniqueId"], "point": p2(0.02, 0.28 - 0.09 * i)} for i, t in enumerate(tablas)],
         "revisions": []},
    ]}

    archivos: dict[str, object] = {
        "model.json": model,
        "views.json": views,
        "sheets.json": sheets,
        **{f"schedules/{t['name']}.json": t for t in tablas},
    }

    # --- manifiesto (al final, con las huellas) ------------------------------------------------
    def sha(o):
        return hashlib.sha256(json.dumps(o, ensure_ascii=False, indent=1).encode("utf-8")).hexdigest()

    tipo_de = lambda r: "model" if r == "model.json" else "views" if r == "views.json" else "sheets" if r == "sheets.json" else "schedule"  # noqa: E731
    conteo = {k: len(v) for k, v in model["elements"].items() if v}
    archivos["manifest.json"] = {
        "schemaVersion": "4.0.0",
        "producer": {"name": "BimBridge.Revit", "version": "0.1.0"},
        "revit": {"versionNumber": "2026", "versionBuild": "26.0.4.409", "language": "ESP"},
        "source": {"fileName": "Caso Patron.rvt", "title": "Caso Patron", "documentUniqueId": DOC, "isWorkshared": False},
        "exportedAt": "2026-10-15T12:00:00+00:00",
        "exportedBy": "Escrito a mano para la Fase 1",
        "coordinateOrigin": "projectBasePoint",
        "units": {"length": "m", "angle": "rad"},
        "profile": "Todo",
        "contents": [{"path": r, "kind": tipo_de(r), "sha256": sha(o)} for r, o in archivos.items()],
        "counts": conteo,
    }

    # --- cantidades esperadas ------------------------------------------------------------------
    expected = {
        "description": "Cantidades conocidas del Caso Patrón. Metros, m², m³. Tolerancias del plan: posición ±1 mm, cantidades ±0,5 %.",
        "tolerances": {"position": 0.001, "quantityPercent": 0.5, "sheetPosition": 0.002, "topographyPoint": 0.005},
        "stories": [{"name": n, "elevation": e} for n, (e, s) in niveles.items() if s],
        "ignoredLevels": [n for n, (e, s) in niveles.items() if not s],
        "counts": conteo,
        "walls": {m["uniqueId"]: {"length": round(largo_muro(m), 4), "height": m["height"]} for m in muros if m["route"] == "N"},
        "rooms": {h["number"]: {"name": h["name"], "area": h["area"]} for h in habitaciones},
        "roomsTotalArea": round(sum(h["area"] for h in habitaciones), 4),
        "stairs": [{"uniqueId": s["uniqueId"], "runs": len(s["runs"]), "risers": sum(r["riserCount"] for r in s["runs"]),
                    "riserHeight": s["actualRiserHeight"], "treadDepth": s["actualTreadDepth"]} for s in escaleras],
        "doors": {d["mark"]: {"facingFlipped": d["facingFlipped"], "handFlipped": d["handFlipped"], "width": d["width"]} for d in puertas},
        "sheets": [{"number": s["number"], "name": s["name"], "width": s["titleBlock"]["width"], "height": s["titleBlock"]["height"],
                    "viewports": len(s["viewports"])} for s in sheets["sheets"]],
    }
    return {"archivos": archivos, "expected": expected}


def _png(ancho: int, alto: int, color) -> bytes:
    """PNG liso sin dependencias (la textura del yeso del Caso Patrón)."""
    def trozo(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)
    filas = b"".join(b"\x00" + bytes(color) * ancho for _ in range(alto))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))


# Archivos que no son JSON: las imágenes de las texturas.
BINARIOS = {"textures/Yeso_fino.png": _png(16, 16, (242, 242, 236))}


def escribir() -> None:
    datos = construir()
    if SALIDA.exists():
        for f in sorted(SALIDA.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
    for ruta, doc in datos["archivos"].items():
        destino = SALIDA / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    (AQUI / "expected.json").write_text(json.dumps(datos["expected"], ensure_ascii=False, indent=1), encoding="utf-8")
    for ruta, contenido in BINARIOS.items():
        (SALIDA / ruta).parent.mkdir(parents=True, exist_ok=True)
        (SALIDA / ruta).write_bytes(contenido)
    with zipfile.ZipFile(AQUI / "caso_patron.bimbridge", "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, doc in datos["archivos"].items():
            z.writestr(ruta, json.dumps(doc, ensure_ascii=False, indent=1))
        for ruta, contenido in BINARIOS.items():
            z.writestr(ruta, contenido)
    print(f"{len(datos['archivos'])} archivos en {SALIDA} y caso_patron.bimbridge")


if __name__ == "__main__":
    escribir()
