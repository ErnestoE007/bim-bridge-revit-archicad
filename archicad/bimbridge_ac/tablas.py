"""Fase 16 · Tablas de planificación: copia 2D fiel de cada tabla de Revit.

Ningún comando de Tapir ni de la API de Archicad crea Listados Interactivos, así que cada tabla llega como:
- Una Hoja de Trabajo «Tabla - <nombre>» en el Mapa de Vistas, carpeta «Revit/Tablas», a 1:100.
- Dentro, la tabla dibujada con textos y líneas tal como la formatea Revit (celdas, anchos de columna y altos de fila
  en papel). Es una copia estática: no se actualiza al cambiar el modelo en Archicad.
- En su plano, colocada donde estaba en Revit (etapa Planos).
Los datos de cada elemento llegan aparte, como propiedades del grupo «Revit» (etapa Propiedades).

Las revisiones de cada hoja de Revit llegan igual: una tabla «Revisiones <número de hoja>» (Nº, fecha, descripción y,
si los hay, emitida por / a) dibujada en su hoja de trabajo y colocada en su Plano donde el cajetín de Revit tenía su
tabla de revisiones o, si no la tenía, en la esquina superior derecha del papel. Archicad no deja crear Emisiones ni
Cambios por API (Tapir solo los lee), así que el Gestor de Revisiones de Archicad no se toca.

Para no repetir maquinaria, una tabla se presenta a las etapas Vistas, Anotaciones y Planos como una vista más: una
vista de tipo «Schedule» cuyas anotaciones son las líneas y textos de la tabla, con la esquina superior izquierda de la
tabla en el origen de la hoja de trabajo.
"""
from __future__ import annotations

ESCALA = 100                    # la hoja de trabajo va a 1:100: metros de papel × 100 = metros de la hoja de trabajo
ANCHO_POR_DEFECTO = 0.025       # m de papel
ALTO_CABECERA = 0.008
ALTO_CUERPO = 0.006
MARGEN = 0.0015                 # separación del texto al borde de su celda, en papel
ALTURA_TEXTO_MAX = 0.0025       # 2,5 mm
ANCHO_LETRA = 0.7               # ancho medio de una letra, en alturas de texto (medido en Archicad, sin negrita)
ESTRECHO_MIN = 0.75             # lo más que Archicad deja estrechar un texto (widthFactor)
PREFIJO = "Tabla - "
SUBCARPETA = "Tablas"


REVISIONES = "Revisiones "
MARGEN_PAPEL = 0.010            # separación de la tabla de revisiones al borde del papel
ANCHOS_REVISIONES = {"number": 0.012, "date": 0.022, "description": 0.060, "issuedBy": 0.030, "issuedTo": 0.030}
TITULOS_REVISIONES = {"number": "Nº", "date": "Fecha", "description": "Descripción", "issuedBy": "Emitida por",
                      "issuedTo": "Emitida a"}


def uid_revisiones(hoja: dict) -> str:
    """Un UniqueId con la forma de los de Revit (el contrato lo exige): el de la hoja con su número de elemento
    invertido, que Revit nunca alcanza."""
    uid = hoja["uniqueId"]
    return f"{uid[:-8]}{int(uid[-8:], 16) ^ 0xFFFFFFFF:08x}"


def de_revisiones(hojas: list[dict]) -> list[dict]:
    """Una tabla por hoja con revisiones, con la misma forma que las del paquete (schedules/*.json)."""
    salida = []
    for h in hojas:
        revisiones = sorted(h.get("revisions") or [], key=lambda r: r.get("sequence", 0))
        if not revisiones:
            continue
        campos = [k for k in TITULOS_REVISIONES if k in ("number", "date", "description") or any(r.get(k) for r in revisiones)]
        salida.append({"uniqueId": uid_revisiones(h), "name": REVISIONES + h["number"],
                       "table": {"header": [["Revisiones"] + [""] * (len(campos) - 1), [TITULOS_REVISIONES[k] for k in campos]],
                                 "body": [[str(r.get(k) or "") for k in campos] for r in revisiones],
                                 "columnWidths": [ANCHOS_REVISIONES[k] for k in campos]}})
    return salida


