"""Fase 3 · Atributos de Archicad a partir del paquete: capas, superficies, materiales de
construcción, compuestos y categorías de zona.

Todo se busca por nombre antes de crear (es idempotente: la segunda importación no crea nada)
y cada referencia usa el identificador o el índice real que devuelve Archicad, nunca la
posición en una lista.

Quedan para su fase:
- Perfiles (`CreateProfiles`): salen de las secciones `profile` de columnas y vigas (Fase de estructura).
- Combinaciones de capas (`CreateLayerCombinations`): salen de las plantillas de vista (Fase de vistas).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .configuracion import Configuracion

TOLERANCIA_ESPESOR = 0.0005  # metros

TIPOS_ATRIBUTO = ("Layer", "Fill", "Line", "Surface", "BuildingMaterial", "Composite", "ZoneCategory")

# Categoría de Revit con capas compuestas → uso del compuesto en Archicad.
USO_COMPUESTO = {
    "OST_Walls": "Wall",
    "OST_Floors": "Slab",
    "OST_Ceilings": "Slab",
    "OST_StructuralFoundation": "Slab",
    "OST_Roofs": "Roof",
}
NOMBRE_USO = {"Wall": "Muro", "Slab": "Losa", "Roof": "Cubierta"}

# Lista de elements → categoría, para las listas cuyos elementos no la repiten.
CATEGORIA_DE_LISTA = {
    "walls": "OST_Walls", "doors": "OST_Doors", "windows": "OST_Windows", "floors": "OST_Floors",
    "ceilings": "OST_Ceilings", "roofs": "OST_Roofs", "beams": "OST_StructuralFraming",
    "foundations": "OST_StructuralFoundation", "stairs": "OST_Stairs", "railings": "OST_StairsRailing",
    "rooms": "OST_Rooms", "topography": "OST_Toposolid", "genericForms": "OST_GenericModel",
}

# Colores de las categorías de zona: fijos por orden de aparición, para que repetir dé lo mismo.
PALETA_ZONAS = [
    (0.98, 0.85, 0.55), (0.70, 0.85, 0.95), (0.80, 0.92, 0.75), (0.95, 0.75, 0.75),
    (0.85, 0.78, 0.95), (0.95, 0.88, 0.75), (0.75, 0.90, 0.88), (0.90, 0.90, 0.90),
]


def _clave(nombre: str) -> str:
    return " ".join(nombre.split()).casefold()


@dataclass
class Existentes:
    """Atributos que ya hay en Archicad: tipo → nombre normalizado → cabecera de GetAttributesByType."""
    por_tipo: dict[str, dict[str, dict]] = field(default_factory=dict)
    # Compuestos existentes con sus capas: nombre normalizado → [(material, espesor, tipo)].
    capas_compuesto: dict[str, list[tuple[str, float, str]]] = field(default_factory=dict)

    @classmethod
    def desde_cabeceras(cls, cabeceras: dict[str, list[dict]]) -> "Existentes":
        return cls({t: {_clave(h["name"]): h for h in lista} for t, lista in cabeceras.items()})

    def busca(self, tipo: str, nombre: str | None) -> dict | None:
        if not nombre:
            return None
        return self.por_tipo.get(tipo, {}).get(_clave(nombre))


@dataclass
class CapaCompuesto:
    material: str          # nombre del material de construcción en Archicad
    espesor: float
    tipo: str              # Core | Finish | Other


@dataclass
class Compuesto:
    nombre: str
    uso: str
    capas: list[CapaCompuesto]
    tipos_revit: list[str] = field(default_factory=list)

    @property
    def espesor(self) -> float:
        return sum(c.espesor for c in self.capas)

    def firma(self) -> list[tuple[str, float, str]]:
        return _firma([(c.material, c.espesor, c.tipo) for c in self.capas])


def _firma(capas: list[tuple[str, float, str]] | None) -> list[tuple[str, float, str]] | None:
    """Capas comparables: material sin mayúsculas ni espacios dobles y espesor a 0,1 mm."""
    if capas is None:
        return None
    return [(_clave(m), round(e, 4), t) for m, e, t in capas]


@dataclass
class MaterialNuevo:
    nombre: str
    superficie: str
    relleno: str | None
    revit_unique_id: str


@dataclass
class Textura:
    """Imagen de una apariencia de Revit: archivo del paquete → objeto de la biblioteca incrustada."""
    archivo: str            # ruta en el paquete: textures/<nombre>.<ext>
    ancho: float            # metros
    alto: float
    giro: float = 0.0       # radianes, positivo = horario (como en Revit)

    @property
    def nombre(self) -> str:
        """Nombre del objeto de la biblioteca (sin extensión), que es como lo cita la superficie. Con «RVT_» delante
        para no coincidir con una imagen de la biblioteca de Archicad (los nombres de la biblioteca son únicos)."""
        return PREFIJO_TEXTURA + PurePosixPath(self.archivo).stem

    @property
    def destino(self) -> str:
        return f"{CARPETA_TEXTURAS}/{self.nombre}{PurePosixPath(self.archivo).suffix}"

    def datos(self) -> dict:
        # Archicad guarda este giro en grados, también horario (medido en AC29: con radianes no se veía ningún giro).
        return {"name": self.nombre, "xSize": round(self.ancho, 6), "ySize": round(self.alto, 6),
                "rotationAngle": round(math.degrees(self.giro) % 360, 6)}


@dataclass
class Apariencia:
    """Trama de corte, trama 3D e imagen de un material de Revit que ya se importó antes sin ellas."""
    material: str
    superficie: str
    relleno: str | None
    relleno_superficie: str | None
    textura: Textura | None


@dataclass
class PlanAtributos:
    capas: list[str] = field(default_factory=list)
    superficies: list[dict] = field(default_factory=list)      # datos de CreateSurfaces (sin índices)
    materiales: list[MaterialNuevo] = field(default_factory=list)
    compuestos: list[Compuesto] = field(default_factory=list)  # los que hay que crear
    reutilizados: list[str] = field(default_factory=list)      # compuestos que ya estaban iguales
    categorias_zona: list[dict] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    # Para las fases de elementos: UniqueId de Revit → nombre del atributo en Archicad.
    material_de: dict[str, str] = field(default_factory=dict)
    compuesto_de: dict[str, str] = field(default_factory=dict)
    # Todos los compuestos que el modelo necesita (nuevos y reutilizados), para comprobar.
    compuestos_esperados: list[Compuesto] = field(default_factory=list)
    # Tramas de Revit que no existen en Archicad (datos de CreateFills) y la trama 3D de cada superficie nueva.
    rellenos: list[dict] = field(default_factory=list)
    relleno_superficie: dict[str, str] = field(default_factory=dict)   # nombre normalizado de superficie → trama
    texturas: list[Textura] = field(default_factory=list)              # imágenes de las superficies nuevas
    # Materiales del plugin ya creados: se les pone la trama y la imagen si aún no las tienen.
    completar: list[Apariencia] = field(default_factory=list)
    # Superficies que cambiaron de imagen: nombre con que se quedó la vieja (lo llena completar_apariencia).
    apartadas: list[str] = field(default_factory=list)

    @property
    def hay_cambios(self) -> bool:
        return bool(self.capas or self.superficies or self.materiales or self.compuestos or self.categorias_zona
                    or self.rellenos or self.completar)

    def describir(self) -> dict[str, list[str]]:
        return {
            "Capas": [f"Crear capa \"{n}\"" for n in self.capas],
            "Tramas": [f"Crear trama \"{r['name']}\"" for r in self.rellenos],
            "Texturas": [f"Añadir la imagen \"{PurePosixPath(t.archivo).name}\" a la biblioteca del proyecto"
                         for t in self.texturas],
            "Materiales": [f"Crear material \"{m.nombre}\"" + (f" con relleno \"{_nombre_relleno(m.relleno)}\""
                                                               if m.relleno else "") for m in self.materiales]
                          + [f"Poner a \"{a.material}\" la trama y la imagen de Revit" for a in self.completar],
            "Compuestos": [f"Crear \"{c.nombre}\" ({NOMBRE_USO[c.uso].lower()}, {len(c.capas)} capas, "
                           f"{c.espesor * 1000:.0f} mm)" for c in self.compuestos]
                          + [f"\"{n}\" ya existe igual" for n in self.reutilizados],
            "Categorías de zona": [f"Crear \"{z['name']}\"" for z in self.categorias_zona],
        }


# --- capas -------------------------------------------------------------------------------

def capas_del_modelo(modelo: dict, manifiesto: dict, config: Configuracion) -> tuple[list[str], list[str]]:
    """Capas que usarán los elementos: (nombres, avisos). Sale de los elementos si los hay;
    si no, de los tipos y del conteo por categoría del manifiesto."""
    tipos = {t["uniqueId"]: t for t in modelo.get("types", [])}
    pares: set[tuple[str, str | None]] = set()
    for lista, elementos in (modelo.get("elements") or {}).items():
        if lista == "skipped":
            continue
        for e in elementos:
            categoria = e.get("category") or CATEGORIA_DE_LISTA.get(lista)
            if categoria:
                tipo = tipos.get(e.get("typeUniqueId", ""), {})
                pares.add((categoria, e.get("typeName") or tipo.get("name")))
    for t in modelo.get("types", []):
        pares.add((t["category"], t["name"]))
    for clave, n in (manifiesto.get("counts") or {}).items():
        categoria = clave if clave.startswith("OST_") else CATEGORIA_DE_LISTA.get(clave)
        if categoria and n:
            pares.add((categoria, None))

    capas, avisos = set(), []
    sin_regla = set()
    for categoria, nombre_tipo in pares:
        capa, respaldo = config.capa_para(categoria, nombre_tipo)
        capas.add(capa)
        if respaldo:
            sin_regla.add(categoria)
    if sin_regla:
        avisos.append(f"Sin regla en config/layers.json, van a \"{config.layers['fallbackLayer']}\": "
                      + ", ".join(sorted(sin_regla)))
    return sorted(capas, key=_clave), avisos


# --- materiales --------------------------------------------------------------------------

def _regla_material(config: Configuracion, nombre_revit: str) -> dict | None:
    return next((m for m in config.materials["mappings"] if _clave(m["revitMaterial"]) == _clave(nombre_revit)), None)


# CreateSurfaces deja la reflexión ambiente, difusa y especular a 0 si no se dan: la superficie sale NEGRA en 3D
# sea cual sea su color (Casa Larrea, 15-nov-2026). Valores de una superficie «General» corriente de Archicad.
REFLEXION = {"ambientReflection": 75, "diffuseReflection": 80, "specularReflection": 10}


def _superficie(nombre: str, material: dict) -> dict:
    datos = {"name": nombre, "materialType": "General", "surfaceColor": dict(material["color"]), **REFLEXION}
    if "transparency" in material:
        datos["transparency"] = round(material["transparency"] * 100, 2)
    if "shininess" in material:
        datos["shine"] = round(material["shininess"] * 10000, 2)
    return datos


def planificar_materiales(modelo: dict, config: Configuracion, existentes: Existentes, plan: PlanAtributos) -> None:
    usados = {c.get("materialUniqueId") for t in modelo.get("types", []) for c in t.get("layers", [])}
    # Pilares, vigas y cimentaciones llevan su material estructural sin capas.
    elementos = modelo.get("elements") or {}
    usados |= {e.get("materialUniqueId") for k in ("columns", "beams", "foundations") for e in elementos.get(k, [])}
    prefijo = config.materials.get("namePrefix", "")
    nuevos: dict[str, MaterialNuevo] = {}
    for m in modelo.get("materials", []):
        if m["uniqueId"] not in usados:
            continue
        regla = _regla_material(config, m["name"])
        if regla and existentes.busca("BuildingMaterial", regla["buildingMaterial"]):
            plan.material_de[m["uniqueId"]] = existentes.busca("BuildingMaterial", regla["buildingMaterial"])["name"]
            continue
        if not regla and existentes.busca("BuildingMaterial", m["name"]):
            plan.material_de[m["uniqueId"]] = existentes.busca("BuildingMaterial", m["name"])["name"]
            continue
        if not config.materials["createMissing"]:
            plan.avisos.append(f"El material \"{m['name']}\" no existe en Archicad y config/materials.json no deja crearlo.")
            continue
        nombre = regla["buildingMaterial"] if regla else prefijo + m["name"]
        if existentes.busca("BuildingMaterial", nombre):
            plan.material_de[m["uniqueId"]] = existentes.busca("BuildingMaterial", nombre)["name"]
            if not regla and prefijo:
                _completar(m, existentes.busca("BuildingMaterial", nombre)["name"], prefijo, existentes, plan)
            continue
        plan.material_de[m["uniqueId"]] = nombre
        if _clave(nombre) in nuevos:
            continue
        superficie = (regla or {}).get("surface") or nombre
        relleno = (regla or {}).get("cutFill") or _relleno(m, "cutPattern", "cutForegroundPattern", prefijo, existentes, plan)
        if relleno and relleno != RELLENO_SOLIDO and not existentes.busca("Fill", relleno) \
                and not any(_clave(r["name"]) == _clave(relleno) for r in plan.rellenos):
            plan.avisos.append(f"El relleno \"{relleno}\" de \"{m['name']}\" no existe en Archicad: "
                               "el material usa el relleno por defecto.")
            relleno = None
        if not existentes.busca("Surface", superficie) and not any(_clave(s["name"]) == _clave(superficie) for s in plan.superficies):
            datos = _superficie(superficie, m)
            textura = _textura(m, plan)
            if textura:
                datos["texture"] = textura.datos()
                if all(t.archivo != textura.archivo for t in plan.texturas):
                    plan.texturas.append(textura)
            plan.superficies.append(datos)
            relleno_3d = _relleno(m, "surfacePattern", "surfaceForegroundPattern", prefijo, existentes, plan)
            if relleno_3d:
                plan.relleno_superficie[_clave(superficie)] = relleno_3d
        nuevos[_clave(nombre)] = MaterialNuevo(nombre, superficie, relleno, m["uniqueId"])
    plan.materiales = list(nuevos.values())


def _completar(m: dict, nombre: str, prefijo: str, existentes: Existentes, plan: PlanAtributos) -> None:
    """Material creado por una importación anterior: anota la trama y la imagen que deberían tener."""
    if any(_clave(a.material) == _clave(nombre) for a in plan.completar):
        return
    relleno = _relleno(m, "cutPattern", "cutForegroundPattern", prefijo, existentes, plan)
    relleno_3d = _relleno(m, "surfacePattern", "surfaceForegroundPattern", prefijo, existentes, plan)
    textura = _textura(m, plan)
    if relleno or relleno_3d or textura:
        plan.completar.append(Apariencia(nombre, nombre, relleno, relleno_3d, textura))


def _nombre_relleno(nombre: str) -> str:
    return "sólido" if nombre == RELLENO_SOLIDO else nombre


# --- tramas e imágenes -------------------------------------------------------------------

CARPETA_TEXTURAS = "BIM Bridge/Texturas"
PREFIJO_TEXTURA = "RVT_"
# La trama sólida de Archicad (solo puede haber una): se busca por su tipo, no por su nombre.
RELLENO_SOLIDO = "\0sólido"
# Mapa de bits para las vistas sin vectores: una diagonal suave, el que usan los rayados de Archicad.
BITS_TRAMA = "8040201008040201"


def datos_relleno(nombre: str, trama: dict) -> dict | None:
    """CreateFills de un patrón de Revit. Las familias de líneas son las mismas: ángulo, separación, corrimiento,
    origen y trazos. Modelo: escala con el plano, medidas reales en metros. Dibujo: medidas en el papel, que en
    Archicad son unidades × separación (como «Ladrillo Común»: 1 × 0,0013 m); se dan en mm con separación 0,001."""
    papel = trama["target"] == "drafting"
    k = 1000.0 if papel else 1.0
    lineas = []
    for g in trama["grids"]:
        if g["offset"] <= 0:
            continue
        item = {"direction": round(g["angle"] % (2 * math.pi), 9), "frequency": round(g["offset"] * k, 6),
                "offsetLine": round(g["shift"] * k, 6),
                "offset": {"x": round(g["origin"]["x"] * k, 6), "y": round(g["origin"]["y"] * k, 6)}}
        trazos = [round(t * k, 6) for t in g["segments"]]
        if any(trazos):
            if len(trazos) % 2:
                trazos.append(0.0)
            item["lineLengths"] = trazos
        lineas.append(item)
    if not lineas:
        return None
    escala = 0.001 if papel else 1.0
    return {"name": nombre, "subType": "Vector", "scaleWithPlan": not papel, "useForWalls": True, "useForDraft": True,
            "useForCover": True, "horizontalSpacing": escala, "verticalSpacing": escala, "angle": 0,
            "bitPattern": BITS_TRAMA, "lineItems": lineas}


def _relleno(m: dict, clave: str, clave_nombre: str, prefijo: str, existentes: Existentes, plan: PlanAtributos) -> str | None:
    """Trama de Archicad para el patrón de Revit `clave` del material. Con su geometría se crea igual que en Revit
    («RVT - <nombre>»); sin ella, se usa la de Archicad con el mismo nombre si la hay."""
    trama = m.get(clave)
    if trama:
        if trama["solid"]:
            return RELLENO_SOLIDO
        nombre = prefijo + trama["name"]
        if existentes.busca("Fill", nombre) or any(_clave(r["name"]) == _clave(nombre) for r in plan.rellenos):
            return nombre
        datos = datos_relleno(nombre, trama)
        if datos is None:
            plan.avisos.append(f"El patrón \"{trama['name']}\" de \"{m['name']}\" no tiene líneas: no se crea.")
            return None
        plan.rellenos.append(datos)
        return nombre
    nombre = m.get(clave_nombre)
    if clave == "cutPattern":
        return nombre           # sin geometría: el aviso de que no existe lo da quien la usa
    return nombre if existentes.busca("Fill", nombre) else None


def _textura(m: dict, plan: PlanAtributos) -> Textura | None:
    t = m.get("texture")
    if t:
        return Textura(t["file"], t["width"], t["height"], t.get("rotation", 0.0))
    if m.get("textureName"):
        aviso = (f"La imagen \"{m['textureName']}\" de \"{m['name']}\" no estaba en el equipo de Revit: "
                 "la superficie lleva solo el color.")
        if aviso not in plan.avisos:
            plan.avisos.append(aviso)
    elif m.get("proceduralMap"):
        aviso = (f"El dibujo de \"{m['name']}\" ({m['proceduralMap']}) lo calcula Revit y no es una imagen: "
                 "la superficie lleva solo el color.")
        if aviso not in plan.avisos:
            plan.avisos.append(aviso)
    return None


def _otra_imagen(leida: dict, quiere: Textura) -> bool:
    """¿La superficie de Archicad lleva otra imagen, otro tamaño u otro giro que el paquete?"""
    giro = (leida.get("rotationAngle") or 0) - math.degrees(quiere.giro)
    return (leida.get("name") != quiere.nombre
            or abs((leida.get("xSize") or 0) - quiere.ancho) > 1e-6
            or abs((leida.get("ySize") or 0) - quiere.alto) > 1e-6
            or abs(math.remainder(giro, 360)) > 1e-4)


# --- compuestos --------------------------------------------------------------------------

def _tipo_capa(capa: dict) -> str:
    if capa["isCore"]:
        return "Core"
    return "Finish" if capa["function"] in ("Finish1", "Finish2") else "Other"


def planificar_compuestos(modelo: dict, config: Configuracion, existentes: Existentes, plan: PlanAtributos) -> None:
    prefijo = config.materials.get("namePrefix", "")
    sin_material = prefijo + "Sin material"
    deseados: list[tuple[dict, Compuesto]] = []
    for t in modelo.get("types", []):
        uso = USO_COMPUESTO.get(t["category"])
        if uso is None or t.get("kind") not in ("Basic", "System") or not t.get("layers"):
            continue
        capas = []
        for c in t["layers"]:
            if c["thickness"] <= 0:
                plan.avisos.append(f"\"{t['name']}\": la capa {c['function']} de espesor 0 (membrana) no pasa a Archicad.")
                continue
            material = plan.material_de.get(c.get("materialUniqueId") or "")
            if material is None:
                material = sin_material
                if not existentes.busca("BuildingMaterial", sin_material) and not any(
                        _clave(m.nombre) == _clave(sin_material) for m in plan.materiales):
                    plan.materiales.append(MaterialNuevo(sin_material, sin_material, None, ""))
                    plan.superficies.append({"name": sin_material, "materialType": "General",
                                             "surfaceColor": {"red": 0.8, "green": 0.8, "blue": 0.8}, **REFLEXION})
            capas.append(CapaCompuesto(material, c["thickness"], _tipo_capa(c)))
        if capas:
            deseados.append((t, Compuesto(t["name"], uso, capas, [t["uniqueId"]])))

    # Mismo nombre en dos usos (muro y losa "Genérico 200"): se distingue con el uso.
    por_nombre: dict[str, set[str]] = {}
    for _t, comp in deseados:
        por_nombre.setdefault(_clave(comp.nombre), set()).add(comp.uso)
    unicos: dict[str, Compuesto] = {}
    for t, comp in deseados:
        if len(por_nombre[_clave(comp.nombre)]) > 1:
            comp.nombre = f"{comp.nombre} ({NOMBRE_USO[comp.uso]})"
        previo = unicos.get(_clave(comp.nombre))
        if previo and previo.firma() == comp.firma():
            previo.tipos_revit.append(t["uniqueId"])
            plan.compuesto_de[t["uniqueId"]] = previo.nombre
            continue
        if previo:
            comp.nombre = f"{comp.nombre} · {t['uniqueId'][-8:]}"
        unicos[_clave(comp.nombre)] = comp
        plan.compuesto_de[t["uniqueId"]] = comp.nombre

    for comp in unicos.values():
        existente = existentes.busca("Composite", comp.nombre)
        if existente is not None:
            if _firma(existentes.capas_compuesto.get(_clave(comp.nombre))) == comp.firma():
                plan.reutilizados.append(existente["name"])
                plan.compuestos_esperados.append(comp)
                continue
            # Un compuesto del usuario con el mismo nombre y otras capas no se toca.
            original = comp.nombre
            comp.nombre = prefijo + comp.nombre if prefijo and not comp.nombre.startswith(prefijo) else comp.nombre + " (Revit)"
            for uid in comp.tipos_revit:
                plan.compuesto_de[uid] = comp.nombre
            plan.avisos.append(f"Ya hay un compuesto \"{original}\" con otras capas; el de Revit se llama \"{comp.nombre}\".")
            if existentes.busca("Composite", comp.nombre) and _firma(existentes.capas_compuesto.get(_clave(comp.nombre))) == comp.firma():
                plan.reutilizados.append(comp.nombre)
                plan.compuestos_esperados.append(comp)
                continue
        plan.compuestos.append(comp)
        plan.compuestos_esperados.append(comp)


SUFIJO_INVERTIDO = " (invertido)"


def compuesto_invertido(plan: PlanAtributos, existentes: Existentes, nombre: str) -> str | None:
    """Copia de un compuesto del modelo con las capas en el orden contrario, para los muros curvos que Archicad
    dibuja desde la otra cara. La añade al plan (o la reutiliza si ya está igual) y devuelve su nombre."""
    original = next((c for c in plan.compuestos_esperados if _clave(c.nombre) == _clave(nombre)), None)
    if original is None:
        return None
    nuevo = Compuesto(original.nombre + SUFIJO_INVERTIDO, original.uso, list(reversed(original.capas)),
                      list(original.tipos_revit))
    if any(_clave(c.nombre) == _clave(nuevo.nombre) for c in plan.compuestos_esperados):
        return nuevo.nombre
    plan.compuestos_esperados.append(nuevo)
    if existentes.busca("Composite", nuevo.nombre) is not None:
        if _firma(existentes.capas_compuesto.get(_clave(nuevo.nombre))) == nuevo.firma():
            plan.reutilizados.append(nuevo.nombre)
            return nuevo.nombre
        plan.compuestos_esperados.remove(nuevo)
        plan.avisos.append(f"Ya hay un compuesto \"{nuevo.nombre}\" con otras capas: no se toca.")
        return None
    plan.compuestos.append(nuevo)
    return nuevo.nombre


# --- categorías de zona ------------------------------------------------------------------

def planificar_zonas(modelo: dict, existentes: Existentes, plan: PlanAtributos) -> None:
    vistos: list[str] = []
    for habitacion in (modelo.get("elements") or {}).get("rooms", []):
        nombre = (habitacion.get("department") or habitacion.get("occupancy") or "").strip()
        if nombre and _clave(nombre) not in map(_clave, vistos):
            vistos.append(nombre)
    for i, nombre in enumerate(vistos):
        if existentes.busca("ZoneCategory", nombre):
            continue
        r, g, b = PALETA_ZONAS[i % len(PALETA_ZONAS)]
        plan.categorias_zona.append({"name": nombre, "categoryCode": nombre[:8].upper(),
                                     "color": {"red": r, "green": g, "blue": b}})


def planificar(modelo: dict, manifiesto: dict, config: Configuracion, existentes: Existentes) -> PlanAtributos:
    plan = PlanAtributos()
    capas, avisos = capas_del_modelo(modelo, manifiesto, config)
    plan.capas = [c for c in capas if not existentes.busca("Layer", c)]
    plan.avisos += avisos
    planificar_materiales(modelo, config, existentes, plan)
    planificar_compuestos(modelo, config, existentes, plan)
    planificar_zonas(modelo, existentes, plan)
    for t in modelo.get("types", []):
        if t["category"] == "OST_Walls" and t.get("kind") in ("Stacked", "Curtain"):
            plan.avisos.append(f"\"{t['name']}\" es un muro {'apilado' if t['kind'] == 'Stacked' else 'cortina'}: "
                               "no lleva compuesto propio; llega con los muros.")
    return plan


# --- comprobación ------------------------------------------------------------------------

def comprobar_compuestos(plan: PlanAtributos, leidos: dict[str, list[tuple[str, float, str]]]) -> list[str]:
    """Criterio de aceptación: cada compuesto tiene las capas y el espesor de Revit.
    `leidos`: nombre normalizado → [(material, espesor, tipo)] tal como está en Archicad."""
    fallos = []
    for comp in plan.compuestos_esperados:
        capas = leidos.get(_clave(comp.nombre))
        if capas is None:
            fallos.append(f"Falta el compuesto \"{comp.nombre}\".")
            continue
        if len(capas) != len(comp.capas):
            fallos.append(f"\"{comp.nombre}\" tiene {len(capas)} capas y en Revit {len(comp.capas)}.")
            continue
        total = sum(c[1] for c in capas)
        if abs(total - comp.espesor) > TOLERANCIA_ESPESOR:
            fallos.append(f"\"{comp.nombre}\" mide {total * 1000:.1f} mm y en Revit {comp.espesor * 1000:.1f} mm.")
        for i, (leida, esperada) in enumerate(zip(capas, comp.capas), 1):
            if abs(leida[1] - esperada.espesor) > TOLERANCIA_ESPESOR or _clave(leida[0]) != _clave(esperada.material):
                fallos.append(f"\"{comp.nombre}\", capa {i}: {leida[0]} {leida[1] * 1000:.1f} mm, "
                              f"en Revit {esperada.material} {esperada.espesor * 1000:.1f} mm.")
    return fallos


# --- Archicad ----------------------------------------------------------------------------

def _id(guid: str) -> dict:
    return {"attributeId": {"guid": guid}}


def leer_cabeceras(c, tipos=TIPOS_ATRIBUTO) -> dict[str, list[dict]]:
    return {t: c.tapir("GetAttributesByType", {"attributeType": t})["attributes"] for t in tipos}


def leer_capas_compuestos(c, cabeceras: dict[str, list[dict]], nombres: list[str]) -> dict[str, list[tuple[str, float, str]]]:
    """Capas de los compuestos de Archicad con esos nombres: nombre normalizado → [(material, espesor, tipo)]."""
    por_nombre = {_clave(h["name"]): h for h in cabeceras.get("Composite", [])}
    buscados = [por_nombre[_clave(n)] for n in nombres if _clave(n) in por_nombre]
    if not buscados:
        return {}
    material = {h["attributeId"]["guid"].upper(): h["name"] for h in cabeceras.get("BuildingMaterial", [])}
    respuesta = c.tapir("GetComposites", {"attributeIds": [_id(h["attributeId"]["guid"]) for h in buscados],
                                          "fields": ["skins"]})
    leidos = {}
    for comp in respuesta["composites"]:
        if "error" in comp:
            continue
        leidos[_clave(comp["name"])] = [
            (material.get(((s.get("buildingMaterialId") or {}).get("attributeId") or {}).get("guid", "").upper(), "?"),
             s["thickness"], s["type"])
            for s in comp.get("skins", [])]
    return leidos


def _errores(respuesta: dict, nombres: list[str]) -> list[str]:
    return [f"\"{n}\": {r['error'].get('message', 'error')}" for n, r in zip(nombres, respuesta.get("attributeIds", []))
            if isinstance(r, dict) and "error" in r]


def reparar_superficies(c, prefijo: str) -> list[str]:
    """Superficies creadas por importaciones anteriores sin reflexión (salían negras): se rehacen con su color.
    Devuelve sus nombres. Solo toca las del plugin (empiezan por el prefijo de config/materials.json)."""
    if not prefijo:
        return []
    propias = [h for h in c.tapir("GetAttributesByType", {"attributeType": "Surface"})["attributes"]
               if h["name"].startswith(prefijo)]
    if not propias:
        return []
    leidas = c.tapir("GetSurfaces", {"attributeIds": [{"attributeId": h["attributeId"]} for h in propias]})["surfaces"]
    negras = [s for s in leidas if isinstance(s, dict) and "error" not in s
              and not s.get("ambientReflection") and not s.get("diffuseReflection") and (s.get("transparency") or 0) < 100]
    if not negras:
        return []
    datos = [_reescribir(s) | {"surfaceColor": s.get("surfaceColor") or {"red": 0.8, "green": 0.8, "blue": 0.8},
                                **REFLEXION} for s in negras]
    c.tapir("CreateSurfaces", {"surfaceDataArray": datos, "overwriteExisting": True})
    return [s["name"] for s in negras]


def _reescribir(leido: dict) -> dict:
    """Lo leído de un atributo, listo para sobrescribirlo sin perder nada: CreateX con overwriteExisting deja a
    cero lo que no se da (las superficies salían negras)."""
    return {k: v for k, v in leido.items() if k != "index"}


def _guid_rellenos(c) -> dict[str, dict]:
    """Tramas por nombre normalizado, y la sólida bajo RELLENO_SOLIDO."""
    cab = c.tapir("GetAttributesByType", {"attributeType": "Fill"})["attributes"]
    por_nombre = {_clave(h["name"]): h for h in cab}
    if cab:
        tipos = c.tapir("GetFills", {"attributeIds": [{"attributeId": h["attributeId"]} for h in cab],
                                     "fields": ["subType"]})["fills"]
        solida = next((f for f in tipos if isinstance(f, dict) and f.get("subType") == "Solid"), None)
        if solida:
            por_nombre[RELLENO_SOLIDO] = {"attributeId": solida["attributeId"], "index": solida["index"],
                                          "name": solida["name"]}
    return por_nombre


def _clave_relleno(nombre: str) -> str:
    return nombre if nombre == RELLENO_SOLIDO else _clave(nombre)


def _anadir_texturas(c, texturas: list[Textura], carpeta: Path | None) -> tuple[list[Textura], list[str]]:
    """Copia las imágenes del paquete en la biblioteca incrustada del proyecto. Devuelve las añadidas y los errores."""
    if not texturas:
        return [], []
    errores, archivos, listas = [], [], []
    for t in texturas:
        origen = (carpeta / t.archivo) if carpeta else None
        if origen is None or not origen.is_file():
            errores.append(f"Falta la imagen \"{t.archivo}\" en el paquete: la superficie lleva solo el color.")
            continue
        archivos.append({"inputPath": str(origen.resolve()), "outputPath": t.destino, "type": "Pict"})
        listas.append(t)
    if not archivos:
        return [], errores
    r = c.tapir("AddFilesToEmbeddedLibrary", {"files": archivos, "overwriteExisting": True})
    hechas = []
    for t, resultado in zip(listas, r.get("executionResults", [])):
        if resultado.get("success", True):
            hechas.append(t)
        else:
            errores.append(f"La imagen \"{t.archivo}\" no entró en la biblioteca: "
                           f"{(resultado.get('error') or {}).get('message', 'error')}")
    if hechas:
        c.tapir("ReloadLibraries")
    return hechas, errores


def aplicar(c, plan: PlanAtributos, carpeta: Path | None = None) -> list[str]:
    """Crea lo que falta, en orden de dependencias. `carpeta`: donde están las imágenes del paquete.
    Devuelve los errores por atributo."""
    errores: list[str] = []
    if plan.capas:
        r = c.tapir("CreateLayers", {"layerDataArray": [{"name": n} for n in plan.capas]})
        errores += _errores(r, plan.capas)
    if plan.rellenos:
        r = c.tapir("CreateFills", {"fillDataArray": plan.rellenos})
        errores += _errores(r, [d["name"] for d in plan.rellenos])
    relleno = _guid_rellenos(c) if (plan.rellenos or plan.relleno_superficie
                                    or any(m.relleno for m in plan.materiales)) else {}
    if plan.superficies:
        hechas, fallos = _anadir_texturas(c, plan.texturas, carpeta)
        errores += fallos
        con_imagen = {t.nombre for t in hechas}
        datos = []
        for sup in plan.superficies:
            d = dict(sup)
            if "texture" in d and d["texture"]["name"] not in con_imagen:
                del d["texture"]
            trama = plan.relleno_superficie.get(_clave(d["name"]))
            if trama and _clave_relleno(trama) in relleno:
                d["fillId"] = {"attributeId": relleno[_clave_relleno(trama)]["attributeId"]}
            datos.append(d)
        r = c.tapir("CreateSurfaces", {"surfaceDataArray": datos})
        errores += _errores(r, [s["name"] for s in plan.superficies])

    if plan.materiales:
        cab = leer_cabeceras(c, ("Surface",))
        superficie = {_clave(h["name"]): int(h["index"]) for h in cab["Surface"]}
        datos = []
        for m in plan.materiales:
            d = {"name": m.nombre}
            if _clave(m.superficie) in superficie:
                d["cutSurfaceIndex"] = superficie[_clave(m.superficie)]
            if m.relleno and _clave_relleno(m.relleno) in relleno:
                d["cutFillIndex"] = int(relleno[_clave_relleno(m.relleno)]["index"])
            datos.append(d)
        r = c.tapir("CreateBuildingMaterials", {"buildingMaterialDataArray": datos})
        errores += _errores(r, [m.nombre for m in plan.materiales])

    if plan.compuestos:
        cab = leer_cabeceras(c, ("BuildingMaterial", "Line"))
        material = {_clave(h["name"]): h["attributeId"]["guid"] for h in cab["BuildingMaterial"]}
        linea = min(cab["Line"], key=lambda h: h["index"])["attributeId"]["guid"]
        datos, nombres = [], []
        for comp in plan.compuestos:
            faltan = [cap.material for cap in comp.capas if _clave(cap.material) not in material]
            if faltan:
                errores.append(f"\"{comp.nombre}\": falta el material {', '.join(sorted(set(faltan)))}.")
                continue
            datos.append({
                "name": comp.nombre,
                "useWith": [comp.uso],
                "skins": [{"type": cap.tipo, "buildingMaterialId": _id(material[_clave(cap.material)]),
                           "framePen": 1, "thickness": round(cap.espesor, 6)} for cap in comp.capas],
                "separators": [{"lineTypeId": _id(linea), "linePen": 1} for _ in range(len(comp.capas) + 1)],
            })
            nombres.append(comp.nombre)
        if datos:
            r = c.tapir("CreateComposites", {"compositeDataArray": datos})
            errores += _errores(r, nombres)

    if plan.categorias_zona:
        r = c.tapir("CreateZoneCategories", {"zoneCategoryDataArray": plan.categorias_zona})
        errores += _errores(r, [z["name"] for z in plan.categorias_zona])
    return errores


def _cambios_apariencia(c, plan: PlanAtributos):
    """Qué superficies y materiales de plan.completar no tienen aún la trama o la imagen del paquete (solo lee)."""
    relleno = _guid_rellenos(c)
    cab = leer_cabeceras(c, ("Surface", "BuildingMaterial"))
    sup_por_nombre = {_clave(h["name"]): h for h in cab["Surface"]}
    mat_por_nombre = {_clave(h["name"]): h for h in cab["BuildingMaterial"]}

    def trama(nombre):
        return relleno.get(_clave_relleno(nombre)) if nombre else None

    superficies = []   # (apariencia, leída, guid de la trama 3D o None, poner imagen)
    buscadas = [a for a in plan.completar if (a.relleno_superficie or a.textura) and _clave(a.superficie) in sup_por_nombre]
    if buscadas:
        r = c.tapir("GetSurfaces", {"attributeIds": [{"attributeId": sup_por_nombre[_clave(a.superficie)]["attributeId"]}
                                                     for a in buscadas]})["surfaces"]
        leidas = {_clave(x["name"]): x for x in r if isinstance(x, dict) and "error" not in x}
        for a in buscadas:
            s = leidas.get(_clave(a.superficie))
            if s is None:
                continue
            actual = ((s.get("fillId") or {}).get("attributeId") or {}).get("guid", "").upper() or None
            h = trama(a.relleno_superficie)
            quiere = h["attributeId"]["guid"].upper() if h else None
            tex = s.get("texture") or {}
            imagen = a.textura is not None and _otra_imagen(tex, a.textura)
            quiere = quiere if quiere and quiere != actual else None
            if quiere or imagen:
                superficies.append((a, s, quiere, imagen))
    materiales = []    # (leído, índice de la trama de corte)
    buscados = [a for a in plan.completar if trama(a.relleno) and _clave(a.material) in mat_por_nombre]
    if buscados:
        r = c.tapir("GetBuildingMaterials", {"attributeIds": [
            {"attributeId": mat_por_nombre[_clave(a.material)]["attributeId"]} for a in buscados]})["buildingMaterials"]
        leidos = {_clave(m["name"]): m for m in r if isinstance(m, dict) and "error" not in m}
        for a in buscados:
            m = leidos.get(_clave(a.material))
            indice = int(trama(a.relleno)["index"])
            if m is not None and m.get("cutFillIndex") != indice:
                materiales.append((m, indice))
    return superficies, materiales


def filtrar_completar(c, plan: PlanAtributos) -> None:
    """Deja en plan.completar solo los materiales a los que de verdad les falta algo (para la vista previa).
    Las tramas que se van a crear aún no existen: esos materiales se quedan."""
    if not plan.completar:
        return
    por_crear = {_clave(r["name"]) for r in plan.rellenos}
    superficies, materiales = _cambios_apariencia(c, plan)
    faltan = {_clave(a.material) for a, *_ in superficies} | {_clave(m["name"]) for m, _ in materiales}
    plan.completar = [a for a in plan.completar
                      if _clave(a.material) in faltan
                      or any(n and _clave(n) in por_crear for n in (a.relleno, a.relleno_superficie))]


SUFIJO_ANTERIOR = " (imagen anterior)"


def _apartar(c, leidas: list[dict]) -> tuple[dict[str, str], list[str]]:
    """Archicad no cambia la imagen de una superficie que ya tiene otra: al sobrescribirla conserva el archivo viejo
    (Tapir 1.7.1 modifica el atributo leído, con su ubicación de imagen dentro). La superficie vieja se queda con otro
    nombre, por si alguien la usó a mano, y la nueva se crea con el nombre de siempre.
    Devuelve ({clave del nombre: nombre con que se quedó}, errores)."""
    if not leidas:
        return {}, []
    ocupados = {_clave(h["name"]) for h in leer_cabeceras(c, ("Surface",))["Surface"]}
    datos = []
    for s in leidas:
        nombre, i = s["name"] + SUFIJO_ANTERIOR, 2
        while _clave(nombre) in ocupados:
            nombre, i = f"{s['name']}{SUFIJO_ANTERIOR[:-1]} {i})", i + 1
        ocupados.add(_clave(nombre))
        datos.append(_reescribir(s) | {"name": nombre})
    r = c.tapir("CreateSurfaces", {"surfaceDataArray": datos, "overwriteExisting": True})
    errores = _errores(r, [s["name"] for s in leidas])
    quedan = {_clave(h["name"]) for h in leer_cabeceras(c, ("Surface",))["Surface"]}
    return {_clave(s["name"]): d["name"] for s, d in zip(leidas, datos) if _clave(s["name"]) not in quedan}, errores


def _pasar_materiales(c, cambio: dict[int, int]) -> list[str]:
    """Los materiales de construcción que usaban la superficie apartada pasan a la nueva (índice viejo → nuevo)."""
    if not cambio:
        return []
    ids = [{"attributeId": h["attributeId"]} for h in leer_cabeceras(c, ("BuildingMaterial",))["BuildingMaterial"]]
    leidos = c.tapir("GetBuildingMaterials", {"attributeIds": ids})["buildingMaterials"]
    datos = [_reescribir(m) | {"cutSurfaceIndex": cambio[m["cutSurfaceIndex"]]} for m in leidos
             if isinstance(m, dict) and "error" not in m and m.get("cutSurfaceIndex") in cambio]
    if not datos:
        return []
    r = c.tapir("CreateBuildingMaterials", {"buildingMaterialDataArray": datos, "overwriteExisting": True})
    return _errores(r, [d["name"] for d in datos])


def completar_apariencia(c, plan: PlanAtributos, carpeta: Path | None = None) -> tuple[list[str], list[str]]:
    """Materiales del plugin de importaciones anteriores: les pone la trama de corte, la trama 3D y la imagen que
    trae el paquete si aún no las tienen. Lo demás de cada atributo se relee y se conserva.
    Devuelve (nombres actualizados, errores)."""
    if not plan.completar:
        return [], []
    superficies, materiales = _cambios_apariencia(c, plan)
    actualizados, errores = [], []
    hechas, fallos = _anadir_texturas(c, list({a.textura.archivo: a.textura for a, _s, _q, img in superficies
                                               if img}.values()), carpeta)
    errores += fallos
    con_imagen = {t.nombre for t in hechas}
    apartadas, fallos = _apartar(c, [s for a, s, _q, imagen in superficies if imagen and a.textura.nombre in con_imagen
                                     and (s.get("texture") or {}).get("name") not in (None, "", a.textura.nombre)])
    errores += fallos
    datos, nuevas, cambio = [], [], {}
    for a, s, quiere, imagen in superficies:
        d = _reescribir(s)
        hay = False
        if quiere:
            d["fillId"] = {"attributeId": {"guid": quiere}}
            hay = True
        if imagen and a.textura.nombre in con_imagen:
            d["texture"] = {**(s.get("texture") or {}), **a.textura.datos()}
            hay = True
        if _clave(s["name"]) in apartadas:
            nuevas.append((s, {k: v for k, v in d.items() if k != "attributeId"}))
        elif hay:
            datos.append(d)
    if nuevas:
        r = c.tapir("CreateSurfaces", {"surfaceDataArray": [d for _s, d in nuevas]})
        errores += _errores(r, [d["name"] for _s, d in nuevas])
        indices = {_clave(h["name"]): int(h["index"]) for h in leer_cabeceras(c, ("Surface",))["Surface"]}
        fallidas = [s for s, _d in nuevas if _clave(s["name"]) not in indices]
        if fallidas:            # sin la nueva, la vieja recupera su nombre: la próxima importación vuelve a intentarlo
            c.tapir("CreateSurfaces", {"surfaceDataArray": [_reescribir(s) for s in fallidas], "overwriteExisting": True})
        cambio = {int(s["index"]): indices[_clave(s["name"])] for s, _d in nuevas if s not in fallidas}
        errores += _pasar_materiales(c, cambio)
        actualizados += [s["name"] for s, _d in nuevas if s not in fallidas]
        plan.apartadas = [apartadas[_clave(s["name"])] for s, _d in nuevas if s not in fallidas]
    if datos:
        r = c.tapir("CreateSurfaces", {"surfaceDataArray": datos, "overwriteExisting": True})
        errores += _errores(r, [d["name"] for d in datos])
        actualizados += [d["name"] for d in datos]
    datos = [_reescribir(m) | {"cutFillIndex": indice}
             | ({"cutSurfaceIndex": cambio[m["cutSurfaceIndex"]]} if m.get("cutSurfaceIndex") in cambio else {})
             for m, indice in materiales]
    if datos:
        r = c.tapir("CreateBuildingMaterials", {"buildingMaterialDataArray": datos, "overwriteExisting": True})
        errores += _errores(r, [d["name"] for d in datos])
        actualizados += [d["name"] for d in datos if d["name"] not in actualizados]
    return actualizados, errores


def comprobar(c, plan: PlanAtributos, capas: list[str]) -> list[str]:
    """Relee Archicad: todas las capas existen y cada compuesto tiene las capas de Revit."""
    cab = leer_cabeceras(c, ("Layer", "BuildingMaterial", "Composite", "ZoneCategory"))
    existentes = Existentes.desde_cabeceras(cab)
    fallos = [f"Falta la capa \"{n}\"." for n in capas if not existentes.busca("Layer", n)]
    fallos += [f"Falta el material \"{m}\"." for m in sorted(set(plan.material_de.values()))
               if not existentes.busca("BuildingMaterial", m)]
    fallos += [f"Falta la categoría de zona \"{z['name']}\"." for z in plan.categorias_zona
               if not existentes.busca("ZoneCategory", z["name"])]
    leidos = leer_capas_compuestos(c, cab, [comp.nombre for comp in plan.compuestos_esperados])
    return fallos + comprobar_compuestos(plan, leidos)
