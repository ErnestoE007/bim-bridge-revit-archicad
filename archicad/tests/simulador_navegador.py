"""Mapa del Proyecto y Mapa de Vistas de un Archicad simulado, con lo medido en P16, P16b y P16c:
- Clonar un elemento del Mapa del Proyecto crea una vista con el mismo nombre y escala 1:100; renombrar el clon no
  cambia el original. GetViewSettings y SetViewSettings solo valen para vistas (los elementos del Mapa del Proyecto
  responden «probably it's not a view»).
- CreateSections y DeleteElements fallan si la ventana activa no es una planta.
- CreateWorksheets falla si ya hay una hoja con ese ID de referencia, y ni las hojas ni sus clones se pueden borrar.
- Una sección mira a la izquierda de inicio → fin (no se simula lo que corta).
"""
import copy
import json
import uuid

# Lo que devolvió GetDetailsOfElements en P17 (Archicad 29, Tapir 1.7.1). Líneas, arcos y tramas no cumplen el esquema
# publicado de Tapir: quien los relee tiene que hacerlo sin validar la respuesta.
DETALLES_P17 = json.loads(r'''{"Text": {"type": "Text", "floorIndex": 0, "layerIndex": 42, "drawIndex": 10, "id": "", "details": {"position": {"x": 1, "y": 9}, "angle": 0, "height": 3.5, "pen": 86, "justification": "Left", "zCoordinate": 0, "style": {"penIndex": 86, "fontIndex": 156, "bold": true, "italic": false, "underline": false, "justification": "Left", "height": 3.5, "spacing": -1, "angle": 0, "effectStrikeout": false, "effectSuperscript": false, "effectSubscript": false, "effectProtected": false, "widthFactor": 1, "charSpaceFactor": 1, "fixedSize": true, "usedContour": false, "usedFill": false, "contourPenIndex": 65, "fillPenIndex": -1, "anchor": "LeftTop", "fixedAngle": false, "contourOffset": 0, "flipEnabled": true, "textFrameShape": "Rectangle", "textFrameSizeFixed": false, "textFrameFixedWidth": 20, "textFrameFixedHeight": 4, "lineCount": 1, "boxWidth": 25.7883, "boxHeight": 5.50001}, "text": "P17 TEXTO", "paragraphCount": 1, "runs": [{"text": "P17 TEXTO", "penIndex": 86, "fontIndex": 156, "bold": true, "italic": false, "underline": false, "heightOverride": 3.5, "effectStrikeout": false, "effectSuperscript": false, "effectSubscript": false, "effectProtected": false}]}}, "Label": {"type": "Label", "floorIndex": 0, "layerIndex": 7, "drawIndex": 10, "id": "", "details": {"libPart": {"name": "", "parentUnID": {"guid": "00000000-0000-0000-0000-000000000000"}, "ownUnID": {"guid": "00000000-0000-0000-0000-000000000000"}}, "ownerElementId": {"guid": "D046EE6D-0DE7-4F6D-B5F1-FA43C89457C9"}, "ownerElementType": "Door", "begCoordinate": {"x": 3, "y": 0.125}, "midCoordinate": {"x": 4, "y": 1.125}, "endCoordinate": {"x": 5, "y": 1.125}, "hasLeaderLine": true, "labelClass": "Text", "leaderLine": {"penIndex": 85, "lineTypeId": {"guid": "28A7C677-9234-418F-9E4D-D10C22581DF6"}, "contourOffset": 0, "framed": false, "hasLeaderLine": true, "anchorPoint": "Middle", "leaderShape": "Splinear", "squareRootAngle": 1.047197551, "arrowType": "FullArrow15", "arrowVisible": true, "arrowPenIndex": 45, "arrowSize": 2, "hideWithBaseElem": true, "begCoordinate": {"x": 3, "y": 0.125}, "midCoordinate": {"x": 4, "y": 1.125}, "endCoordinate": {"x": 5, "y": 1.125}}, "style": {"penIndex": 76, "fontIndex": 156, "bold": false, "italic": false, "underline": false, "justification": "Left", "height": 3, "spacing": -1, "angle": 0, "effectStrikeout": false, "effectSuperscript": false, "effectSubscript": false, "effectProtected": false, "widthFactor": 1, "charSpaceFactor": 1, "fixedSize": true, "usedContour": false, "usedFill": false, "contourPenIndex": 85, "fillPenIndex": -1, "anchor": "LeftMiddle", "fixedAngle": false, "contourOffset": 0, "flipEnabled": true, "textFrameShape": "Rectangle", "textFrameSizeFixed": false, "textFrameFixedWidth": 20, "textFrameFixedHeight": 4, "lineCount": 1, "boxWidth": 13.496, "boxHeight": 4.71429}, "text": "P17 P1", "paragraphCount": 1, "runs": [{"text": "P17 P1", "penIndex": 76, "fontIndex": 156, "bold": false, "italic": false, "underline": false, "heightOverride": 3, "effectStrikeout": false, "effectSuperscript": false, "effectSubscript": false, "effectProtected": false}]}}, "Line": {"type": "Line", "floorIndex": 0, "layerIndex": 44, "drawIndex": 9, "id": "", "details": {"begCoordinate": {"x": 0, "y": 10}, "endCoordinate": {"x": 2, "y": 10}, "roomSeparator": false, "linePenIndex": 62, "lineTypeId": {"guid": "28A7C677-9234-418F-9E4D-D10C22581DF6"}, "zCoordinate": 0}}, "Arc": {"type": "Arc", "floorIndex": 0, "layerIndex": 44, "drawIndex": 9, "id": "", "details": {"origin": {"x": 0, "y": 10}, "radius": 0.9, "angle": 0, "ratio": 1, "begAngle": 0, "endAngle": 1.570796327, "reflected": false, "roomSeparator": false, "linePenIndex": 62, "lineTypeId": {"guid": "28A7C677-9234-418F-9E4D-D10C22581DF6"}, "zCoordinate": 0}}, "Hatch": {"type": "Hatch", "floorIndex": 0, "layerIndex": 44, "drawIndex": 6, "id": "TRAM - 001", "details": {"coordinates": [{"x": 3, "y": 10}, {"x": 3.5, "y": 10}, {"x": 3.5, "y": 10.25}, {"x": 3, "y": 10.25}, {"x": 3, "y": 10}], "holes": [], "contourPenIndex": 2, "fillPenIndex": 82, "fillBackgroundPenIndex": -1, "fillId": {"guid": "3C9214D0-F26B-423A-BC3F-C01A7D06A186"}, "buildingMaterialId": {"guid": "00000000-0000-0000-0000-000000000000"}, "roomSpecial": 0, "showArea": true, "zCoordinate": 0}}}''')