def lugar_revisiones(tabla: dict, hoja: dict) -> dict | None:
    """Dónde se coloca la tabla de revisiones en el Plano (como una tabla colocada de Revit), o None si la hoja no
    tiene tamaño (sin cajetín)."""
    uid = uid_revisiones(hoja) + "#colocada"
    revit = hoja.get("revisionSchedule")
    if revit:
        return {"uniqueId": uid, **revit}
    cajetin = hoja.get("titleBlock")
    if not cajetin:
        return None
    ancho, _alto = tamano(tabla)
    return {"uniqueId": uid, "point": {"x": round(float(cajetin["width"]) - MARGEN_PAPEL - ancho, 6),
                                       "y": round(float(cajetin["height"]) - MARGEN_PAPEL, 6)}}


def de_paquete(archivos: dict[str, dict]) -> list[dict]:
    """Las tablas del paquete (schedules/*.json), en orden de nombre."""
    tablas = [doc for ruta, doc in archivos.items() if ruta.startswith("schedules/") and ruta.endswith(".json")]
    return sorted(tablas, key=lambda t: t["name"].lower())


def es_titulo(fila: list[str]) -> bool:
    """Fila de título: solo la primera celda tiene texto (en Revit es una celda combinada a todo lo ancho)."""
    return len(fila) > 1 and bool(fila[0].strip()) and not any(c.strip() for c in fila[1:])


def medidas(tabla: dict) -> tuple[list[float], list[tuple[list[str], float, bool]]]:
    """(anchos de columna, [(celdas, alto, es_cabecera)]) en metros de papel."""
    t = tabla["table"]
    filas = [list(f) for f in t.get("header", [])] + [list(f) for f in t.get("body", [])]
    columnas = max((len(f) for f in filas), default=1)
    anchos = [float(a) for a in t.get("columnWidths", [])][:columnas]
    anchos += [ANCHO_POR_DEFECTO] * (columnas - len(anchos))
    altos_cab = list(t.get("headerRowHeights") or [])
    altos_cue = list(t.get("bodyRowHeights") or [])
    salida = []
    for i, f in enumerate(t.get("header", [])):
        alto = float(altos_cab[i]) if i < len(altos_cab) and altos_cab[i] > 0 else ALTO_CABECERA
        salida.append((list(f) + [""] * (columnas - len(f)), alto, True))
    for i, f in enumerate(t.get("body", [])):
        alto = float(altos_cue[i]) if i < len(altos_cue) and altos_cue[i] > 0 else ALTO_CUERPO
        salida.append((list(f) + [""] * (columnas - len(f)), alto, False))
    return anchos, salida


def tamano(tabla: dict) -> tuple[float, float]:
    """Ancho y alto de la tabla en papel (m)."""
    anchos, filas = medidas(tabla)
    return sum(anchos), sum(alto for _, alto, _ in filas)


def _ajustado(texto: str, altura: float, disponible: float) -> tuple[float, dict]:
    """Revit parte en líneas el texto que no cabe en su celda; aquí se estrecha y, si no basta, se achica. Sin negrita,
    como en Revit."""
    estilo: dict = {"bold": False}
    necesario = len(texto) * ANCHO_LETRA * altura
    if necesario > disponible > 0:
        factor = disponible / necesario
        estilo["widthFactor"] = round(max(factor, ESTRECHO_MIN), 2)
        if factor < ESTRECHO_MIN:
            altura *= factor / ESTRECHO_MIN
    return round(altura, 6), estilo


def _p(x: float, y: float) -> dict:
    return {"x": round(x * ESCALA, 6), "y": round(y * ESCALA, 6)}


