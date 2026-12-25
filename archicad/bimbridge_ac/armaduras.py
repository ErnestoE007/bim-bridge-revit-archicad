"""Armaduras de acero de Revit (`elements.rebars`) en Archicad, que no tiene herramienta de armado.

Revit manda el eje de cada varilla (metros, en el origen del paquete) y su diámetro. Aquí se escribe con eso un IFC
propio con un IfcReinforcingBar por conjunto de varillas de Revit y Archicad lo fusiona. No se usa el IFC de Revit
porque el GlobalId que da a las varillas no sale del UniqueId, puede partir un conjunto en una pieza por varilla y no
sirve para modelos vinculados, que es donde suele estar la estructura.

Cómo entra una varilla en Archicad depende de su traductor de importación, así que antes de mandar todo se prueba con
unas pocas y se miden (caja 3D). Se intenta, por orden:
- «barrido»: IfcSweptDiskSolid, el cuerpo exacto y el archivo más ligero.
- «facetado»: el mismo cuerpo como IfcFacetedBrep de caras planas.
- «forma»: sin IFC, como Forma (CreateMorphs), igual que las tuberías.

El GlobalId lleva la huella del contenido: lo nuevo nunca choca con lo de la importación anterior, que solo se borra
cuando lo nuevo ya está. Lo que no cambió en Revit no se toca.
"""
from __future__ import annotations

import math
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import ifc
from .atributos import _clave, leer_cabeceras
from .configuracion import Configuracion
from .errores import ErrorBimBridge
from .estado_mapeo import EstadoMapeo, huella
from .mobiliario import _caja_leida
from .muros import _error, _lote, cuerpo_forma

ETIQUETA = "Armaduras"
LISTA = "rebars"
METODOS = ("barrido", "facetado", "forma")
COMANDOS = {"barrido": ifc.COMANDO, "facetado": ifc.COMANDO, "forma": "CreateMorphs"}
MUESTRA = 4                 # conjuntos con los que se prueba cada método antes de mandarlos todos
LADOS = 6                   # caras de una varilla facetada
FLECHA = 0.003              # m: al facetar, lo que un doblez puede apartarse de su curva (6000 conjuntos eran 1,5 GB)
MAX_PUNTOS_IFC = 400_000    # puntos por archivo IFC: un modelo grande se fusiona en varias tandas
TOLERANCIA = 0.02           # m, entre la caja de Revit y la de Archicad
_ESPACIO = uuid.UUID("5b8f6b0e-6a1c-4d0e-9d3c-7f1f6a0b2c11")
_ALFABETO = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"

Punto = tuple[float, float, float]


# --- geometría ---------------------------------------------------------------------------------

def ejes(e: dict) -> list[list[Punto]]:
    """El eje de cada varilla del conjunto: cada forma, en cada uno de sus sitios."""
    salida = []
    for b in e["bars"]:
        for dx, dy, dz in b.get("offsets") or [(0.0, 0.0, 0.0)]:
            salida.append([(x + dx, y + dy, z + dz) for x, y, z in b["points"]])
    return salida


def caja(e: dict) -> tuple[float, float, float, float, float, float]:
    """Caja 3D del conjunto (xMin, xMax, yMin, yMax, zMin, zMax). Los extremos de una varilla son planos: el radio solo
    cuenta de través."""
    r = float(e["diameter"]) / 2
    lados = [math.inf, -math.inf] * 3
    for eje in ejes(e):
        for a, b in zip(eje, eje[1:]):
            d = _unitario(_resta(b, a))
            for i in range(3):
                ancho = r * math.sqrt(max(0.0, 1 - d[i] * d[i]))
                lados[2 * i] = min(lados[2 * i], a[i] - ancho, b[i] - ancho)
                lados[2 * i + 1] = max(lados[2 * i + 1], a[i] + ancho, b[i] + ancho)
    return tuple(lados)        # type: ignore[return-value]


def _resta(a: Punto, b: Punto) -> Punto:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _escalar(a: Punto, b: Punto) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cruz(a: Punto, b: Punto) -> Punto:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unitario(a: Punto) -> Punto:
    n = math.sqrt(_escalar(a, a))
    return a[0] / n, a[1] / n, a[2] / n