def _guid():
    return str(uuid.uuid4()).upper()


def _ajustes():
    """Lo que devuelve GetViewSettings de verdad (P16d), con renovationFilterGuid como objeto."""
    return {"modelViewOptions": "03 Plantas", "layerCombination": "", "dimensionStyle": "Metros",
            "penSetName": "03 Arquitectura 100", "graphicOverrideCombination": "Sin Sobrescrituras", "drawingScale": 100,
            "saveZoom": True, "ignoreSavedZoom": True, "zoom": {"xMin": -30.0, "yMin": -22.0, "xMax": 52.0, "yMax": 44.0},
            "rotation": 0, "structureDisplay": "EntireStructure",
            "renovationFilterGuid": {"guid": "424C0D3E-80A6-4BFB-B006-5E68E5557776"}, "d3styleName": "",
            "renderingSceneName": "", "usePhotoRendering": False}


class SimuladorNavegador:
    def __init__(self, pisos):
        self.pisos = pisos               # () -> lista de GetStories
        self.items = {}                  # guid -> dict
        self.secciones = {}              # guid del corte -> {datos, item}
        self.raiz_proyecto = self._nuevo("ProjectItem", "Proyecto", None, "proyecto")
        self.carpeta_secciones = self._nuevo("UndefinedItem", "Secciones", self.raiz_proyecto, "proyecto")
        self.carpeta_hojas = self._nuevo("UndefinedItem", "Hojas de trabajo", self.raiz_proyecto, "proyecto")
        # P16e: la raíz del Mapa de Vistas («???») envuelve la carpeta del proyecto, donde va lo que se crea sin padre.
        self.raiz_mapa_vistas = self._nuevo("FolderItem", "???", None, "vistas")
        self.raiz_vistas = self._nuevo("FolderItem", "Caso Patrón", self.raiz_mapa_vistas, "vistas")
        self.ventana = "StoryItem"
        self.ventana_db = "piso:0"      # dónde crea y borra Archicad: la base de datos de la ventana activa
        self.dibujos = {}               # guid -> {"tipo", "db", "datos"}: textos, etiquetas, líneas, arcos, tramas y dibujos
        # Libro de Planos como el del Caso Patrón (P18): raíz → libro → Másteres.
        self.raiz_libro = self._nuevo("UndefinedItem", "LAYUOT MAP ROOT", None, "libro")
        self.libro = self._nuevo("BookItem", "Caso Patrón", self.raiz_libro, "libro")
        masteres = self._nuevo("MasterFolderItem", "Másteres", self.libro, "libro")
        for nombre in ("A1 Horizontal", "A2 Horizontal", "A3 Horizontal", "A4 Vertical"):
            self._nuevo("MasterLayoutItem", nombre, masteres, "libro")
        self.planos = {}                # GUID de base de datos -> guid del LayoutItem
        self._pisos_hechos = set()

    def _nuevo(self, tipo, nombre, padre, mapa, **extra):
        g = _guid()
        self.items[g] = {"guid": g, "type": tipo, "name": nombre, "parent": padre, "mapa": mapa, "uiId": "",
                         "prefix": "", "settings": None, "source": None, **extra}
        return g

    def _sincronizar_pisos(self):
        """Como Archicad: un elemento del Mapa del Proyecto por piso, con el nombre que el piso tenga ahora."""
        for s in self.pisos():
            clave = int(s["index"])
            if clave not in self._pisos_hechos:
                self._pisos_hechos.add(clave)
                self._nuevo("StoryItem", s["name"], self.raiz_proyecto, "proyecto", prefix=str(clave), uiId=f"{clave}.")
            else:
                for i in self.items.values():
                    if i["type"] == "StoryItem" and i["mapa"] == "proyecto" and i["prefix"] == str(clave):
                        i["name"] = s["name"]

    def hijos(self, g):
        return [i for i in self.items.values() if i["parent"] == g]

    def _nodo(self, g):
        i = self.items[g]
        n = {"type": i["type"], "name": i["name"], "navigatorItemId": {"guid": g}, "prefix": i["prefix"], "uiId": i["uiId"],
             "customUiId": False, "customName": False, "isIndependent": i["type"] in ("WorksheetDrawingItem", "DetailDrawingItem")}
        if i["source"]:
            n["sourceNavigatorItemId"] = {"guid": i["source"]}
        hijos = self.hijos(g)
        if hijos:
            n["children"] = [{"navigatorItem": self._nodo(h["guid"])} for h in hijos]
        return n

    def vistas(self):
        return [i for i in self.items.values() if i["mapa"] == "vistas" and i["type"] != "FolderItem"]

    @staticmethod
    def _err(texto):
        return {"error": {"code": -1, "message": texto}}

    # --- comandos ---------------------------------------------------------------------------
    def atiende(self, comando, p):
        metodo = getattr(self, "_" + comando, None)
        if metodo is None:
            return None
        self._sincronizar_pisos()
        return metodo(p or {})

    def _GetNavigatorItemTree(self, p):
        raiz = {"ProjectMap": self.raiz_proyecto, "LayoutBook": self.raiz_libro}.get(p["navigatorMapId"], self.raiz_mapa_vistas)
        return {"navigatorItemTree": self._nodo(raiz)}

    # --- Libro de Planos (P18) ---------------------------------------------------------------------------
    ESQUEMA_CAJETIN = [("3215708B-26CC-42FF-A613-06A9B35AA5FB", "Estado"), ("BA896E94-CCC8-4B57-B621-5CAC263BD1CA", "Código de Estado"),
                       ("E0EA49FB-557E-4251-872F-9BA0A9184735", "Comentar"), ("E843409F-07EA-409B-BC5C-65E3BFB93F61", "Modificado por"),
                       ("44AE6114-C813-422D-88CC-BA6725F3362C", "Comprobado por"), ("6FEC55BD-111C-4894-9884-44CAA73BCE70", "Aprobado por")]

    def _CreateLayoutSubset(self, p):
        salida = []
        for d in p["subsetsData"]:
            padre = d.get("parentNavigatorItemId", {}).get("guid", self.libro)
            self._nuevo("SubSetItem", d["name"], padre, "libro")
            # Como Archicad 29 + Tapir 1.7.1: lo crea pero no sabe decir cuál es.
            salida.append({"error": {"code": -2130313215, "message": "Subset created but could not resolve its navigator item id."}})
        return {"navigatorItems": salida}

    def _CreateLayout(self, p):
        salida = []
        for d in p["layoutsData"]:
            maestro = d.get("masterNavigatorItemId", {}).get("guid")
            if maestro is None and not d.get("masterLayoutName"):
                salida.append(self._err("masterLayoutName or masterNavigatorItemId is required"))
                continue
            padre = d.get("parentNavigatorItemId", {}).get("guid", self.libro)
            db = _guid()
            ajustes = {"leftMargin": 0, "topMargin": 0, "rightMargin": 0, "bottomMargin": 0, "customLayoutNumber": "",
                       "customLayoutNumbering": False, "doNotIncludeInNumbering": False, "displayMasterLayoutBelow": False,
                       **d.get("layoutParameters", {})}
            g = self._nuevo("LayoutItem", d["layoutName"], padre, "libro", uiId=ajustes.get("customLayoutNumber", ""),
                            db=db, ajustes=ajustes, datos_cajetin={}, maestro=maestro)
            self.planos[db] = g
            salida.append({"databaseId": {"guid": db}})
        return {"databases": salida}

    def _GetDatabaseIdFromNavigatorItemId(self, p):
        salida = []
        for n in p["navigatorItemIds"]:
            i = self.items.get(n["navigatorItemId"]["guid"])
            salida.append({"databaseId": {"guid": i["db"]}} if i is not None and i.get("db") else self._err("No database"))
        return {"databases": salida}

    def _GetLayoutCustomScheme(self, p):
        return {"customScheme": [{"customSchemeKey": k, "customSchemeName": n} for k, n in self.ESQUEMA_CAJETIN]}

    def _plano(self, d):
        g = self.planos.get(d.get("layoutDatabaseId", d.get("databaseId", {})).get("guid", ""))
        if g is None and "layoutNavigatorItemId" in d:
            g = d["layoutNavigatorItemId"]["guid"]
        return self.items.get(g) if g else None

    def _SetLayoutSettings(self, p):
        salida = []
        nombres = dict(self.ESQUEMA_CAJETIN)
        for d in p["layoutsData"]:
            i = self._plano(d)
            if i is None:
                salida.append({"success": False, "error": {"code": -1, "message": "Layout not found"}})
                continue
            if "horizontalSize" in d or "verticalSize" in d:
                salida.append({"success": False, "error": {"code": -1, "message": "Size can only be changed on master layouts."}})
                continue
            for k, v in d.items():
                if k == "layoutName":
                    i["name"] = v
                elif k == "customData":
                    for c in v:
                        i["datos_cajetin"][c["customSchemeKey"]] = {**c, "customSchemeName": nombres.get(c["customSchemeKey"], "")}
                elif k not in ("layoutDatabaseId", "layoutNavigatorItemId"):
                    i["ajustes"][k] = v
            i["uiId"] = i["ajustes"].get("customLayoutNumber", "")
            salida.append({"success": True})
        return {"executionResults": salida}

    def _GetLayoutSettings(self, p):
        salida = []
        for d in p["layoutDatabaseIds"]:
            i = self._plano(d) if "databaseId" in d else self.items.get(d.get("navigatorItemId", {}).get("guid", ""))
            numero = i["ajustes"].get("customLayoutNumber", "")
            s = {"layoutName": f"{numero} {i['name']}".strip(), **i["ajustes"]}
            if i["datos_cajetin"]:
                s["customData"] = list(i["datos_cajetin"].values())
            salida.append(s)
        return {"layoutSettings": salida}

    def _CreateDrawings(self, p):
        """P18c: el recorte va en coordenadas del Plano. El origen de la vista no cae en position: queda desplazado
        según la vista (en el Caso Patrón, 15,40 × 3,29 m de modelo en las plantas), como en Archicad 29."""
        salida = []
        for d in p["drawingsData"]:
            plano = self.planos.get(d.get("layoutDatabaseId", {}).get("guid", ""))
            vista = self.items.get(d["navigatorItemId"]["guid"])
            if plano is None or vista is None:
                salida.append(self._err("Failed to create drawing"))
                continue
            pos = dict(d["position"])
            recorte = d.get("clipPolygon")
            if recorte:
                xs, ys = [q["x"] for q in recorte], [q["y"] for q in recorte]
                escala = float(d.get("drawingScale", 100))
                pos = {"x": round(pos["x"] + 15.4 / escala, 9), "y": round(pos["y"] + 3.29 / escala, 9)}
                caja = {"xMin": min(xs), "yMin": min(ys), "xMax": max(xs), "yMax": max(ys)}
            else:
                caja = {"xMin": pos["x"], "yMin": pos["y"], "xMax": pos["x"] + 0.3, "yMax": pos["y"] + 0.2}
            g = _guid()
            self.dibujos[g] = {"tipo": "Drawing", "db": "db:" + self.items[plano]["db"],
                               "datos": {**d, "pos": pos, "bounds": caja}}
            salida.append({"elementId": {"guid": g}})
        return {"elements": salida}

    def detalle_plano(self, g):
        d = self.dibujos[g]["datos"]
        det = {"pos": d["pos"], "angle": d.get("angle", 0), "ratio": 1, "drawingScale": 1 / float(d.get("drawingScale", 100)),
               "modelOffset": {"x": 0, "y": 0}, "isCutWithFrame": bool(d.get("clipPolygon")),
               "navigatorItemId": d["navigatorItemId"], "bounds": d["bounds"], "nameType": "CustomName",
               "customName": d.get("name", ""), "numberingType": d.get("numberingType", "ByViewId"), "isInNumbering": True,
               "titleLibraryPartIndex": 32, "titleElementId": {"guid": "C7C51D58-9EDA-48EC-AE5E-30AB82D48989"}}
        if d.get("titleLibraryPartIndex", 32) < 1:      # P19: -1 quita el título y se relee como 0
            det["titleLibraryPartIndex"] = 0
            del det["titleElementId"]
        if d.get("clipPolygon"):
            det["clipPolygon"] = d["clipPolygon"] + d["clipPolygon"][:1]
        if d.get("customNumber"):
            det["customNumber"] = d["customNumber"]
        return {"type": "Drawing", "floorIndex": 0, "layerIndex": 48, "drawIndex": 5, "id": "", "details": det}

    def _CreateViewMapFolder(self, p):
        padre = p.get("parentNavigatorItemId", {}).get("guid", self.raiz_vistas)
        nombre, n = p["folderName"], 0
        while any(h["name"] == nombre for h in self.hijos(padre)):  # Archicad no repite nombres: «Revit (1)»…
            n += 1
            nombre = f"{p['folderName']} ({n})"
        return {"navigatorItemId": {"guid": self._nuevo("FolderItem", nombre, padre, "vistas")}}

    def _CloneProjectMapItemToViewMap(self, p):
        salida = []
        for v in p["viewsData"]:
            origen = self.items.get(v["navigatorItemId"]["guid"])
            if origen is None or origen["mapa"] != "proyecto":
                salida.append(self._err("Failed to clone"))
                continue
            padre = v.get("parentNavigatorItemId", {}).get("guid", self.raiz_vistas)
            g = self._nuevo(origen["type"], origen["name"], padre, "vistas", source=origen["guid"], uiId=origen["uiId"],
                            settings=_ajustes())
            salida.append({"navigatorItemId": {"guid": g}})
        return {"navigatorItems": salida}

    def _RenameNavigatorItem(self, p):
        i = self.items.get(p["navigatorItemId"]["guid"])
        if i is None:
            return {"success": False, "error": {"code": -1, "message": "Failed to rename"}}
        if "newName" in p:
            i["name"] = p["newName"]
        return {"success": True}

    def _GetViewSettings(self, p):
        salida = []
        for n in p["navigatorItemIds"]:
            i = self.items.get(n["navigatorItemId"]["guid"])
            if i is None or i["settings"] is None:
                salida.append(self._err("Failed to get view settings from the navigator item, probably it's not a view"))
            else:
                salida.append(dict(i["settings"]))
        return {"viewSettings": salida}

    def _SetViewSettings(self, p):
        salida = []
        for n in p["navigatorItemIdsWithViewSettings"]:
            i = self.items.get(n["navigatorItemId"]["guid"])
            if i is None or i["settings"] is None:
                salida.append({"success": False, "error": {"code": -1, "message": "not a view"}})
            else:
                i["settings"].update(n["viewSettings"])
                salida.append({"success": True})
        return {"executionResults": salida}

    def _ChangeWindow(self, p):
        if p.get("windowType") == "Layout":
            g = self.planos.get(p.get("databaseId", {}).get("guid", ""))
            if g is None:
                return {"success": False, "error": {"code": -1, "message": "Failed to change window"}}
            self.ventana, self.ventana_db = "LayoutItem", "db:" + self.items[g]["db"]
            return {"success": True}
        i = self.items.get(p.get("navigatorItemId", {}).get("guid", ""))
        if i is None:
            return {"success": False, "error": {"code": -1, "message": "Failed to change window"}}
        self.ventana = i["type"]
        origen = self.items.get(i["source"]) if i["source"] else i
        if origen["type"] == "StoryItem":
            self.ventana_db = "piso:" + origen["prefix"]
        elif origen["type"] == "SectionItem":
            self.ventana_db = "db:" + origen["corte"]
        else:
            self.ventana_db = "db:" + origen["guid"]
        return {"success": True}

    # --- dibujo 2D en la ventana activa (P17) ---------------------------------------------------------
    def _crear_dibujos(self, tipo, lista):
        salida = []
        for d in lista:
            if tipo == "Label" and not (d.get("text") or d.get("runs")):
                salida.append(self._err("Missing 'text' (or 'runs') parameter"))
                continue
            g = _guid()
            db = self.ventana_db
            piso = d.get("floorIndex", d.get("floorInd"))
            if piso is not None and db.startswith("piso:"):
                db = f"piso:{int(piso)}"
            self.dibujos[g] = {"tipo": tipo, "db": db, "datos": dict(d)}
            salida.append({"elementId": {"guid": g}})
        return {"elements": salida}

    def _CreateTexts(self, p):
        return self._crear_dibujos("Text", p["textsData"])

    def _CreateLabels(self, p):
        return self._crear_dibujos("Label", p["labelsData"])

    def _CreateLineElements(self, p):
        return self._crear_dibujos("Line", p["linesData"])

    def _CreateArcs(self, p):
        return self._crear_dibujos("Arc", p["arcsData"])

    def _CreateHatches(self, p):
        return self._crear_dibujos("Hatch", p["hatchesData"])

    def detalle_dibujo(self, g):
        e = self.dibujos[g]
        if e["tipo"] == "Drawing":
            return self.detalle_plano(g)
        d = e["datos"]
        salida = copy.deepcopy(DETALLES_P17[e["tipo"]])
        det = salida["details"]
        if e["tipo"] == "Text":
            det["position"] = {"x": d["coordinate"]["x"], "y": d["coordinate"]["y"]}
            det["text"] = det["runs"][0]["text"] = d["text"]
        elif e["tipo"] == "Line":
            det.update(begCoordinate=d["begCoordinate"], endCoordinate=d["endCoordinate"])
        elif e["tipo"] == "Arc":
            det.update(origin=d["origin"], radius=d["radius"], begAngle=d["begAngle"], endAngle=d["endAngle"])
        elif e["tipo"] == "Hatch":
            det["coordinates"] = d["coordinates"] + d["coordinates"][:1]
        elif e["tipo"] == "Label":
            det["text"] = det["runs"][0]["text"] = d["text"]
        return salida

    def borrar_dibujos(self, guids):
        """Archicad solo borra lo que está en la ventana activa; lo demás falla."""
        hechos = []
        for g in guids:
            e = self.dibujos.get(g)
            if e is not None and e["db"] == self.ventana_db:
                del self.dibujos[g]
                hechos.append(g)
        return hechos

    def _CreateSections(self, p):
        salida = []
        for d in p["sectionsData"]:
            if self.ventana != "StoryItem":
                salida.append(self._err("Failed to create section."))
                continue
            g = _guid()
            numero = len(self.secciones) + 1
            item = self._nuevo("SectionItem", d.get("name", f"Sección {numero}"), self.carpeta_secciones, "proyecto",
                               uiId=f"S-{numero:02d}", corte=g)
            self.secciones[g] = {"datos": dict(d), "item": item}
            salida.append({"elementId": {"guid": g}})
        return {"elements": salida}

    def _CreateWorksheets(self, p):
        salida = []
        for d in p["worksheetsData"]:
            if any(i["type"] == "WorksheetDrawingItem" and i["uiId"] == d["referenceId"] for i in self.items.values()):
                salida.append(self._err("Failed to create worksheet database"))
                continue
            self._nuevo("WorksheetDrawingItem", d["name"], self.carpeta_hojas, "proyecto", uiId=d["referenceId"])
            salida.append({"databaseId": {"guid": _guid()}})
        return {"databases": salida}

    def _borrar(self, g):
        for h in self.hijos(g):
            self._borrar(h["guid"])
        for clon in [i for i in self.items.values() if i["source"] == g]:
            self._borrar(clon["guid"])
        self.items.pop(g, None)

    def _DeleteNavigatorItems(self, p):
        salida = []
        for n in p["navigatorItemIds"]:
            i = self.items.get(n["navigatorItemId"]["guid"])
            if i is None or i["type"] in ("WorksheetDrawingItem", "DetailDrawingItem") or i["mapa"] == "proyecto":
                salida.append({"success": False, "error": {"code": -1, "message": "Failed to delete navigator item."}})
                continue
            self._borrar(i["guid"])
            salida.append({"success": True})
        return {"executionResults": salida}

    def borrar_elementos(self, guids):
        """Lo que DeleteElements hace con las secciones; None si la ventana no deja borrar."""
        # Los textos, líneas y tramas sí se borran en su ventana (P17); lo demás solo con una planta delante.
        if self.ventana != "StoryItem" and any(g not in self.dibujos for g in guids):
            return False
        for g in guids:
            if (s := self.secciones.pop(g, None)) is not None:
                self._borrar(s["item"])
                # Con la sección se va lo que estaba dibujado dentro.
                self.dibujos = {k: e for k, e in self.dibujos.items() if e["db"] != "db:" + g}
        return True