def anotaciones(tabla: dict) -> list[dict]:
    """Líneas y textos de la tabla en coordenadas de la hoja de trabajo: esquina superior izquierda en (0, 0)."""
    uid = tabla["uniqueId"]
    anchos, filas = medidas(tabla)
    ancho_total = sum(anchos)
    alto_total = sum(alto for _, alto, _ in filas)
    salida: list[dict] = []

    def linea(nombre: str, x0: float, y0: float, x1: float, y1: float) -> None:
        salida.append({"uniqueId": f"{uid}#{nombre}", "kind": "detailCurve",
                       "curve": {"type": "line", "start": _p(x0, y0), "end": _p(x1, y1)}})

    # Contorno y una línea bajo cada fila.
    linea("borde-arriba", 0, 0, ancho_total, 0)
    linea("borde-izquierda", 0, 0, 0, -alto_total)
    linea("borde-derecha", ancho_total, 0, ancho_total, -alto_total)
    y = 0.0
    inicio_columnas = None          # las verticales empiezan bajo los títulos
    for i, (celdas, alto, _cabecera) in enumerate(filas):
        if inicio_columnas is None and not es_titulo(celdas):
            inicio_columnas = y
        y -= alto
        linea(f"fila-{i}", 0, y, ancho_total, y)
    if inicio_columnas is not None:
        x = 0.0
        for j, a in enumerate(anchos[:-1]):
            x += a
            linea(f"columna-{j}", x, inicio_columnas, x, -alto_total)

    # Textos: centrados en su fila; los títulos, a todo lo ancho; el resto, a la izquierda de su celda.
    y = 0.0
    for i, (celdas, alto, _cabecera) in enumerate(filas):
        medio = y - alto / 2
        altura = min(ALTURA_TEXTO_MAX, alto * 0.5)
        if es_titulo(celdas):
            h, estilo = _ajustado(celdas[0].strip(), altura, ancho_total - 2 * MARGEN)
            salida.append({"uniqueId": f"{uid}#texto-{i}-0", "kind": "text", "text": celdas[0].strip(),
                           "position": _p(ancho_total / 2, medio), "height": h, "justification": "Center",
                           "anchor": "MiddleMiddle", "textStyle": estilo})
        else:
            x = 0.0
            for j, (texto, a) in enumerate(zip(celdas, anchos)):
                if texto.strip():
                    h, estilo = _ajustado(texto.strip(), altura, a - 2 * MARGEN)
                    salida.append({"uniqueId": f"{uid}#texto-{i}-{j}", "kind": "text", "text": texto.strip(),
                                   "position": _p(x + MARGEN, medio), "height": h, "justification": "Left",
                                   "anchor": "LeftMiddle", "textStyle": estilo})
                x += a
        y -= alto
    return salida


def como_vistas(tablas: list[dict]) -> list[dict]:
    """Cada tabla como una vista «Schedule» para las etapas Vistas, Anotaciones y Planos."""
    return [{"uniqueId": t["uniqueId"], "name": PREFIJO + t["name"], "viewType": "Schedule", "scale": ESCALA,
             "route": "2D", "bimbridgeTable": True, "annotations": anotaciones(t)} for t in tablas]


def colocada(tabla: dict, instancia: dict) -> dict:
    """La tabla colocada en una hoja, como una vista colocada: su recorte es el contorno de la tabla y el origen de su
    hoja de trabajo (la esquina superior izquierda) cae en la esquina superior izquierda de la tabla en Revit. Sin
    título de dibujo, como en Revit."""
    ancho, alto = tamano(tabla)
    caja = instancia.get("outline")
    if caja:
        izquierda, arriba = float(caja["min"]["x"]), float(caja["max"]["y"])
    else:
        izquierda, arriba = float(instancia["point"]["x"]), float(instancia["point"]["y"])
    return {"uniqueId": instancia["uniqueId"], "viewUniqueId": tabla["uniqueId"],
            "center": {"x": round(izquierda + ancho / 2, 6), "y": round(arriba - alto / 2, 6)},
            # El recorte, 1 mm más ancho que la tabla para no comerse la mitad del borde.
            "outline": {"min": {"x": round(izquierda - 0.001, 6), "y": round(arriba - alto - 0.001, 6)},
                        "max": {"x": round(izquierda + ancho + 0.001, 6), "y": round(arriba + 0.001, 6)}},
            "rotation": "None", "title": PREFIJO + tabla["name"], "untitled": True, "viewOrigin": {"x": round(izquierda, 6), "y": round(arriba, 6)},
            "angle": 0.0}