def tubo(eje: list[Punto], radio: float, lados: int = LADOS) -> tuple[list[Punto], list[list[int]]]:
    """Cuerpo cerrado de caras planas a lo largo del eje. En cada esquina el anillo está en el plano bisector, así la
    varilla conserva su grueso en todos los tramos. Las caras miran hacia fuera."""
    direcciones = [_unitario(_resta(b, a)) for a, b in zip(eje, eje[1:])]
    d = direcciones[0]
    menor = min(range(3), key=lambda i: abs(d[i]))
    u = _unitario(_cruz(d, tuple(1.0 if i == menor else 0.0 for i in range(3))))   # type: ignore[arg-type]
    v = _cruz(d, u)
    anillo = []
    for k in range(lados):
        c, s = math.cos(2 * math.pi * k / lados) * radio, math.sin(2 * math.pi * k / lados) * radio
        anillo.append(tuple(eje[0][i] + c * u[i] + s * v[i] for i in range(3)))
    vertices: list[Punto] = list(anillo)                                          # type: ignore[arg-type]
    for i, d in enumerate(direcciones):
        siguiente = direcciones[i + 1] if i + 1 < len(direcciones) else d
        n = tuple(d[j] + siguiente[j] for j in range(3))
        avance = _escalar(d, n)                                                   # type: ignore[arg-type]
        if avance < 1e-6:                                                         # vuelve sobre sí misma: corte recto
            n, avance = d, 1.0
        # Cada arista avanza por la dirección del tramo hasta el plano bisector del final.
        anillo = [tuple(p[j] + d[j] * _escalar(_resta(eje[i + 1], p), n) / avance for j in range(3)) for p in anillo]
        vertices += anillo                                                        # type: ignore[arg-type]
    caras = [list(range(lados - 1, -1, -1))]
    for i in range(len(direcciones)):
        a, b = i * lados, (i + 1) * lados
        caras += [[a + k, a + (k + 1) % lados, b + (k + 1) % lados, b + k] for k in range(lados)]
    fin = len(direcciones) * lados
    caras.append(list(range(fin, fin + lados)))
    return vertices, caras


def simplificar(eje: list[Punto], flecha: float = FLECHA) -> list[Punto]:
    """Quita los puntos que se apartan menos de `flecha` de la recta que los salta (Douglas-Peucker)."""
    if len(eje) < 3:
        return eje
    a, b = eje[0], eje[-1]
    ab = _resta(b, a)
    largo2 = _escalar(ab, ab)

    def distancia(p: Punto) -> float:
        ap = _resta(p, a)
        t = min(1.0, max(0.0, _escalar(ap, ab) / largo2)) if largo2 > 1e-12 else 0.0
        d = _resta(ap, (ab[0] * t, ab[1] * t, ab[2] * t))
        return math.sqrt(_escalar(d, d))

    i = max(range(1, len(eje) - 1), key=lambda k: distancia(eje[k]))
    if distancia(eje[i]) <= flecha:
        return [a, b]
    return simplificar(eje[:i + 1], flecha)[:-1] + simplificar(eje[i:], flecha)


def malla(e: dict) -> dict:
    """El conjunto entero como malla del contrato, para crearlo como Forma."""
    vertices: list[dict] = []
    caras: list[list[int]] = []
    for eje in ejes(e):
        vs, cs = tubo(simplificar(eje), float(e["diameter"]) / 2)
        base = len(vertices)
        vertices += [{"x": x, "y": y, "z": z} for x, y, z in vs]
        caras += [[base + i for i in cara] for cara in cs]
    return {"vertices": vertices, "faces": caras, "isClosed": True}


# --- plan --------------------------------------------------------------------------------------

@dataclass
class ArmaduraPlan:
    elemento: dict
    capa: str
    accion: str = "crear"                                 # crear | actualizar | sin_cambios
    previos: list[str] = field(default_factory=list)      # GUID de lo importado antes que sigue en Archicad

    @property
    def firma(self) -> dict:
        return self.elemento

    @property
    def uid(self) -> str:
        return self.elemento["uniqueId"]

    @property
    def nombre(self) -> str:
        return f"Armadura «{self.elemento.get('typeName') or 'varilla'}»"

    @property
    def varillas(self) -> int:
        return sum(len(b.get("offsets") or [1]) for b in self.elemento["bars"])


