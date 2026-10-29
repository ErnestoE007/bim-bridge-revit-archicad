"""Mapa del Proyecto y Mapa de Vistas de un Archicad simulado, con lo medido en P16, P16b y P16c:
- Clonar un elemento del Mapa del Proyecto crea una vista con el mismo nombre y escala 1:100; renombrar el clon no
  cambia el original. GetViewSettings y SetViewSettings solo valen para vistas (los elementos del Mapa del Proyecto
  responden «probably it's not a view»).
- CreateSections y DeleteElements fallan si la ventana activa no es una planta.
- CreateWorksheets falla si ya hay una hoja con ese ID de referencia, y ni las hojas ni sus clones se pueden borrar.
- Una sección mira a la izquierda de inicio → fin (no se simula lo que corta).
"""
import uuid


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
        self._pisos_hechos = set()

    def _nuevo(self, tipo, nombre, padre, mapa, **extra):
        g = _guid()
        self.items[g] = {"guid": g, "type": tipo, "name": nombre, "parent": padre, "mapa": mapa, "uiId": "",
                         "prefix": "", "settings": None, "source": None, **extra}
        return g

    def _sincronizar_pisos(self):
        for s in self.pisos():
            clave = int(s["index"])
            if clave not in self._pisos_hechos:
                self._pisos_hechos.add(clave)
                self._nuevo("StoryItem", s["name"], self.raiz_proyecto, "proyecto", prefix=str(clave), uiId=f"{clave}.")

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
        raiz = self.raiz_proyecto if p["navigatorMapId"] == "ProjectMap" else self.raiz_mapa_vistas
        return {"navigatorItemTree": self._nodo(raiz)}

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
        i = self.items.get(p.get("navigatorItemId", {}).get("guid", ""))
        if i is None:
            return {"success": False, "error": {"code": -1, "message": "Failed to change window"}}
        self.ventana = i["type"]
        return {"success": True}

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
        if self.ventana != "StoryItem":
            return False
        for g in guids:
            if (s := self.secciones.pop(g, None)) is not None:
                self._borrar(s["item"])
        return True
