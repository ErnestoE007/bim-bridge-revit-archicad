"""Muros y formas de un Archicad simulado, con la regla medida en la prueba P4:
con la línea de referencia en «Outside», el cuerpo queda a la izquierda del sentido inicio→fin
y la primera capa del compuesto es la que toca la línea de referencia.

Puertas, ventanas y huecos con la regla medida en la prueba P7: `centerOffset` desde el inicio del muro sobre
su línea (arco en curvos); con `oSide` falso la hoja abre a la derecha de inicio→fin; la bisagra queda en el
lado del fin si `oSide` y `reflected` son distintos; sin `sillHeight` el alféizar queda en 0,10.

Losas y cubiertas con la regla medida en la prueba P8: `level` es la cota absoluta del plano de referencia; los
aleros se cortan perpendiculares al faldón con la cara superior sobre el contorno; un arco que cierra el bucle
tiene que acabar en el índice del punto de cierre (n), no en el 0.

Columnas y vigas con la regla medida en P9/P9b: z absoluta al crear; la columna inclinada se corta en horizontal
con la sección perpendicular al eje y su cabeza se va en planta hacia slantDirectionAngle + π/2; la viga se
ancla por `anchorPoint` y una viga con pendiente gira alrededor de su inicio."""
import copy
import math
import re
import uuid
from pathlib import Path

from bimbridge_ac.muros import linea_desde_archicad
from simulador_navegador import SimuladorNavegador


def leer_varillas(texto, cuerpos):
    """GlobalId → puntos (en coordenadas del proyecto) de cada IfcReinforcingBar. Los cuerpos que no están en `cuerpos`
    se quedan sin geometría, como hace Archicad con lo que su traductor no entiende."""
    datos = {n: (tipo, args) for n, tipo, args in re.findall(r"^#(\d+)=(\w+)\((.*)\);$", texto, re.MULTILINE)}

    def refs(n):
        return re.findall(r"#(\d+)", datos[n][1])

    def cota(lugar):
        padre, ejes = (refs(lugar) + [None])[:2] if len(refs(lugar)) > 1 else (None, refs(lugar)[0])
        punto = datos[refs(ejes)[0]][1].strip("()").split(",")
        return float(punto[2]) + (cota(padre) if padre else 0.0)

    def puntos(n):
        tipo, args = datos[n]
        if tipo == "IFCCARTESIANPOINT":
            return [tuple(float(x) for x in args.strip("()").split(","))]
        return [p for r in refs(n) for p in puntos(r)]

    salida = {}
    for tipo, args in datos.values():
        if tipo != "IFCREINFORCINGBAR":
            continue
        lugar, producto = re.search(r"#(\d+),#(\d+),'[^']*',\$,", args).groups()
        solidos = [r for r in refs(refs(producto)[0]) if datos[r][0] in ("IFCSWEPTDISKSOLID", "IFCFACETEDBREP")]
        z0, vertices = cota(lugar), []
        for s in solidos:
            if datos[s][0] not in cuerpos:
                continue
            radio = float(datos[s][1].split(",")[1]) if datos[s][0] == "IFCSWEPTDISKSOLID" else 0.0
            linea = puntos(s)
            for a, b in zip(linea, linea[1:]) if radio else ():
                largo = sum((q - p) ** 2 for p, q in zip(a, b)) ** 0.5
                ancho = [radio * max(0.0, 1 - ((q - p) / largo) ** 2) ** 0.5 for p, q in zip(a, b)]
                vertices += [tuple(c + signo * w for c, w in zip(p, ancho)) for p in (a, b) for signo in (-1, 1)]
            vertices += [] if radio else linea
        salida[args[1:23]] = [(x, y, z + z0) for x, y, z in vertices]
    return salida