@dataclass
class PlanArmaduras:
    elementos: list[ArmaduraPlan] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def pendientes(self) -> list[ArmaduraPlan]:
        return [p for p in self.elementos if p.accion != "sin_cambios"]

    @property
    def hay_cambios(self) -> bool:
        return bool(self.pendientes)

    def describir(self) -> list[str]:
        pendientes = self.pendientes
        lineas = []
        nuevas = [p for p in pendientes if p.accion == "crear"]
        cambian = [p for p in pendientes if p.accion == "actualizar"]
        if nuevas:
            lineas.append(f"Crear {len(nuevas)} conjuntos de varillas ({sum(p.varillas for p in nuevas)} varillas) "
                          "con su forma y su sitio de Revit")
        if cambian:
            lineas.append(f"Rehacer {len(cambian)} conjuntos de varillas que cambiaron en Revit")
        iguales = len(self.elementos) - len(pendientes)
        if lineas and iguales:
            lineas.append(f"{iguales} conjuntos de varillas sin cambios")
        return lineas


def planificar(modelo: dict, config: Configuracion, estado: EstadoMapeo | None = None,
               vivos: set[str] | None = None) -> PlanArmaduras:
    plan = PlanArmaduras()
    vivos = {g.upper() for g in (vivos or set())}
    for e in (modelo.get("elements") or {}).get(LISTA) or []:
        capa, _ = config.capa_para(e["category"], e.get("typeName"))
        p = ArmaduraPlan(e, capa)
        if estado is not None:
            guids = [g for k in [p.uid] + ifc._partes(estado, p.uid) if (g := estado.guid_de(k))]
            p.previos = [g for g in guids if g.upper() in vivos]
            if p.previos:
                igual = len(p.previos) == len(guids) and estado.clasificar(p.firma) == "sin_cambios"
                p.accion = "sin_cambios" if igual else "actualizar"
        plan.elementos.append(p)
    return plan


# --- IFC ---------------------------------------------------------------------------------------

def global_id(texto: str) -> str:
    """GlobalId de IFC (22 caracteres) que siempre es el mismo para el mismo texto."""
    n = uuid.uuid5(_ESPACIO, texto).int
    letras = []
    for _ in range(22):
        n, resto = divmod(n, 64)
        letras.append(_ALFABETO[resto])
    return "".join(reversed(letras))


def _id_de(p: ArmaduraPlan, metodo: str) -> str:
    return global_id(f"{p.uid}|{huella(p.elemento)}|{metodo}")


def _texto(s: object) -> str:
    """Cadena de un archivo IFC: lo que no es ASCII va como \\X2\\…\\X0\\ (UTF-16)."""
    salida = []
    for c in str(s):
        if c == "'":
            salida.append("''")
        elif c == "\\":
            salida.append("\\\\")
        elif 32 <= ord(c) < 127:
            salida.append(c)
        else:
            salida.append("\\X2\\" + c.encode("utf-16-be").hex().upper() + "\\X0\\")
    return "'" + "".join(salida) + "'"


def _num(x: float) -> str:
    t = f"{x:.6f}".rstrip("0")
    return "0." if t in ("-0.", "0.") else t


class _Escritor:
    def __init__(self) -> None:
        self.lineas: list[str] = []

    def __call__(self, entidad: str) -> str:
        self.lineas.append(f"#{len(self.lineas) + 1}={entidad};")
        return f"#{len(self.lineas)}"

    def punto(self, p: Punto) -> str:
        return self(f"IFCCARTESIANPOINT(({','.join(_num(x) for x in p)}))")


def piso_de(e: dict, pisos: list[dict]) -> dict:
    """El piso de Archicad (GetStories) en el que está la altura media del conjunto."""
    z0, z1 = caja(e)[4:]
    orden = sorted(pisos, key=lambda s: float(s["level"]))
    debajo = [s for s in orden if float(s["level"]) <= (z0 + z1) / 2 + 1e-6]
    return debajo[-1] if debajo else orden[0]


def escribir_ifc(planes: list[ArmaduraPlan], pisos: list[dict], metodo: str = "barrido") -> str:
    """IFC2x3 con los pisos que ya tiene Archicad (así la fusión no crea otros) y un IfcReinforcingBar por conjunto."""
    w = _Escritor()
    ahora = datetime.now(timezone.utc)
    persona = w("IFCPERSON($,$,'BIM Bridge',$,$,$,$,$)")
    organizacion = w("IFCORGANIZATION($,'BIM Bridge',$,$,$)")
    quien = w(f"IFCPERSONANDORGANIZATION({persona},{organizacion},$)")
    programa = w(f"IFCAPPLICATION({organizacion},'1.0','BIM Bridge','BIMBridge')")
    hist = w(f"IFCOWNERHISTORY({quien},{programa},$,.ADDED.,$,$,$,{int(ahora.timestamp())})")
    origen = w.punto((0.0, 0.0, 0.0))
    ejes_mundo = w(f"IFCAXIS2PLACEMENT3D({origen},$,$)")
    contexto = w(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{ejes_mundo},$)")
    cuerpo = w(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,{contexto},$,.MODEL_VIEW.,$)")
    unidades = w("IFCUNITASSIGNMENT((" + ",".join([
        w("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)"), w("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)"),
        w("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)"), w("IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)")]) + "))")
    proyecto = w(f"IFCPROJECT('{global_id('proyecto')}',{hist},'BIM Bridge',$,$,$,$,({contexto}),{unidades})")
    en_sitio = w(f"IFCLOCALPLACEMENT($,{ejes_mundo})")
    sitio = w(f"IFCSITE('{global_id('sitio')}',{hist},'Sitio',$,$,{en_sitio},$,$,.ELEMENT.,$,$,$,$,$)")
    en_edificio = w(f"IFCLOCALPLACEMENT({en_sitio},{ejes_mundo})")
    edificio = w(f"IFCBUILDING('{global_id('edificio')}',{hist},'Edificio',$,$,{en_edificio},$,$,.ELEMENT.,$,$,$)")
    orden = sorted(pisos, key=lambda s: float(s["level"]))
    plantas: dict[int, tuple[str, str, float]] = {}
    for s in orden:
        cota = float(s["level"])
        ejes_piso = w(f"IFCAXIS2PLACEMENT3D({w.punto((0.0, 0.0, cota))},$,$)")
        lugar = w(f"IFCLOCALPLACEMENT({en_edificio},{ejes_piso})")
        planta = w(f"IFCBUILDINGSTOREY('{global_id('piso ' + str(s['index']))}',{hist},{_texto(s.get('name') or s['index'])},"
                   f"$,$,{lugar},$,$,.ELEMENT.,{_num(cota)})")
        plantas[int(s["index"])] = (planta, lugar, cota)
    w(f"IFCRELAGGREGATES('{global_id('proyecto-sitio')}',{hist},$,$,{proyecto},({sitio}))")
    w(f"IFCRELAGGREGATES('{global_id('sitio-edificio')}',{hist},$,$,{sitio},({edificio}))")
    w(f"IFCRELAGGREGATES('{global_id('edificio-pisos')}',{hist},$,$,{edificio},({','.join(p[0] for p in plantas.values())}))")
    color = w("IFCCOLOURRGB($,0.45,0.42,0.4)")
    acabado = w(f"IFCSURFACESTYLERENDERING({color},0.,$,$,$,$,$,$,.NOTDEFINED.)")
    superficie = w(f"IFCSURFACESTYLE({_texto('Acero de armar')},.BOTH.,({acabado}))")
    estilo = w(f"IFCPRESENTATIONSTYLEASSIGNMENT(({superficie}))")
    material = w(f"IFCMATERIAL({_texto('Acero de armar')})")

    de_piso: dict[int, list[str]] = {}
    for p in planes:
        e = p.elemento
        radio = float(e["diameter"]) / 2
        piso = int(piso_de(e, orden)["index"])
        _planta, lugar_planta, cota = plantas[piso]
        solidos = []
        for eje in ejes(e):
            local = [(x, y, z - cota) for x, y, z in eje]
            if metodo == "barrido":
                linea = w(f"IFCPOLYLINE(({','.join(w.punto(q) for q in local)}))")
                solido = w(f"IFCSWEPTDISKSOLID({linea},{_num(radio)},$,0.,{_num(float(len(local) - 1))})")
            else:
                vertices, caras = tubo(simplificar(local), radio)
                puntos = [w.punto(q) for q in vertices]
                planas = []
                for cara in caras:
                    lazo = w(f"IFCPOLYLOOP(({','.join(puntos[i] for i in cara)}))")
                    borde = w(f"IFCFACEOUTERBOUND({lazo},.T.)")
                    planas.append(w(f"IFCFACE(({borde}))"))
                capa_cerrada = w(f"IFCCLOSEDSHELL(({','.join(planas)}))")
                solido = w(f"IFCFACETEDBREP({capa_cerrada})")
            w(f"IFCSTYLEDITEM({solido},({estilo}),$)")
            solidos.append(solido)
        clase = "AdvancedSweptSolid" if metodo == "barrido" else "Brep"
        forma = w(f"IFCSHAPEREPRESENTATION({cuerpo},'Body','{clase}',({','.join(solidos)}))")
        producto = w(f"IFCPRODUCTDEFINITIONSHAPE($,$,({forma}))")
        lugar = w(f"IFCLOCALPLACEMENT({lugar_planta},{ejes_mundo})")
        rol = ".LIGATURE." if e.get("style") == "stirrupTie" else ".MAIN."
        largo = float(e["totalLength"]) / max(p.varillas, 1) if e.get("totalLength") else None
        de_piso.setdefault(piso, []).append(w(
            f"IFCREINFORCINGBAR('{_id_de(p, metodo)}',{hist},{_texto(p.nombre)},$,{_texto(e.get('typeName') or '')},{lugar},"
            f"{producto},{_texto(e.get('elementId') or p.uid)},$,{_num(2 * radio)},{_num(math.pi * radio * radio)},"
            f"{_num(largo) if largo else '$'},{rol},$)"))
    todos = [x for lista in de_piso.values() for x in lista]
    for piso, lista in de_piso.items():
        w(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{global_id(f'contenido {piso}')}',{hist},$,$,({','.join(lista)}),{plantas[piso][0]})")
    if todos:
        w(f"IFCRELASSOCIATESMATERIAL('{global_id('acero')}',{hist},$,$,({','.join(todos)}),{material})")
    return "\n".join([
        "ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('ViewDefinition [CoordinationView_V2.0]'),'2;1');",
        f"FILE_NAME('armaduras.ifc','{ahora:%Y-%m-%dT%H:%M:%S}',('BIM Bridge'),(''),'BIM Bridge','BIM Bridge','');",
        "FILE_SCHEMA(('IFC2X3'));", "ENDSEC;", "DATA;", *w.lineas, "ENDSEC;", "END-ISO-10303-21;", ""])


# --- aplicar -----------------------------------------------------------------------------------

@dataclass
class Resultado:
    plan: ArmaduraPlan
    guids: list[str] = field(default_factory=list)
    metodo: str | None = None
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def guid(self) -> str | None:
        return self.guids[0] if self.guids else None


def _id(g: str) -> dict:
    return {"elementId": {"guid": g}}


def tandas(planes: list[ArmaduraPlan], metodo: str) -> list[list[ArmaduraPlan]]:
    """Los conjuntos repartidos en archivos IFC de tamaño manejable."""
    por_punto = 1 if metodo == "barrido" else 2 * LADOS
    salida: list[list[ArmaduraPlan]] = [[]]
    peso = 0
    for p in planes:
        propio = por_punto * sum(len(b["points"]) * len(b.get("offsets") or [1]) for b in p.elemento["bars"])
        if salida[-1] and peso + propio > MAX_PUNTOS_IFC:
            salida.append([])
            peso = 0
        salida[-1].append(p)
        peso += propio
    return salida


def _crear_por_ifc(c, planes: list[ArmaduraPlan], pisos: list[dict], metodo: str, carpeta: Path) -> dict[str, list[str]]:
    """Escribe y fusiona el IFC. Devuelve UniqueId de Revit → GUID de lo que creó Archicad."""
    archivo = carpeta / f"armaduras_{metodo}_{len(planes)}.ifc"
    archivo.write_text(escribir_ifc(planes, pisos, metodo), encoding="ascii")
    antes = ifc._todos(c)
    r = c.tapir(ifc.COMANDO, {"method": "merge", "ifcFilePath": str(archivo)})
    if isinstance(r, dict) and r.get("success") is False:
        raise ErrorBimBridge(f"Archicad no pudo fusionar las armaduras: {(r.get('error') or {}).get('message', r)}")
    nuevos = [e["elementId"]["guid"] for e in c.tapir("GetAllElements").get("elements", [])
              if e["elementId"]["guid"].upper() not in antes]
    if not nuevos:
        return {}
    de = {_id_de(p, metodo): p.uid for p in planes}
    ids = c.tapir("GetIFCIdsOfElements", {"elements": [_id(g) for g in nuevos]}).get("elementIFCIds", [])
    salida: dict[str, list[str]] = {}
    sueltos = []
    for g, item in zip(nuevos, ids):
        uid = de.get(item.get("externalIFCId") or "")
        if uid is None:
            sueltos.append(g)
        else:
            salida.setdefault(uid, []).append(g)
    if sueltos:
        _borrar(c, sueltos)       # lo que no se sabe de quién es no se podría actualizar después: no se deja suelto
    return salida


def _crear_formas(c, planes: list[ArmaduraPlan], pisos: list[dict]) -> tuple[dict[str, list[str]], dict[str, str]]:
    datos = [{"basePoint": {"x": 0.0, "y": 0.0, "z": 0.0}, "floorIndex": int(piso_de(p.elemento, pisos)["index"]),
              "body": cuerpo_forma(malla(p.elemento))} for p in planes]
    guids, fallos = {}, {}
    for p, item in zip(planes, _lote(c, "CreateMorphs", "morphsData", datos, "elements")):
        if (e := _error(item)) is not None:
            fallos[p.uid] = f"CreateMorphs: {e}"
        else:
            guids[p.uid] = [item["elementId"]["guid"]]
    return guids, fallos


def _borrar(c, guids: list[str]) -> list[str]:
    """Borra y devuelve los que Archicad no dejó borrar."""
    salida = _lote(c, "DeleteElements", "elements", [_id(g) for g in guids], "executionResults")
    return [g for g, item in zip(guids, salida) if _error(item) is not None]


def _medir(c, planes: list[ArmaduraPlan], guids: dict[str, list[str]]) -> dict[str, str]:
    """UniqueId → qué no cuadra entre la caja de Revit y la de lo creado (vacío si todo está en su sitio)."""
    pares = [(p.uid, g) for p in planes for g in guids.get(p.uid, [])]
    cajas: dict[str, tuple] = {}
    if pares:
        leidas = c.tapir("Get3DBoundingBoxes", {"elements": [_id(g) for _, g in pares]}).get("boundingBoxes3D", [])
        for (uid, _g), item in zip(pares, leidas):
            if _error(item) is not None:
                continue
            b = _caja_leida(item)
            a = cajas.get(uid)
            cajas[uid] = b if a is None else tuple(min(x, y) if i % 2 == 0 else max(x, y)
                                                   for i, (x, y) in enumerate(zip(a, b)))
    problemas = {}
    for p in planes:
        if p.uid not in guids:
            problemas[p.uid] = "Archicad no la creó"
        elif p.uid not in cajas:
            problemas[p.uid] = "Archicad la creó sin cuerpo 3D"
        else:
            diferencia = max(abs(x - y) for x, y in zip(caja(p.elemento), cajas[p.uid]))
            if diferencia > TOLERANCIA:
                problemas[p.uid] = f"no coincide con Revit: hasta {diferencia:.2f} m de diferencia"
    return problemas


def _muestra(planes: list[ArmaduraPlan]) -> list[ArmaduraPlan]:
    """Unas pocas, de formas distintas: rectas, con dobleces, estribos…"""
    por_forma: dict[int, ArmaduraPlan] = {}
    for p in sorted(planes, key=lambda p: p.varillas):
        por_forma.setdefault(len(p.elemento["bars"][0]["points"]), p)
    formas = sorted(por_forma)
    paso = max(1, math.ceil(len(formas) / MUESTRA))
    return [por_forma[k] for k in formas[::paso]]


def _elegir_metodo(c, planes: list[ArmaduraPlan], pisos: list[dict], carpeta: Path) -> tuple[str, list[str]]:
    """El primer método con el que Archicad crea bien la muestra. La muestra se borra siempre."""
    muestra, motivos = _muestra(planes), []
    for metodo in METODOS[:-1]:
        try:
            guids = _crear_por_ifc(c, muestra, pisos, metodo, carpeta)
        except ErrorBimBridge as exc:
            motivos.append(f"{metodo}: {exc}")
            continue
        problemas = _medir(c, muestra, guids)
        creados = [g for lista in guids.values() for g in lista]
        if creados:
            _borrar(c, creados)
        if not problemas:
            return metodo, motivos
        motivos.append(f"{metodo}: {next(iter(problemas.values()))}")
    return METODOS[-1], motivos


def aplicar(c, plan: PlanArmaduras) -> tuple[list[Resultado], list[str]]:
    """Crea lo nuevo, comprueba que está en su sitio, y solo entonces borra lo de la importación anterior."""
    resultados = [Resultado(p, list(p.previos) if p.accion == "sin_cambios" else []) for p in plan.elementos]
    pendientes = [r for r in resultados if r.plan.accion != "sin_cambios"]
    if not pendientes:
        return resultados, []
    pisos = c.tapir("GetStories")["stories"]
    planes = [r.plan for r in pendientes]
    fallos: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="bimbridge_") as temporal:
        carpeta = Path(temporal)
        metodo, motivos = _elegir_metodo(c, planes, pisos, carpeta)
        if metodo == "forma":
            guids, fallos = _crear_formas(c, planes, pisos)
        else:
            guids = {}
            for tanda in tandas(planes, metodo):
                try:
                    guids.update(_crear_por_ifc(c, tanda, pisos, metodo, carpeta))
                except ErrorBimBridge as exc:         # las demás tandas siguen
                    fallos.update({p.uid: str(exc) for p in tanda})
    problemas = _medir(c, planes, guids)
    avisos = []
    if metodo == "forma":
        avisos.append("Archicad no creó bien las varillas desde IFC y han ido como Forma, con su cuerpo de caras planas "
                      f"({'; '.join(motivos)}).")
    for r in pendientes:
        r.metodo = metodo
        r.guids = guids.get(r.plan.uid, [])
        if not r.guids:
            r.errores.append(fallos.get(r.plan.uid) or problemas[r.plan.uid] + ".")
        elif r.plan.uid in problemas:
            r.avisos.append(f"Revisa su posición: {problemas[r.plan.uid]}.")

    capas = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Layer",))["Layer"]}
    cambios = []
    for r in pendientes:
        if r.guids and _clave(r.plan.capa) not in capas:
            r.avisos.append(f"No encuentro la capa «{r.plan.capa}».")
            continue
        cambios += [(r, g) for g in r.guids]
    detalles = [{**_id(g), "details": {"layerIndex": capas[_clave(r.plan.capa)]}} for r, g in cambios]
    for (r, _g), item in zip(cambios, _lote(c, "SetDetailsOfElements", "elementsWithDetails", detalles, "executionResults")):
        if (e := _error(item)) is not None:
            r.avisos.append(f"No se pudo poner la capa «{r.plan.capa}»: {e}")

    viejos = [(r, g) for r in pendientes if r.guids for g in r.plan.previos]
    if viejos:
        quedan = set(_borrar(c, [g for _, g in viejos]))
        for r, g in viejos:
            if g in quedan:
                r.avisos.append("Archicad no dejó borrar la de la importación anterior: bórrala a mano.")
    return resultados, avisos


def registrar(estado: EstadoMapeo, r: Resultado) -> None:
    ifc.olvidar(estado, r.plan.uid)
    for i, g in enumerate(r.guids):
        clave = r.plan.uid if i == 0 else f"{r.plan.uid}{ifc.PARTE}{i + 1}"
        elemento = r.plan.firma if i == 0 else {**r.plan.firma, "uniqueId": clave}
        estado.registrar(elemento, g, COMANDOS[r.metodo or METODOS[0]])


def describir(r: Resultado) -> str:
    como = "Forma" if r.metodo == "forma" else "Objeto IFC"
    e = r.plan.elemento
    n = r.plan.varillas
    return f"{como}: {n} varilla{'s' if n != 1 else ''} de {float(e['diameter']) * 1000:.0f} mm, capa «{r.plan.capa}»"