class SimuladorMuros:
    def __init__(self, pisos, capas_de_compuesto, favoritos=None):
        self.pisos = pisos                          # () -> lista de GetStories
        self.capas_de_compuesto = capas_de_compuesto  # guid -> [espesor, …]
        self.favoritos = favoritos or {}            # nombre -> espesor
        self.muros = {}
        self.formas = {}
        self.invertir_lado = False                  # para probar que la comprobación lo detecta
        self.alargar = 0.0                          # metros de más al final de cada muro recto creado
        self.aberturas = {}                         # puertas, ventanas y huecos
        self.losas = {}
        self.cubiertas = {}
        self.columnas = {}
        self.vigas = {}
        self.escaleras = {}
        self.zonas = {}
        self.objetos = {}
        self.mallas = {}
        # Propiedades y clasificaciones (P15): grupos, definiciones propias, valores como texto y sistemas.
        self.grupos_prop = {}                       # guid -> nombre
        self.props = {}                             # guid -> {nombre, grupo, tipo, disponibilidad}
        self.valores_prop = {}                      # (guid elemento, guid propiedad) -> texto
        self.sistemas = {"5E5A8B21-0000-4000-8000-0000000000AC": {"name": "Clasificación de Archicad", "items": [
            {"guid": "5E5A8B21-0000-4000-8000-000000000001", "id": "Muro", "name": "Muro", "children": []},
            {"guid": "5E5A8B21-0000-4000-8000-000000000002", "id": "Losa", "name": "Losa", "children": []}]}}
        self.clasificaciones = {}                   # (guid elemento, guid sistema) -> guid ítem
        self.desfase_malla = 0.0                    # metros que se desvía cada cota releída (para probar la comprobación)
        # Biblioteca: origen del objeto en fracciones de (A, B) y parámetros que el objeto no deja cambiar (P12).
        self.biblioteca = {
            "Silla 01": {"A": 0.8, "B": 0.8, "ZZYZX": 0.75, "origen": (-0.5, -0.5), "fijos": ()},
            "Sofá 01": {"A": 1.6, "B": 0.8, "ZZYZX": 0.6, "origen": (0.0, -1.0), "fijos": ()},
            "Cama 01": {"A": 1.6, "B": 1.2, "ZZYZX": 0.66, "origen": (0.0, 0.0), "fijos": ()},
            "Mesa Comedor Rectangular": {"A": 2.6, "B": 1.8, "ZZYZX": 0.85, "origen": (-0.5, -0.5), "fijos": ("B", "ZZYZX")},
            "CompleteToiletMacro": None,   # macro: aparece en la lista pero no se puede colocar
        }
        self.navegador = SimuladorNavegador(pisos)
        self.varillas: dict[str, dict] = {}      # lo fusionado desde un IFC
        self.fusiones: list[str] = []            # el texto de cada IFC fusionado
        self.traductor_ifc = ("IFCSWEPTDISKSOLID", "IFCFACETEDBREP")   # los cuerpos que este Archicad sabe leer
        self.favoritos_aberturas = {"Door": ["Puerta Genérica", "Puerta Interior"],
                                    "Window": ["Ventana Genérica", "Ventana Corredera"],
                                    "Zone": ["Zona Genérica", "Zona - Oficina"]}

    def atiende(self, comando, p):
        respuesta = self.navegador.atiende(comando, p)
        if respuesta is not None:
            return respuesta
        metodo = getattr(self, "_" + comando, None)
        return None if metodo is None else metodo(p or {})

    # --- creación y cambios -------------------------------------------------------------------
    def _GetProjectInfo(self, _p):
        return {"isUntitled": False, "isTeamwork": False, "projectName": "Caso Patron",
                "projectPath": "E:/BIM Bridge/Caso Patron.pln", "projectLocation": "E:/BIM Bridge/Caso Patron.pln"}

    def _SaveProject(self, _p):
        self.guardados = getattr(self, "guardados", 0) + 1
        return {"success": True}

    def _GetFavoritesByType(self, p):
        if p["elementType"] == "Wall":
            return {"favorites": list(self.favoritos)}
        return {"favorites": list(self.favoritos_aberturas.get(p["elementType"], []))}

    def _GetAllElements(self, _p):
        todos = [self.muros, self.formas, self.aberturas, self.losas, self.cubiertas, self.columnas, self.vigas,
                 self.escaleras, self.zonas, self.objetos, self.mallas, self.varillas]
        return {"elements": [{"elementId": {"guid": g}} for d in todos for g in d]}

    def _GetElementsByType(self, p):
        if p["elementType"] in ("Door", "Window", "Opening"):
            return {"elements": [{"elementId": {"guid": g}} for g, a in self.aberturas.items() if a["tipo"] == p["elementType"]]}
        fuente = {"Wall": self.muros, "Morph": self.formas, "Slab": self.losas, "Roof": self.cubiertas,
                  "Column": self.columnas, "Beam": self.vigas, "Stair": self.escaleras,
                  "Zone": self.zonas, "Object": self.objetos,
                  "Mesh": self.mallas}.get(p["elementType"], {})
        return {"elements": [{"elementId": {"guid": g}} for g in fuente]}

    def _crear_aberturas(self, tipo, lista, clave_dueño):
        salida = []
        for d in lista:
            dueño = d[clave_dueño]["guid"]
            if dueño not in self.muros:
                salida.append({"error": {"code": 1, "message": "El muro no existe."}})
                continue
            guid = str(uuid.uuid4()).upper()
            a = {"tipo": tipo, "muro": dueño, "capa": 1, **{k: v for k, v in d.items() if k != clave_dueño}}
            if tipo != "Opening":
                a.setdefault("sillHeight", 0.10)
                a.setdefault("oSide", False)
                a.setdefault("reflected", False)
                a.setdefault("width", 0.9)
                a.setdefault("height", 2.1)
            self.aberturas[guid] = a
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _CreateDoors(self, p):
        return self._crear_aberturas("Door", p["doorsData"], "ownerWallId")

    def _CreateWindows(self, p):
        return self._crear_aberturas("Window", p["windowsData"], "ownerWallId")

    def _CreateOpenings(self, p):
        return self._crear_aberturas("Opening", p["openingsData"], "ownerElementId")

    def en_planta(self, guid):
        """Puerta o ventana en coordenadas del proyecto: (centro, hacia dónde abre, hacia dónde queda la bisagra)."""
        a = self.aberturas[guid]
        m = self.muros[a["muro"]]
        linea = linea_desde_archicad((m["beg"]["x"], m["beg"]["y"]), (m["end"]["x"], m["end"]["y"]), m["angulo"])
        if not linea.es_arco:
            dx, dy = linea.end[0] - linea.beg[0], linea.end[1] - linea.beg[1]
            largo = math.hypot(dx, dy)
            t = (dx / largo, dy / largo)
            centro = (linea.beg[0] + t[0] * a["centerOffset"], linea.beg[1] + t[1] * a["centerOffset"])
        else:
            c = linea.centro
            signo = 1.0 if linea.angulo > 0 else -1.0
            ang = math.atan2(linea.beg[1] - c[1], linea.beg[0] - c[0]) + signo * a["centerOffset"] / linea.radio
            centro = (c[0] + linea.radio * math.cos(ang), c[1] + linea.radio * math.sin(ang))
            t = (-math.sin(ang) * signo, math.cos(ang) * signo)
        derecha = (t[1], -t[0])
        abre = derecha if not a["oSide"] else (-derecha[0], -derecha[1])
        bisagra = t if a["oSide"] != a["reflected"] else (-t[0], -t[1])
        return centro, abre, bisagra

    def _estructura(self, muro, datos):
        if "favoriteName" in datos:
            muro["capas"] = [self.favoritos[datos["favoriteName"]]]
        if datos.get("structureType") == "Composite":
            muro["capas"] = list(self.capas_de_compuesto(datos["compositeId"]["guid"]))
        elif datos.get("structureType") == "Basic":
            muro["capas"] = [datos["thickness"]]

    def _CreateWalls(self, p):
        salida = []
        for d in p["wallsData"]:
            assert d["referenceLineLocation"] == "Outside" and d["offset"] == 0.0
            guid = str(uuid.uuid4()).upper()
            fin = dict(d["endCoordinate"])
            if self.alargar and not d.get("arcAngle"):
                dx, dy = fin["x"] - d["begCoordinate"]["x"], fin["y"] - d["begCoordinate"]["y"]
                largo = math.hypot(dx, dy)
                fin = {"x": fin["x"] + dx / largo * self.alargar, "y": fin["y"] + dy / largo * self.alargar}
            muro = {"beg": d["begCoordinate"], "end": fin, "angulo": d.get("arcAngle", 0.0),
                    "piso": d["floorIndex"], "base": d["zCoordinate"], "alto": d["height"], "capa": 1,
                    "arriba": 0, "desfase_arriba": 0.0, "capas": [0.3]}
            self._estructura(muro, d)
            self._normalizar_arco(muro)
            self.muros[guid] = muro
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    @staticmethod
    def _normalizar_arco(muro):
        """Como Archicad 29: un arco horario se guarda al revés (inicio y fin cambiados, ángulo positivo),
        sin voltear el muro, así que el cuerpo pasa al otro lado."""
        if muro["angulo"] < 0:
            muro["beg"], muro["end"], muro["angulo"] = muro["end"], muro["beg"], -muro["angulo"]

    def _ModifyWalls(self, p):
        resultados = []
        for d in p["wallsWithDetails"]:
            muro = self.muros.get(d["elementId"]["guid"])
            if muro is None:
                resultados.append({"success": False, "error": {"code": 1, "message": "No existe."}})
                continue
            for clave, campo in (("begCoordinate", "beg"), ("endCoordinate", "end"), ("arcAngle", "angulo"),
                                 ("bottomOffset", "base"), ("height", "alto")):
                if clave in d:
                    muro[campo] = d[clave]
            self._normalizar_arco(muro)
            if "height" in d:
                muro["arriba"] = 0
            if d.get("relativeTopStory"):
                muro["arriba"], muro["desfase_arriba"] = int(d["relativeTopStory"]), d.get("topOffset", 0.0)
            self._estructura(muro, d)
            resultados.append({"success": True})
        return {"executionResults": resultados}

    def _ApplyFavoritesToElements(self, p):
        for f in p["favoritesToApply"]:
            self.muros[f["elementId"]["guid"]]["capas"] = [self.favoritos[f["favorite"]]]
        return {"executionResults": [{"success": True} for _ in p["favoritesToApply"]]}

    def _SetDetailsOfElements(self, p):
        resultados = []
        for e in p["elementsWithDetails"]:
            g = e["elementId"]["guid"]
            if g in self.navegador.dibujos:
                self.navegador.dibujos[g]["datos"].update(e["details"].get("typeSpecificDetails", {}))
                resultados.append({"success": True})
                continue
            if self.aberturas.get(g, {}).get("tipo") == "Opening":
                # Como Archicad 29 + Tapir 1.7.1 (17-oct-2026): la capa de un hueco no se puede cambiar.
                resultados.append({"success": False, "error": {"code": 1, "message": "Failed to change element"}})
                continue
            resultados.append({"success": True})
            destino = (self.muros.get(g) or self.aberturas.get(g) or self.losas.get(g) or self.cubiertas.get(g)
                       or self.columnas.get(g) or self.vigas.get(g) or self.escaleras.get(g) or self.zonas.get(g)
                       or self.objetos.get(g) or self.mallas.get(g) or self.varillas.get(g) or self.formas[g])
            if "floorIndex" in e["details"]:
                destino["piso"] = int(e["details"]["floorIndex"])
            if "layerIndex" in e["details"]:
                destino["capa"] = int(e["details"]["layerIndex"])
        return {"executionResults": resultados}

    def _CreateMorphs(self, p):
        salida = []
        for d in p["morphsData"]:
            guid = str(uuid.uuid4()).upper()
            b = d["basePoint"]
            vs = [(v["x"] + b["x"], v["y"] + b["y"], v["z"] + b["z"]) for v in d["body"]["vertices"]]
            self.formas[guid] = {"vertices": vs, "piso": d["floorIndex"], "capa": 1}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    # --- fusión de un IFC con varillas (armaduras.py) -------------------------------------------
    def _IFCFileOperation(self, p):
        assert p["method"] == "merge"
        texto = Path(p["ifcFilePath"]).read_text(encoding="ascii")
        self.fusiones.append(texto)
        for externo, vertices in leer_varillas(texto, self.traductor_ifc).items():
            self.varillas[str(uuid.uuid4()).upper()] = {"vertices": vertices, "capa": 1, "externo": externo}
        return {"success": True}

    def _GetIFCIdsOfElements(self, p):
        return {"elementIFCIds": [{"elementId": e["elementId"], "ifcId": "0" * 22,
                                   "externalIFCId": self.varillas.get(e["elementId"]["guid"], {}).get("externo", "")}
                                  for e in p["elements"]]}

    def _DeleteElements(self, p):
        if not self.navegador.borrar_elementos([e["elementId"]["guid"] for e in p["elements"]]):
            # P16: con una sección delante, Archicad no borra nada.
            return {"executionResults": [{"success": False, "error": {"code": -2130313215, "message": "Failed to delete the element."}}
                                         for _ in p["elements"]]}
        dibujos = set(self.navegador.borrar_dibujos([e["elementId"]["guid"] for e in p["elements"]]))
        if any(e["elementId"]["guid"] in self.navegador.dibujos for e in p["elements"]):
            # Un texto o una línea de otra ventana: Archicad no lo encuentra.
            return {"executionResults": [{"success": e["elementId"]["guid"] in dibujos} for e in p["elements"]]}
        for e in p["elements"]:
            g = e["elementId"]["guid"]
            if self.muros.pop(g, None) is not None:
                # Como en Archicad: al borrar un muro se van sus puertas, ventanas y huecos.
                self.aberturas = {k: a for k, a in self.aberturas.items() if a["muro"] != g}
            self.formas.pop(g, None)
            self.varillas.pop(g, None)
            self.aberturas.pop(g, None)
            self.losas.pop(g, None)
            self.cubiertas.pop(g, None)
            self.columnas.pop(g, None)
            self.vigas.pop(g, None)
            self.escaleras.pop(g, None)
            self.zonas.pop(g, None)
            self.objetos.pop(g, None)
            self.mallas.pop(g, None)
        return {"executionResults": [{"success": True} for _ in p["elements"]]}

    # --- lectura ---------------------------------------------------------------------------
    def _altura(self, m):
        if not m["arriba"]:
            return m["alto"]
        cotas = {s["index"]: s["level"] for s in self.pisos()}
        return cotas[m["piso"] + m["arriba"]] + m["desfase_arriba"] - (cotas[m["piso"]] + m["base"])

    def _poligonos(self, m):
        beg, end = (m["beg"]["x"], m["beg"]["y"]), (m["end"]["x"], m["end"]["y"])
        linea = linea_desde_archicad(beg, end, m["angulo"])
        signo = -1.0 if self.invertir_lado else 1.0
        poligonos, hecho = [], 0.0
        for grueso in m["capas"]:
            a, b = hecho * signo, (hecho + grueso) * signo
            hecho += grueso
            if not linea.es_arco:
                dx, dy = end[0] - beg[0], end[1] - beg[1]
                largo = math.hypot(dx, dy)
                izq = (-dy / largo, dx / largo)
                puntos = [(beg[0] + izq[0] * a, beg[1] + izq[1] * a), (end[0] + izq[0] * a, end[1] + izq[1] * a),
                          (end[0] + izq[0] * b, end[1] + izq[1] * b), (beg[0] + izq[0] * b, beg[1] + izq[1] * b)]
            else:
                c = linea.centro
                a0 = math.atan2(beg[1] - c[1], beg[0] - c[0])
                pasos = [a0 + linea.angulo * i / 8 for i in range(9)]
                # A la izquierda: hacia el centro si el arco es antihorario.
                r = (lambda d: linea.radio - d) if linea.angulo > 0 else (lambda d: linea.radio + d)
                puntos = [(c[0] + r(a) * math.cos(t), c[1] + r(a) * math.sin(t)) for t in pasos]
                puntos += [(c[0] + r(b) * math.cos(t), c[1] + r(b) * math.sin(t)) for t in reversed(pasos)]
            poligonos.append({"coordinates": [{"x": x, "y": y} for x, y in puntos]})
        return poligonos

    def _GetDetailsOfElements(self, p):
        salida = []
        for e in p["elements"]:
            g = e["elementId"]["guid"]
            if g in self.navegador.dibujos:
                salida.append(self.navegador.detalle_dibujo(g))
                continue
            if g in self.losas or g in self.cubiertas:
                salida.append(self._detalle_losa_o_cubierta(g))
                continue
            if g in self.columnas or g in self.vigas:
                salida.append(self._detalle_columna_o_viga(g))
                continue
            if g in self.zonas:
                salida.append(self._detalle_zona(g))
                continue
            if g in self.mallas:
                salida.append(self._detalle_malla(g))
                continue
            a = self.aberturas.get(e["elementId"]["guid"])
            if a is not None and a["muro"] not in self.muros:
                a = None                    # su muro se borró a mano: en Archicad se fue con él
            if a is not None and a["tipo"] != "Opening":
                salida.append({
                    "type": a["tipo"], "id": e["elementId"]["guid"], "floorIndex": self.muros[a["muro"]]["piso"],
                    "layerIndex": a["capa"], "drawIndex": 1,
                    "details": {"libPart": {"name": a.get("favoriteName", "Genérica"),
                                            "parentUnID": {"guid": "00000000-0000-0000-0000-000000000001"},
                                            "ownUnID": {"guid": "00000000-0000-0000-0000-000000000002"}},
                                "width": a["width"], "height": a["height"], "sillHeight": a["sillHeight"],
                                "centerOffset": a["centerOffset"], "reflected": a["reflected"], "refSide": False,
                                "oSide": a["oSide"], "ownerElementId": {"guid": a["muro"]}, "ownerElementType": "Wall"}})
                continue
            m = self.muros.get(e["elementId"]["guid"])
            if m is None:
                salida.append({"error": {"code": 1, "message": "No existe."}})
                continue
            grueso = sum(m["capas"])
            salida.append({
                "type": "Wall", "id": e["elementId"]["guid"], "floorIndex": m["piso"], "layerIndex": m["capa"], "drawIndex": 1,
                "details": {"geometryType": "Straight", "begCoordinate": m["beg"],
                            "endCoordinate": m["end"], "arcAngle": m["angulo"], "zCoordinate": 0.0,
                            "height": self._altura(m), "bottomOffset": m["base"], "offset": 0.0,
                            "begThickness": grueso, "endThickness": grueso, "referenceLineLocation": "Outside",
                            "relativeTopStory": m["arriba"], "topOffset": m["desfase_arriba"]},
                "floorPlanPolygons": self._poligonos(m),
            })
            if p.get("fields"):  # como Tapir: con filtro solo salen los campos pedidos
                salida[-1] = {k: v for k, v in salida[-1].items() if k in p["fields"]}
        return {"detailsOfElements": salida}

    def _Get3DBoundingBoxes(self, p):
        cajas = []
        for e in p["elements"]:
            g = e["elementId"]["guid"]
            if g in self.varillas:
                vs = self.varillas[g]["vertices"]
                if not vs:
                    cajas.append({"error": {"code": 1, "message": "Sin cuerpo 3D."}})
                    continue
                lados = {f"{eje}{n}": f(v[i] for v in vs) for i, eje in enumerate("xyz") for n, f in (("Min", min), ("Max", max))}
                cajas.append({"boundingBox3D": lados})
                continue
            if g not in self.formas and not any(g in d for d in (self.losas, self.cubiertas, self.columnas, self.vigas,
                                                                     self.escaleras, self.objetos)):
                cajas.append({"error": {"code": 1, "message": "Sin caja."}})
                continue
            if g in self.losas or g in self.cubiertas:
                cajas.append({"boundingBox3D": self.caja_losa_o_cubierta(g)})
                continue
            if g in self.columnas:
                cajas.append({"boundingBox3D": self.caja_columna(g)})
                continue
            if g in self.vigas:
                cajas.append({"boundingBox3D": self.caja_viga(g)})
                continue
            if g in self.escaleras:
                cajas.append({"boundingBox3D": self.caja_escalera(g)})
                continue
            if g in self.objetos:
                cajas.append({"boundingBox3D": self.caja_objeto(g)})
                continue
            vs = self.formas[g]["vertices"]
            xs, ys, zs = zip(*vs)
            cajas.append({"boundingBox3D": {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys),
                                            "zMin": min(zs), "zMax": max(zs)}})
        return {"boundingBoxes3D": cajas}

    # --- losas y cubiertas (P8) ----------------------------------------------------------------
    def _cota_piso(self, indice):
        return next(st["level"] for st in self.pisos() if st["index"] == indice)

    @staticmethod
    def _arcos_validos(d):
        n = len(d["polygonCoordinates"])
        for a in d.get("polygonArcs", []):
            if a["endIndex"] != a["begIndex"] + 1 or a["endIndex"] > n:
                return False
        for h in d.get("holes", []):
            m = len(h["polygonOutline"])
            if any(a["endIndex"] != a["begIndex"] + 1 or a["endIndex"] > m for a in h.get("polygonArcs", [])):
                return False
        return True

    def _espesor(self, d):
        if d.get("structureType") == "Composite":
            return sum(self.capas_de_compuesto(d["compositeId"]["guid"]))
        return d.get("thickness", 0.3)

    def _CreateSlabs(self, p):
        salida = []
        for d in p["slabsData"]:
            if not self._arcos_validos(d):
                salida.append({"error": {"code": 1, "message": "Failed to create slab."}})
                continue
            guid = str(uuid.uuid4()).upper()
            self.losas[guid] = {"datos": d, "piso": d["floorIndex"], "capa": 1, "espesor": self._espesor(d)}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _CreateRoofs(self, p):
        salida = []
        for d in p["roofsData"]:
            if ("pivotLine" in d) == ("levels" in d) or not self._arcos_validos(d):
                salida.append({"error": {"code": 1, "message": "Failed to create roof."}})
                continue
            guid = str(uuid.uuid4()).upper()
            self.cubiertas[guid] = {"datos": d, "piso": d["floorIndex"], "capa": 1, "espesor": self._espesor(d)}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    @staticmethod
    def _cerrado(coords):
        return [dict(c) for c in coords] + [dict(coords[0])]

    def _huecos(self, d):
        salida = []
        for h in d.get("holes", []):
            x = {"polygonOutline": self._cerrado(h["polygonOutline"])}
            if h.get("polygonArcs"):
                x["polygonArcs"] = h["polygonArcs"]
            salida.append(x)
        return salida

    def _detalle_losa_o_cubierta(self, g):
        if g in self.losas:
            x = self.losas[g]
            d = x["datos"]
            arriba = d.get("referencePlaneLocation", "Top") == "Top"
            det = {"structureType": d.get("structureType", "Basic"), "thickness": x["espesor"],
                   "level": d["level"] - self._cota_piso(x["piso"]), "offsetFromTop": 0.0 if arriba else x["espesor"],
                   "zCoordinate": d["level"], "referencePlaneLocation": d.get("referencePlaneLocation", "Top"),
                   "polygonOutline": self._cerrado(d["polygonCoordinates"]), "holes": self._huecos(d)}
            if d.get("polygonArcs"):
                det["polygonArcs"] = d["polygonArcs"]
            return {"type": "Slab", "id": g, "floorIndex": x["piso"], "layerIndex": x["capa"], "drawIndex": 1, "details": det}
        x = self.cubiertas[g]
        d = x["datos"]
        det = {"roofClass": "SinglePlane" if "pivotLine" in d else "MultiPlane",
               "structureType": d.get("structureType", "Basic"), "thickness": x["espesor"],
               "level": d["level"] - self._cota_piso(x["piso"]), "zCoordinate": d["level"],
               "polygonOutline": self._cerrado(d["polygonCoordinates"]), "holes": self._huecos(d)}
        if "pivotLine" in d:
            det["angle"] = d["angle"]
            det["pivotLine"] = {"begin": d["pivotLine"]["begCoordinate"], "end": d["pivotLine"]["endCoordinate"]}
        else:
            det["eavesOverhang"] = d.get("eavesOverhang", 0.0)
            det["levels"] = [{"height": n["levelHeight"], "angle": n["levelAngle"]} for n in d["levels"]]
            det["pivotPolygonOutline"] = self._cerrado(d["polygonCoordinates"])
        return {"type": "Roof", "id": g, "floorIndex": x["piso"], "layerIndex": x["capa"], "drawIndex": 1, "details": det}

    def caja_losa_o_cubierta(self, g):
        x = self.losas.get(g) or self.cubiertas[g]
        d = x["datos"]
        xs = [c["x"] for c in d["polygonCoordinates"]]
        ys = [c["y"] for c in d["polygonCoordinates"]]
        caja = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys)}
        t = x["espesor"]
        if g in self.losas:
            z = d["level"]
            abajo = z - t if d.get("referencePlaneLocation", "Top") == "Top" else z
            return {**caja, "zMin": abajo, "zMax": abajo + t}
        if "pivotLine" in d:
            a = d["angle"]
            b, e = d["pivotLine"]["begCoordinate"], d["pivotLine"]["endCoordinate"]
            largo = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
            dentro = (-(e["y"] - b["y"]) / largo, (e["x"] - b["x"]) / largo)
            corrida = max((c["x"] - b["x"]) * dentro[0] + (c["y"] - b["y"]) * dentro[1] for c in d["polygonCoordinates"])
            sale = t * math.sin(a)
            caja = {"xMin": caja["xMin"] + min(0.0, dentro[0]) * sale, "xMax": caja["xMax"] + max(0.0, dentro[0]) * sale,
                    "yMin": caja["yMin"] + min(0.0, dentro[1]) * sale, "yMax": caja["yMax"] + max(0.0, dentro[1]) * sale}
        else:
            # Multiplano sobre un rectángulo: la cumbrera queda a media anchura del lado corto.
            a = d["levels"][0]["levelAngle"]
            corrida = min(caja["xMax"] - caja["xMin"], caja["yMax"] - caja["yMin"]) / 2
        return {**caja, "zMin": d["level"] + t * math.sin(a) * math.tan(a),
                "zMax": d["level"] + corrida * math.tan(a) + t / math.cos(a)}

    # --- columnas y vigas (P9) -----------------------------------------------------------------
    def _CreateColumns(self, p):
        salida = []
        for d in p["columnsData"]:
            guid = str(uuid.uuid4()).upper()
            ancho = d.get("width", 0.3)
            fondo = ancho if d.get("isWidthAndHeightLinked", True) else d.get("depth", 0.3)
            self.columnas[guid] = {"datos": d, "piso": d["floorIndex"], "capa": 1, "ancho": ancho, "fondo": fondo,
                                   "inclinada": False, "pendiente": math.pi / 2, "direccion": 0.0}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _ModifyColumns(self, p):
        for d in p["columnsWithDetails"]:
            c = self.columnas[d["elementId"]["guid"]]
            if "isSlanted" in d:
                c["inclinada"] = d["isSlanted"]
            if "slantAngle" in d:
                c["pendiente"] = d["slantAngle"]
            if "slantDirectionAngle" in d:
                c["direccion"] = d["slantDirectionAngle"]
        return {"executionResults": [{"success": True} for _ in p["columnsWithDetails"]]}

    def _CreateBeams(self, p):
        salida = []
        for d in p["beamsData"]:
            guid = str(uuid.uuid4()).upper()
            ancho = d.get("width", 0.25)
            alto = ancho if d.get("isWidthAndHeightLinked", True) else d.get("height", 0.5)
            self.vigas[guid] = {"datos": d, "piso": d["floorIndex"], "capa": 1, "ancho": ancho, "alto": alto}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _detalle_columna_o_viga(self, g):
        if g in self.columnas:
            x = self.columnas[g]
            d = x["datos"]
            z = d["coordinates"]["z"]
            det = {"origin": {"x": d["coordinates"]["x"], "y": d["coordinates"]["y"]}, "zCoordinate": z,
                   "bottomOffset": z - self._cota_piso(x["piso"]), "height": d.get("height", 3.0), "topOffset": 0.0,
                   "relativeTopStory": 0, "axisRotationAngle": d.get("axisRotationAngle", 0.0),
                   "width": x["ancho"], "depth": x["fondo"], "circleBased": d.get("circleBased", False),
                   "isWidthAndHeightLinked": d.get("isWidthAndHeightLinked", True), "isSlanted": x["inclinada"],
                   "slantAngle": x["pendiente"], "slantDirectionAngle": x["direccion"],
                   "coreAnchor": d.get("coreAnchor", "Center")}
            return {"type": "Column", "id": g, "floorIndex": x["piso"], "layerIndex": x["capa"], "drawIndex": 1,
                    "details": det}
        x = self.vigas[g]
        d = x["datos"]
        det = {"begCoordinate": d["begCoordinate"], "endCoordinate": d["endCoordinate"], "zCoordinate": d["zCoordinate"],
               "level": d["zCoordinate"] - self._cota_piso(x["piso"]), "offset": 0.0,
               "slantAngle": d.get("slantAngle", 0.0), "arcAngle": d.get("arcAngle", 0.0), "verticalCurveHeight": 0.0,
               "width": x["ancho"], "height": x["alto"], "anchorPoint": d.get("anchorPoint", "Center"),
               "profileAngle": d.get("profileAngle", 0.0), "isSlanted": bool(d.get("slantAngle")),
               "beamShape": "HorizontallyCurved" if d.get("arcAngle") else "Straight"}
        return {"type": "Beam", "id": g, "floorIndex": x["piso"], "layerIndex": x["capa"], "drawIndex": 1, "details": det}

    def caja_columna(self, g):
        x = self.columnas[g]
        d = x["datos"]
        cx, cy, z = d["coordinates"]["x"], d["coordinates"]["y"], d["coordinates"]["z"]
        h = d.get("height", 3.0)
        # P9c: en un pilar inclinado la sección gira en planta axisRotationAngle + slantDirectionAngle.
        giro = d.get("axisRotationAngle", 0.0) + (x["direccion"] if x["inclinada"] else 0.0)
        if d.get("circleBased"):
            r = x["ancho"] / 2
            esquinas = [(r * math.cos(k * math.pi / 32), r * math.sin(k * math.pi / 32)) for k in range(64)]
        else:
            a, b = x["ancho"] / 2, x["fondo"] / 2
            esquinas = [(sx * a * math.cos(giro) - sy * b * math.sin(giro), sx * a * math.sin(giro) + sy * b * math.cos(giro))
                        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        puntos = [(cx + px, cy + py) for px, py in esquinas]
        if x["inclinada"]:
            t = x["pendiente"]
            rumbo = x["direccion"] + math.pi / 2
            u = (math.cos(rumbo), math.sin(rumbo))
            v = (-u[1], u[0])
            corrida = h / math.tan(t)
            puntos = []
            for px, py in esquinas:
                # Corte horizontal de la sección perpendicular al eje: lo que va a lo largo de la inclinación se alarga.
                a = (px * u[0] + py * u[1]) / math.sin(t)
                b = px * v[0] + py * v[1]
                for s in (0.0, corrida):
                    puntos.append((cx + (a + s) * u[0] + b * v[0], cy + (a + s) * u[1] + b * v[1]))
        xs, ys = zip(*puntos)
        return {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys), "zMin": z, "zMax": z + h}

    def caja_viga(self, g):
        x = self.vigas[g]
        d = x["datos"]
        b, e = d["begCoordinate"], d["endCoordinate"]
        largo = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
        n = (-(e["y"] - b["y"]) / largo, (e["x"] - b["x"]) / largo)       # izquierda de inicio→fin
        ancla = d.get("anchorPoint", "Center")
        fila = "Top" if ancla.startswith("Top") else "Bottom" if ancla.startswith("Bottom") else "Middle"
        lado = "Left" if ancla.endswith("Left") else "Right" if ancla.endswith("Right") else "Center"
        abajo = {"Top": -x["alto"], "Middle": -x["alto"] / 2, "Bottom": 0.0}[fila]
        izquierda = {"Left": 0.0, "Center": x["ancho"] / 2, "Right": x["ancho"]}[lado]
        pendiente = d.get("slantAngle", 0.0)
        subida = largo * math.tan(pendiente)
        alto = x["alto"] / math.cos(pendiente)
        z0 = d["zCoordinate"] + abajo / math.cos(pendiente)
        puntos = []
        for p in (b, e):
            for s in (izquierda, izquierda - x["ancho"]):
                puntos.append((p["x"] + s * n[0], p["y"] + s * n[1]))
        xs, ys = zip(*puntos)
        return {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys),
                "zMin": z0 + min(0.0, subida), "zMax": z0 + alto + max(0.0, subida)}

    # --- escaleras (P10) -----------------------------------------------------------------------
    def _CreateStairs(self, p):
        salida = []
        for d in p["stairsData"]:
            guid = str(uuid.uuid4()).upper()
            self.escaleras[guid] = {"datos": copy.deepcopy(d), "piso": d.get("floorIndex", 0), "capa": 1}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _linea_escalera(self, d):
        """La línea base; con `huella_forzada` (una función de la contrahuella), Archicad ignora treadDepth (P10b)
        y el tramo recto se alarga o acorta a (N − 1) · huella."""
        pts = [(q["x"], q["y"]) for q in d["baseLinePoints"]]
        forzada = getattr(self, "huella_forzada", None)
        if forzada is None or len(pts) != 2:
            return pts
        (x0, y0), (x1, y1) = pts
        largo = math.hypot(x1 - x0, y1 - y0)
        n = d.get("stepNum", 17)
        nuevo = (n - 1) * forzada(d.get("totalHeight", 3.0) / n)
        return [(x0, y0), (x0 + (x1 - x0) / largo * nuevo, y0 + (y1 - y0) / largo * nuevo)]

    def caja_escalera(self, g):
        """Como Archicad (P10): la línea base es el borde izquierdo al subir, el tramo va a su derecha; la estructura
        baja 10 cm de la base."""
        d = self.escaleras[g]["datos"]
        pts = self._linea_escalera(d)
        w = d.get("flightWidth", 1.0)
        puntos = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            largo = math.hypot(x1 - x0, y1 - y0)
            dx, dy = (y1 - y0) / largo * w, -(x1 - x0) / largo * w
            puntos += [(x0, y0), (x1, y1), (x0 + dx, y0 + dy), (x1 + dx, y1 + dy)]
        xs, ys = zip(*puntos)
        z = d["zCoordinate"]
        return {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys), "zMin": z - 0.1,
                "zMax": z + d.get("totalHeight", 3.0)}

    # --- zonas (P11) ----------------------------------------------------------------------------
    def _CreateZones(self, p):
        salida = []
        for d in p["zonesData"]:
            guid = str(uuid.uuid4()).upper()
            self.zonas[guid] = {"datos": copy.deepcopy(d), "piso": int(d.get("floorIndex", 0)), "capa": 1}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _cota_piso(self, indice):
        return next(float(s["level"]) for s in self.pisos() if int(s["index"]) == indice)

    def _zona_z(self, z):
        """Como Archicad: con el favorito «Zona Genérica» arranca en el piso; sin él, 10 cm por debajo."""
        return self._cota_piso(z["piso"]) + (0.0 if z["datos"].get("favoriteName") else -0.1)

    def area_zona(self, z):
        geo = z["datos"]["geometry"]

        def area(pts):
            return abs(sum(a["x"] * b["y"] - b["x"] * a["y"] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
        return area(geo["polygonCoordinates"]) - sum(area(h["polygonOutline"]) for h in geo.get("holes", []))

    def _detalle_zona(self, g):
        z = self.zonas[g]
        d = z["datos"]
        categoria = d.get("categoryAttributeId") or {"guid": "CC8F66A8-2F98-452A-9A2B-82C57C22F347"}
        return {"type": "Zone", "id": g, "floorIndex": z["piso"], "layerIndex": z["capa"], "drawIndex": 1,
                "details": {"name": d["name"], "numberStr": d["numberStr"], "categoryAttributeId": categoria,
                            "stampPosition": d.get("stampPosition", {"x": 0, "y": 0}), "isManual": True,
                            "zCoordinate": self._zona_z(z),
                            "polygonOutline": d["geometry"]["polygonCoordinates"] + d["geometry"]["polygonCoordinates"][:1]}}

    def _propiedades_zona(self, z):
        d = z["datos"]
        alto = 3.0 if d.get("favoriteName") else 2.9
        area = f"{self.area_zona(z):.2f}".replace(".", ",")
        return {"CAF8D1EB-0BAD-48DE-AEA4-9932ECA3D913": d["name"], "77367980-3D5A-452B-9900-D88C53E82176": d["numberStr"],
                "2FEF2535-7688-4A26-A0C8-2E892CBDCFD8": area, "9F8B3DFA-39D7-472D-A258-B988427C7EF9": area,
                "09CEBC76-3990-494A-9F85-5B5DFD6B16FE": f"{alto:.2f}".replace(".", ",")}

    def _GetPropertyValuesOfElements(self, p):
        """Contrahuellas, línea de paso y altura de las escaleras, como textos con coma decimal (Archicad en español)."""
        if p["properties"] and all(q["propertyId"]["guid"] in self.props for q in p["properties"]):
            return self.valores_propios(p)
        salida = []
        for e in p["elements"]:
            if e["elementId"]["guid"] in self.zonas:
                textos = self._propiedades_zona(self.zonas[e["elementId"]["guid"]])
                salida.append({"propertyValues": [
                    {"propertyValue": {"value": textos[q["propertyId"]["guid"]]}} if q["propertyId"]["guid"] in textos
                    else {"error": {"code": -2130312908, "message": "Not available or not evaluated property"}}
                    for q in p["properties"]]})
                continue
            x = self.escaleras.get(e["elementId"]["guid"])
            if x is None:
                salida.append({"error": {"code": 1, "message": "No existe."}})
                continue
            d = x["datos"]
            pts = self._linea_escalera(d)
            largo = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            textos = {"4FFCB82F-1D60-4262-85B9-EC6FEC785D40": str(d.get("stepNum", 17)),
                      "C58C7FC2-CBFC-4998-93D1-0A40A0D0681E": f"{largo:.2f}".replace(".", ","),
                      "7CAB47B5-D80B-4E2F-AB2B-71CF0BB57856": f"{d.get('totalHeight', 3.0):.2f}".replace(".", ",")}
            valores = []
            for prop in p["properties"]:
                t = textos.get(prop["propertyId"]["guid"])
                valores.append({"propertyValue": {"value": t}} if t is not None else
                               {"error": {"code": -2130312908, "message": "Not available or not evaluated property"}})
            salida.append({"propertyValues": valores})
        return {"propertyValuesForElements": salida}

    # --- objetos GDL (P12) ----------------------------------------------------------------------
    def _GetAvailableLibraryParts(self, _p):
        return {"libraryParts": [{"documentName": n, "fileName": n + ".gsm", "guid": str(uuid.uuid5(uuid.NAMESPACE_URL, n)).upper(),
                                  "index": i + 1, "typeId": "Object"} for i, n in enumerate(self.biblioteca)],
                "skippedCount": 0}

    def _CreateObjects(self, p):
        salida = []
        for d in p["objectsData"]:
            parte = self.biblioteca.get(d["libraryPartName"])
            if parte is None:
                salida.append({"error": {"code": -2130313112, "message": "Failed to create new Object"}})
                continue
            guid = str(uuid.uuid4()).upper()
            c = d["coordinates"]
            # Como Archicad: `dimensions` no cambia la geometría; el objeto sale con sus medidas por defecto.
            self.objetos[guid] = {"parte": d["libraryPartName"], "x": c["x"], "y": c["y"], "z": c["z"],
                                  "angulo": float(d.get("angle", 0.0)), "reflejado": bool(d.get("reflected")),
                                  "A": parte["A"], "B": parte["B"], "ZZYZX": parte["ZZYZX"],
                                  "piso": int(d.get("floorIndex", 0)), "capa": 1}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _SetGDLParametersOfElements(self, p):
        resultados = []
        for e in p["elementsWithGDLParameters"]:
            o = self.objetos[e["elementId"]["guid"]]
            fijos = self.biblioteca[o["parte"]]["fijos"]
            for prm in e["gdlParameters"]:
                if prm["name"] in ("A", "B", "ZZYZX") and prm["name"] not in fijos:
                    o[prm["name"]] = float(prm["value"])
            resultados.append({"success": True})
        return {"executionResults": resultados}

    def _MoveElements(self, p):
        for e in p["elementsWithMoveVectors"]:
            o = self.objetos[e["elementId"]["guid"]]
            v = e["moveVector"]
            o["x"] += v["x"]
            o["y"] += v["y"]
            o["z"] += v["z"]
        return {"executionResults": [{"success": True} for _ in p["elementsWithMoveVectors"]]}

    def caja_objeto(self, g):
        o = self.objetos[g]
        fx, fy = self.biblioteca[o["parte"]]["origen"]
        x0, y0 = fx * o["A"], fy * o["B"]
        esquinas = [(x0, y0), (x0 + o["A"], y0), (x0, y0 + o["B"]), (x0 + o["A"], y0 + o["B"])]
        c, s = math.cos(o["angulo"]), math.sin(o["angulo"])
        pts = [((-x if o["reflejado"] else x) * c - y * s + o["x"], (-x if o["reflejado"] else x) * s + y * c + o["y"])
               for x, y in esquinas]
        xs, ys = zip(*pts)
        return {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys), "zMin": o["z"], "zMax": o["z"] + o["ZZYZX"]}


    # --- mallas (P14) ------------------------------------------------------------------------
    def _CreateMeshes(self, p):
        salida = []
        for d in p["meshesData"]:
            guid = str(uuid.uuid4()).upper()
            self.mallas[guid] = {"datos": copy.deepcopy(d), "piso": int(d["floorIndex"]), "capa": 1}
            salida.append({"elementId": {"guid": guid}})
        return {"elements": salida}

    def _detalle_malla(self, g):
        """Como Archicad: devuelve las z tal como se mandaron (relativas al piso + level) y repite el punto de cierre."""
        m = self.mallas[g]
        d = m["datos"]
        desf = self.desfase_malla

        def q(v):
            return {"x": v["x"], "y": v["y"], "z": v["z"] + desf}

        contorno = [q(v) for v in d["polygonCoordinates"]]
        return {"type": "Mesh", "id": g, "floorIndex": m["piso"], "layerIndex": m["capa"], "drawIndex": 1,
                "details": {"level": d.get("level", 0.0), "skirtType": d.get("skirtType"),
                            "skirtLevel": d.get("skirtLevel"), "polygonCoordinates": contorno + [contorno[0]],
                            "sublines": [{"coordinates": [q(v) for v in s["coordinates"]]} for s in d.get("sublines", [])]}}

    def fondo_malla(self, g):
        m = self.mallas[g]
        return self._cota_piso(m["piso"]) + m["datos"].get("level", 0.0) - m["datos"]["skirtLevel"]


    # --- propiedades y clasificaciones (P15) ---------------------------------------------------
    capa_editable = staticmethod(lambda _indice: True)   # Archicad no deja cambiar lo que está en capas ocultas o bloqueadas

    def _capa(self, g):
        for d in (self.muros, self.formas, self.aberturas, self.losas, self.cubiertas, self.columnas,
                  self.vigas, self.escaleras, self.zonas, self.objetos, self.mallas):
            if g in d:
                return int(d[g].get("capa", 1))
        return None

    def existe(self, g):
        return any(g in d for d in (self.muros, self.formas, self.aberturas, self.losas, self.cubiertas, self.columnas,
                                    self.vigas, self.escaleras, self.zonas, self.objetos, self.mallas))

    def _GetAllProperties(self, _p):
        props = [{"propertyId": {"guid": "CAF8D1EB-0BAD-48DE-AEA4-9932ECA3D913"}, "propertyType": "StaticBuiltIn",
                  "propertyGroupName": "Zona", "propertyName": "Nombre de Zona", "propertyCollectionType": "Single",
                  "propertyValueType": "String", "propertyMeasureType": "Default", "propertyIsEditable": True,
                  "isExpressionBased": False}]
        medidas = {"length": "Length", "area": "Area", "volume": "Volume"}
        for g, x in self.props.items():
            valor = {"string": "String", "integer": "Integer", "boolean": "Boolean"}.get(x["tipo"], "Real")
            props.append({"propertyId": {"guid": g}, "propertyType": "Custom", "propertyGroupName": self.grupos_prop[x["grupo"]],
                          "propertyName": x["nombre"], "propertyCollectionType": "Single", "propertyValueType": valor,
                          "propertyMeasureType": medidas.get(x["tipo"], "Default"), "propertyIsEditable": True,
                          "isExpressionBased": False})
        grupos = [{"propertyGroupId": {"guid": "0E9F1B2C-0000-4000-8000-000000000001"}, "name": "Zona", "isCustom": False}]
        grupos += [{"propertyGroupId": {"guid": g}, "name": n, "isCustom": True} for g, n in self.grupos_prop.items()]
        return {"properties": props, "propertyGroups": grupos}

    def _CreatePropertyGroups(self, p):
        ids = []
        for x in p["propertyGroups"]:
            g = str(uuid.uuid4()).upper()
            self.grupos_prop[g] = x["propertyGroup"]["name"]
            ids.append({"propertyGroupId": {"guid": g}})
        return {"propertyGroupIds": ids}

    def _CreatePropertyDefinitions(self, p):
        ids = []
        for x in p["propertyDefinitions"]:
            d = x["propertyDefinition"]
            grupo = d["group"].get("propertyGroupId", {}).get("guid") or next(
                (g for g, n in self.grupos_prop.items() if n == d["group"].get("name")), None)
            if "defaultValue" not in d or grupo is None:   # como Archicad 29 + Tapir 1.7.1 (P15b)
                ids.append({"error": {"code": -2130313104, "message": "failed to create the property"}})
                continue
            g = str(uuid.uuid4()).upper()
            self.props[g] = {"nombre": d["name"], "grupo": grupo, "tipo": d["type"],
                             "disponibilidad": {i["classificationItemId"]["guid"] for i in d["availability"]}}
            ids.append({"propertyId": {"guid": g}})
        return {"propertyIds": ids}

    def _UpdatePropertyDefinitions(self, p):
        for d in p["propertyDefinitions"]:
            if "set" in d.get("availability", {}):
                self.props[d["propertyId"]["guid"]]["disponibilidad"] = {
                    i["classificationItemId"]["guid"] for i in d["availability"]["set"]}
        return {"executionResults": [{"success": True} for _ in p["propertyDefinitions"]]}

    @staticmethod
    def _texto_prop(tipo, v):
        """Como Archicad en español (P15): lee el número hasta el primer carácter que no entiende."""
        if tipo == "boolean":
            return None
        if tipo == "string":
            return v
        cifras = ""
        for ch in v:
            if ch.isdigit() or ch in "-." and ch not in cifras:
                cifras += ch
            else:
                break
        n = float(cifras or 0)
        if tipo == "integer":
            return str(int(n))
        if tipo == "number":
            return f"{n:.3f}"
        return f"{n:.2f}".replace(".", ",")

    def _SetPropertyValuesOfElements(self, p):
        salida = []
        for x in p["elementPropertyValues"]:
            g, pid = x["elementId"]["guid"], x["propertyId"]["guid"]
            prop = self.props.get(pid)
            texto = None if prop is None or not prop["disponibilidad"] else self._texto_prop(prop["tipo"], x["propertyValue"]["value"])
            if not self.existe(g) or texto is None or not self.capa_editable(self._capa(g)):
                salida.append({"success": False, "error": {"code": -2130313112, "message": "Failed to set property value for element"}})
                continue
            self.valores_prop[(g, pid)] = texto
            salida.append({"success": True})
        return {"executionResults": salida}

    def valores_propios(self, p):
        salida = []
        for e in p["elements"]:
            g = e["elementId"]["guid"]
            if not self.existe(g):
                salida.append({"error": {"code": 1, "message": "No existe."}})
                continue
            fila = []
            for q in p["properties"]:
                pid = q["propertyId"]["guid"]
                prop = self.props[pid]
                if not prop["disponibilidad"]:
                    fila.append({"error": {"code": -2130312908, "message": "Not available or not evaluated property"}})
                    continue
                defecto = "" if prop["tipo"] == "string" else self._texto_prop(prop["tipo"], "0")
                fila.append({"propertyValue": {"value": self.valores_prop.get((g, pid), defecto)}})
            salida.append({"propertyValues": fila})
        return {"propertyValuesForElements": salida}

    # --- opciones de diseño (Archicad 29) ---------------------------------------------------------
    def _GetDesignOptionSets(self, _p):
        conjuntos = getattr(self, "conjuntos_opciones", {})
        return {"designOptionSets": [{"designOptionSetId": {"guid": g}, "name": n,
                                      "designOptions": [{"designOptionId": {"guid": o}} for o, d in self.opciones_diseno.items()
                                                        if d["ownerSetName"] == n]}
                                     for n, g in conjuntos.items()]}

    @property
    def opciones_diseno(self):
        if not hasattr(self, "_opciones_diseno"):
            self._opciones_diseno, self.conjuntos_opciones, self.combinaciones = {}, {}, {}
            self.opcion_de = {}
        return self._opciones_diseno

    def _CreateDesignOptionSets(self, p):
        self.opciones_diseno
        salida = []
        for n in p["designOptionSets"]:
            if n in self.conjuntos_opciones:
                salida.append({"success": False, "error": {"code": -1, "message": "Name already used"}})
            else:
                self.conjuntos_opciones[n] = str(uuid.uuid4()).upper()
                salida.append({"success": True})
        return {"executionResults": salida}

    def _GetDesignOptions(self, _p):
        return {"designOptions": [{"designOptionId": {"guid": g}, **d} for g, d in self.opciones_diseno.items()]}

    def _CreateDesignOptions(self, p):
        salida = []
        for d in p["designOptions"]:
            if d["ownerSetName"] not in self.conjuntos_opciones:
                salida.append({"error": {"code": -1, "message": "Design option set not found"}})
                continue
            g = str(uuid.uuid4()).upper()
            self.opciones_diseno[g] = dict(d)
            salida.append({"designOptionId": {"guid": g}})
        return {"designOptionIdsOrErrors": salida}

    def _MoveElementsToDesignOptions(self, p):
        self.opciones_diseno
        salida = []
        for x in p["elementDesignOptionPairs"]:
            self.opcion_de[x["elementId"]["guid"]] = x["designOptionId"]["guid"]
            salida.append({"success": True})
        return {"executionResults": salida}

    def _GetDesignOptionCombinations(self, _p):
        self.opciones_diseno
        return {"designOptionCombinations": [{"designOptionCombinationId": {"guid": g}, **d} for g, d in self.combinaciones.items()]}

    def _CreateDesignOptionCombinations(self, p):
        salida = []
        for d in p["designOptionCombinations"]:
            g = str(uuid.uuid4()).upper()
            self.combinaciones[g] = {"name": d["name"], "activeDesignOptions": d["activeDesignOptions"]}
            salida.append({"designOptionCombinationId": {"guid": g}})
        return {"designOptionCombinationIdsOrErrors": salida}

    def _SetActiveDesignOptionsInCombinations(self, p):
        for x in p["activeDesignOptionsInCombinations"]:
            self.combinaciones[x["designOptionCombinationId"]["guid"]]["activeDesignOptions"] = x["activeDesignOptions"]
        return {"executionResults": [{"success": True} for _ in p["activeDesignOptionsInCombinations"]]}

    def _CreateClassificationSystems(self, p):
        for x in p["classificationSystemsWithItems"]:
            def items(lista):
                return [{"guid": str(uuid.uuid4()).upper(), "id": i["id"], "name": i["name"],
                         "children": items(i.get("children", []))} for i in lista]
            self.sistemas[str(uuid.uuid4()).upper()] = {"name": x["classificationSystem"]["name"],
                                                         "items": items(x["classificationItems"])}
        return {"executionResults": [{"success": True} for _ in p["classificationSystemsWithItems"]]}

    def _CreateClassificationItems(self, p):
        for x in p["newClassificationItems"]:
            d = x["classificationItemDetails"]
            self.sistemas[x["classificationSystemId"]["guid"]]["items"].append(
                {"guid": str(uuid.uuid4()).upper(), "id": d["id"], "name": d["name"], "children": []})
        return {"executionResults": [{"success": True} for _ in p["newClassificationItems"]]}

    def _SetClassificationsOfElements(self, p):
        for x in p["elementClassifications"]:
            c = x["classificationId"]
            self.clasificaciones[(x["elementId"]["guid"], c["classificationSystemId"]["guid"])] = c["classificationItemId"]["guid"]
        return {"executionResults": [{"success": True} for _ in p["elementClassifications"]]}

    def items_planos(self, sistema):
        pila, salida = list(self.sistemas[sistema]["items"]), []
        while pila:
            i = pila.pop()
            salida.append(i)
            pila.extend(i["children"])
        return salida

    def atiende_api(self, comando, p):
        if comando == "API.GetAllClassificationSystems":
            return {"classificationSystems": [{"classificationSystemId": {"guid": g}, "name": x["name"]}
                                              for g, x in self.sistemas.items()]}
        if comando == "API.GetAllClassificationsInSystem":
            def nodo(i):
                return {"classificationItem": {"classificationItemId": {"guid": i["guid"]}, "id": i["id"], "name": i["name"],
                                               "children": [nodo(h) for h in i["children"]]}}
            return {"classificationItems": [nodo(i) for i in self.sistemas[p["classificationSystemId"]["guid"]]["items"]]}
        raise AssertionError(f"comando de la API no simulado: {comando}")
