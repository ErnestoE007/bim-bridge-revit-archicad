"""La importación completa (pisos, ubicación, información del proyecto, atributos, muros, aberturas, losas, cubiertas
y estructura)
en dos tiempos:
`preparar` lee el paquete y Archicad y dice qué cambiaría; `importar` lo aplica por etapas, con avance
y posibilidad de cancelar entre etapas. Lo usa la paleta "Importar desde Revit".
"""
from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import (aberturas, anotaciones, armaduras, atributos, capas, eliminados, escaleras, estructura, ifc, info_proyecto, instalaciones, losas, mobiliario, muros,
               opciones, pisos, planos, propiedades, tablas, terreno, ubicacion, vinculos, vistas, zonas)
from .configuracion import Configuracion, cargar_configuracion
from .contrato import Paquete, carpeta_de_archivos, leer_paquete, validar_paquete
from .errores import ErrorArchicad, ErrorBimBridge
from .estado_mapeo import EstadoMapeo
from .informe import UMBRAL_CANTIDAD, Informe

ETAPAS = ("Pisos", "Ubicación", "Información del proyecto", "Atributos", "Muros", aberturas.ETIQUETA, losas.ETIQUETA,
          estructura.ETIQUETA, escaleras.ETIQUETA, zonas.ETIQUETA, mobiliario.ETIQUETA, instalaciones.ETIQUETA,
          terreno.ETIQUETA, eliminados.ETIQUETA, ifc.ETIQUETA, armaduras.ETIQUETA, propiedades.ETIQUETA, opciones.ETIQUETA, vistas.ETIQUETA, anotaciones.ETIQUETA, planos.ETIQUETA,
          vinculos.ETIQUETA)


class PaqueteNoValido(ErrorBimBridge):
    """El paquete no se puede importar: no existe o no cumple el contrato."""

    def __init__(self, ruta: Path, problemas: list[str]):
        self.ruta = ruta
        self.problemas = problemas
        super().__init__(f"El paquete {ruta} no se puede importar:\n  - " + "\n  - ".join(problemas))


@dataclass
class Seccion:
    titulo: str
    lineas: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    bloqueos: list[str] = field(default_factory=list)


@dataclass
class Preparacion:
    ruta: Path
    paquete: Paquete
    requisitos: dict
    plan_pisos: pisos.PlanPisos
    omitidos: list[str]
    geo_actual: dict
    geo_payload: dict | None
    plan_info: info_proyecto.PlanInfo
    plan_atributos: atributos.PlanAtributos
    capas_necesarias: list[str]
    plan_muros: muros.PlanMuros = field(default_factory=muros.PlanMuros)
    plan_aberturas: aberturas.PlanAberturas = field(default_factory=aberturas.PlanAberturas)
    plan_losas: losas.PlanLosas = field(default_factory=losas.PlanLosas)
    plan_estructura: estructura.PlanEstructura = field(default_factory=estructura.PlanEstructura)
    plan_escaleras: escaleras.PlanEscaleras = field(default_factory=escaleras.PlanEscaleras)
    plan_zonas: zonas.PlanZonas = field(default_factory=zonas.PlanZonas)
    plan_mobiliario: mobiliario.PlanMobiliario = field(default_factory=mobiliario.PlanMobiliario)
    plan_instalaciones: mobiliario.PlanMobiliario = field(default_factory=mobiliario.PlanMobiliario)
    plan_terreno: terreno.PlanTerreno = field(default_factory=terreno.PlanTerreno)
    plan_propiedades: propiedades.PlanPropiedades = field(default_factory=propiedades.PlanPropiedades)
    plan_vistas: vistas.PlanVistas = field(default_factory=vistas.PlanVistas)
    plan_anotaciones: anotaciones.PlanAnotaciones = field(default_factory=anotaciones.PlanAnotaciones)
    plan_planos: planos.PlanPlanos = field(default_factory=planos.PlanPlanos)
    plan_opciones: opciones.PlanOpciones = field(default_factory=opciones.PlanOpciones)
    plan_vinculos: vinculos.PlanVinculos = field(default_factory=vinculos.PlanVinculos)
    plan_ifc: ifc.PlanIfc = field(default_factory=ifc.PlanIfc)
    plan_armaduras: armaduras.PlanArmaduras = field(default_factory=armaduras.PlanArmaduras)
    plan_eliminados: eliminados.PlanEliminados = field(default_factory=eliminados.PlanEliminados)
    proyecto: dict = field(default_factory=dict)        # GetProjectInfo (Teamwork o no)
    reservar: list[str] = field(default_factory=list)   # GUID que se van a cambiar: se reservan en Teamwork
    config: Configuracion | None = None
    # UniqueId de cada muro de Revit → GUID de su muro en Archicad. Lo llena la etapa de muros.
    guid_muros: dict[str, str] = field(default_factory=dict)
    # Qué elemento de Archicad salió de cada elemento de Revit (para no duplicar al repetir).
    estado: EstadoMapeo | None = None
    ruta_estado: Path | None = None

    @property
    def secciones(self) -> list[Seccion]:
        p = self.plan_pisos
        cambios_pisos = [c.describir() for c in p.cambios if c.accion != "sin-cambios"] + list(p.notas)
        avisos_pisos = list(p.avisos)
        if self.omitidos:
            avisos_pisos.append("No se crean (no son planta de edificio en Revit): " + ", ".join(self.omitidos))
        geo = ubicacion.diferencias(self.geo_actual, self.geo_payload) if self.geo_payload else []
        lineas_atributos = [linea for lineas in self.plan_atributos.describir().values() for linea in lineas]
        return [
            Seccion("Pisos", cambios_pisos, avisos_pisos, list(p.bloqueos)),
            Seccion("Ubicación", geo),
            Seccion("Información del proyecto", self.plan_info.describir()),
            Seccion("Atributos", lineas_atributos, list(self.plan_atributos.avisos)),
            Seccion("Muros", self.plan_muros.describir(), list(self.plan_muros.avisos)),
            Seccion(aberturas.ETIQUETA, self.plan_aberturas.describir(), list(self.plan_aberturas.avisos)),
            Seccion(losas.ETIQUETA, self.plan_losas.describir(), list(self.plan_losas.avisos)),
            Seccion(estructura.ETIQUETA, self.plan_estructura.describir(), list(self.plan_estructura.avisos)),
            Seccion(escaleras.ETIQUETA, self.plan_escaleras.describir(), list(self.plan_escaleras.avisos)),
            Seccion(zonas.ETIQUETA, self.plan_zonas.describir(), list(self.plan_zonas.avisos)),
            Seccion(mobiliario.ETIQUETA, self.plan_mobiliario.describir(), list(self.plan_mobiliario.avisos)),
            Seccion(instalaciones.ETIQUETA, self.plan_instalaciones.describir(), list(self.plan_instalaciones.avisos)),
            Seccion(terreno.ETIQUETA, self.plan_terreno.describir(), list(self.plan_terreno.avisos)),
            Seccion(eliminados.ETIQUETA, self.plan_eliminados.describir(), self.plan_eliminados.avisos),
            Seccion(ifc.ETIQUETA, self.plan_ifc.describir(), list(self.plan_ifc.avisos)),
            Seccion(armaduras.ETIQUETA, self.plan_armaduras.describir(), list(self.plan_armaduras.avisos)),
            Seccion(propiedades.ETIQUETA, self.plan_propiedades.describir(), list(self.plan_propiedades.avisos)),
            Seccion(opciones.ETIQUETA, self.plan_opciones.describir(), list(self.plan_opciones.avisos)),
            Seccion(vistas.ETIQUETA, self.plan_vistas.describir(), list(self.plan_vistas.avisos)),
            Seccion(anotaciones.ETIQUETA, self.plan_anotaciones.describir()),
            Seccion(planos.ETIQUETA, self.plan_planos.describir(), list(self.plan_planos.avisos)),
            Seccion(vinculos.ETIQUETA, self.plan_vinculos.describir(), self.plan_vinculos.avisos),
        ]

    @property
    def bloqueos(self) -> list[str]:
        return list(self.plan_pisos.bloqueos)

    @property
    def destructivo(self) -> list[str]:
        """Cambios sobre lo que ya hay en Archicad: exigen confirmación explícita."""
        p = self.plan_pisos
        lineas = [c.describir() for c in p.cambios if c.accion in ("renombrar", "mover", "renombrar-y-mover")]
        return lineas + list(p.avisos)

    @property
    def hay_cambios(self) -> bool:
        propias = ("Atributos", "Muros", aberturas.ETIQUETA, losas.ETIQUETA, estructura.ETIQUETA, escaleras.ETIQUETA,
                   zonas.ETIQUETA, mobiliario.ETIQUETA, instalaciones.ETIQUETA, terreno.ETIQUETA, ifc.ETIQUETA,
                   eliminados.ETIQUETA, propiedades.ETIQUETA, opciones.ETIQUETA, vistas.ETIQUETA, anotaciones.ETIQUETA, planos.ETIQUETA,
                   vinculos.ETIQUETA)
        return (any(s.lineas for s in self.secciones if s.titulo not in propias)
                or self.plan_atributos.hay_cambios or self.plan_muros.hay_cambios or self.plan_aberturas.hay_cambios
                or self.plan_losas.hay_cambios or self.plan_estructura.hay_cambios or self.plan_escaleras.hay_cambios
                or self.plan_zonas.hay_cambios or self.plan_mobiliario.hay_cambios or self.plan_instalaciones.hay_cambios
                or self.plan_terreno.hay_cambios or self.plan_ifc.hay_cambios or self.plan_armaduras.hay_cambios or bool(self.plan_eliminados.elementos) or self.plan_vistas.hay_cambios or bool(self.plan_opciones.opciones)
                or self.plan_anotaciones.hay_cambios or self.plan_planos.hay_cambios or bool(self.plan_vinculos.pendientes))

    @property
    def resumen_manifiesto(self) -> dict[str, str]:
        m = self.paquete.manifest
        modelo = self.paquete.model
        elementos = modelo.get("elements") or {}
        plantas = sum(1 for n in modelo.get("levels", []) if n.get("isBuildingStory"))
        return {
            "Archivo de Revit": m["source"]["fileName"],
            "Exportado": m.get("exportedAt", "")[:16].replace("T", " "),
            "Revit": str(m.get("revit", {}).get("versionNumber", "")),
            "Origen": {"projectBasePoint": "punto base de proyecto", "surveyPoint": "punto de reconocimiento",
                       "internalOrigin": "origen interno"}.get(m.get("coordinateOrigin", ""), m.get("coordinateOrigin", "")),
            "Contenido": f"{plantas} plantas · {len(modelo.get('types', []))} tipos · {len(modelo.get('materials', []))} materiales"
                         f" · {len(elementos.get('walls', []))} muros · {len(elementos.get('doors', []))} puertas"
                         f" · {len(elementos.get('windows', []))} ventanas · {len(elementos.get('openings', []))} huecos"
                         f" · {len(elementos.get('floors', []))} losas · {len(elementos.get('ceilings', []))} cielos rasos"
                         f" · {len(elementos.get('roofs', []))} cubiertas · {len(elementos.get('columns', []))} pilares"
                         f" · {len(elementos.get('beams', []))} vigas · {len(elementos.get('foundations', []))} cimentaciones"
                         f" · {len(elementos.get('stairs', []))} escaleras · {len(elementos.get('railings', []))} barandillas"
                         f" · {len(elementos.get('rooms', []))} habitaciones"
                         f" · {len(elementos.get('familyInstances', [])) + len(elementos.get('genericForms', []))} muebles y familias"
                         f" · {len(elementos.get('mep', []))} tuberías y conductos"
                         f" · {len(elementos.get('topography', []))} terrenos"
                         f" · {len(modelo.get('parameterDefinitions', []))} parámetros"
                         f" · {len((self.paquete.archivos.get('views.json') or {}).get('views', []))} vistas"
                         f" · {len((self.paquete.archivos.get('sheets.json') or {}).get('sheets', []))} planos",
        }


def leer_paquete_valido(ruta: Path) -> Paquete:
    if not ruta.exists():
        raise PaqueteNoValido(ruta, ["no existe"])
    paquete = leer_paquete(ruta)
    validacion = validar_paquete(paquete)
    if not validacion.es_valido:
        raise PaqueteNoValido(ruta, [f"{archivo} · {p}" for archivo, ps in validacion.problemas_por_archivo.items() for p in ps])
    return paquete


def ruta_estado(carpeta: Path, documento: str, proyecto: dict) -> Path:
    """mapping_state.json de este proyecto de Revit en este proyecto de Archicad."""
    lugar = proyecto.get("projectPath") or proyecto.get("projectLocation") or "sin guardar"
    nombre = re.sub(r"[^\w\- ]", "_", proyecto.get("projectName") or "Sin título").strip() or "Sin título"
    marca = hashlib.sha256(lugar.encode("utf-8")).hexdigest()[:8]
    return carpeta / f"{documento} · {nombre} {marca}.mapping_state.json"


def preparar(c, ruta: Path, config: Configuracion | None = None, carpeta_estado: Path | None = None,
             pisos_del_anfitrion: bool = False) -> Preparacion:
    """Lee el paquete y el estado de Archicad. No cambia nada. Con `carpeta_estado`, recuerda qué se importó
    antes para actualizar en lugar de duplicar."""
    paquete = leer_paquete_valido(ruta)
    config = config or cargar_configuracion()
    modelo = paquete.model
    requisitos = c.comprobar_requisitos()

    planificar_pisos = pisos.planificar_vinculo if pisos_del_anfitrion else pisos.planificar
    plan_pisos = planificar_pisos(c.tapir("GetStories")["stories"], modelo["levels"])
    omitidos = [n["name"] for n in modelo["levels"] if not n.get("isBuildingStory")]
    geo_actual = c.tapir("GetGeoLocation")
    geo_payload = ubicacion.payload_geolocalizacion(modelo["location"])
    plan_info = info_proyecto.planificar(c.tapir("GetProjectInfoFields")["fields"], modelo["project"])

    cabeceras = atributos.leer_cabeceras(c)
    existentes = atributos.Existentes.desde_cabeceras(cabeceras)
    nombres = [t["name"] for t in modelo.get("types", [])]
    candidatos = nombres + [f"{n} ({u})" for n in nombres for u in atributos.NOMBRE_USO.values()]
    prefijo = config.materials.get("namePrefix", "")
    candidatos += [prefijo + n for n in candidatos]
    candidatos += [n + atributos.SUFIJO_INVERTIDO for n in candidatos]
    existentes.capas_compuesto = atributos.leer_capas_compuestos(c, cabeceras, candidatos)
    plan_atributos = atributos.planificar(modelo, paquete.manifest, config, existentes)
    atributos.filtrar_completar(c, plan_atributos)
    capas_necesarias, _ = atributos.capas_del_modelo(modelo, paquete.manifest, config)

    documento = paquete.manifest["source"]["documentUniqueId"]
    estado, destino = None, None
    if carpeta_estado is not None:
        destino = ruta_estado(carpeta_estado, documento, c.tapir("GetProjectInfo"))
        estado = EstadoMapeo.cargar(destino, documento)
    if estado is not None:
        info_proyecto.quitar_ya_creados(plan_info, estado)
    if estado and estado.entradas:
        # GetElementsByType solo ve la ventana de delante: con un Plano o un Alzado delante, lo ya importado parecería
        # borrado y se intentaría crear otra vez (y fallaría). Se pone una planta delante antes de mirar qué sigue vivo.
        vistas.abrir_planta(c)
    plan_muros = muros.PlanMuros()
    if (modelo.get("elements") or {}).get("walls"):
        plan_muros = muros.planificar(modelo, config, muros.leer_favoritos(c), plan_atributos.compuesto_de,
                                      estado, muros.leer_vivos(c) if estado and estado.entradas else set(),
                                      lambda nombre: atributos.compuesto_invertido(plan_atributos, existentes, nombre))
    plan_aberturas = aberturas.PlanAberturas()
    elementos = modelo.get("elements") or {}
    if any(elementos.get(k) for k in ("doors", "windows", "openings")):
        plan_aberturas = aberturas.planificar(modelo, config, aberturas.leer_favoritos(c), estado,
                                              aberturas.leer_vivos(c) if estado and estado.entradas else set())
    plan_losas = losas.PlanLosas()
    if any(elementos.get(k) for k in ("floors", "ceilings", "roofs")):
        plan_losas = losas.planificar(modelo, config, plan_atributos.compuesto_de, estado,
                                      losas.leer_vivos(c) if estado and estado.entradas else set())
    plan_estructura = estructura.PlanEstructura()
    if any(elementos.get(k) for k in ("columns", "beams", "foundations")):
        plan_estructura = estructura.planificar(modelo, config, plan_atributos.compuesto_de, plan_atributos.material_de,
                                                estado, estructura.leer_vivos(c) if estado and estado.entradas else set())
    plan_escaleras = escaleras.PlanEscaleras()
    if any(elementos.get(k) for k in ("stairs", "railings")):
        plan_escaleras = escaleras.planificar(modelo, config, estado,
                                              escaleras.leer_vivos(c) if estado and estado.entradas else set())
    plan_zonas = zonas.PlanZonas()
    if elementos.get("rooms"):
        plan_zonas = zonas.planificar(modelo, config, zonas.leer_favoritos(c), estado,
                                      zonas.leer_vivos(c) if estado and estado.entradas else set())
    plan_mobiliario = mobiliario.PlanMobiliario()
    if any(elementos.get(k) for k in mobiliario.LISTAS):
        biblioteca = mobiliario.leer_biblioteca(c) if mobiliario.hay_mapeos(modelo, config) else set()
        plan_mobiliario = mobiliario.planificar(modelo, config, biblioteca, estado,
                                                mobiliario.leer_vivos(c) if estado and estado.entradas else set())
    plan_instalaciones = mobiliario.PlanMobiliario()
    if elementos.get(instalaciones.LISTA):
        plan_instalaciones = instalaciones.planificar(modelo, config, estado,
                                                      mobiliario.leer_vivos(c) if estado and estado.entradas else set())
    plan_propiedades = propiedades.planificar(modelo, config)
    plan_terreno = terreno.PlanTerreno()
    if elementos.get(terreno.LISTA):
        plan_terreno = terreno.planificar(modelo, config, estado,
                                          terreno.leer_vivos(c) if estado and estado.entradas else set())
    plan_ifc = ifc.PlanIfc()
    if elementos.get(ifc.LISTA):
        plan_ifc = ifc.planificar(modelo, ruta, config, estado,
                                  ifc.leer_vivos(c) if estado and estado.entradas else set())
    plan_armaduras = armaduras.PlanArmaduras()
    if elementos.get(armaduras.LISTA):
        plan_armaduras = armaduras.planificar(modelo, config, estado,
                                              ifc.leer_vivos(c) if estado and estado.entradas else set())
    plan_vistas = vistas.PlanVistas()
    lista_hojas = (paquete.archivos.get("sheets.json") or {}).get("sheets", [])
    lista_tablas = tablas.de_paquete(paquete.archivos) + tablas.de_revisiones(lista_hojas)
    lista_vistas = (paquete.archivos.get("views.json") or {}).get("views", [])
    if lista_tablas:
        # Cada tabla llega como una hoja de trabajo con la tabla dibujada: una vista más (tablas.py).
        de_tablas = {t["uniqueId"] for t in lista_tablas}
        lista_vistas = [v for v in lista_vistas if v["uniqueId"] not in de_tablas] + tablas.como_vistas(lista_tablas)
    if lista_vistas:
        con_vistas = estado is not None and any(e["kind"] == "navigator" for e in estado.entradas.values())
        plan_vistas = vistas.planificar(lista_vistas, modelo, estado, vistas.leer_vivos(c) if con_vistas else set())
    plan_anotaciones = anotaciones.planificar(lista_vistas, modelo, estado)
    plan_planos = planos.PlanPlanos()
    if lista_hojas:
        con_planos = estado is not None and any(e["kind"] == "layout" for e in estado.entradas.values())
        plan_planos = planos.planificar(lista_hojas, lista_vistas, estado, planos.leer_vivos(c) if con_planos else set(),
                                        lista_tablas)

    proyecto = c.tapir("GetProjectInfo")
    plan_eliminados = eliminados.PlanEliminados()
    reservar: list[str] = []
    planes_de_elementos = (plan_muros, plan_aberturas, plan_losas, plan_estructura, plan_escaleras, plan_zonas,
                           plan_mobiliario, plan_instalaciones, plan_terreno, plan_armaduras)
    if estado and estado.entradas:
        vivos = ifc.leer_vivos(c) | vinculos.leer_vivos(c)
        plan_eliminados = eliminados.planificar(modelo, estado, vivos)
        eliminados.sin_los_borrables(planes_de_elementos, plan_eliminados)
        cambian = _a_cambiar(planes_de_elementos)
        try:
            plan_eliminados.editados = eliminados.editados(
                c, estado, {**cambian, **{b.uid: f"{b.nombre} que ya no está en Revit" for b in plan_eliminados.elementos}})
        except ErrorArchicad:
            pass        # sin huellas no se avisa, pero se importa igual
        reservar = [g for u in cambian if (g := estado.guid_de(u))]
        reservar += [g for p in plan_armaduras.elementos if p.accion == "actualizar" for g in p.previos if g not in reservar]
        reservar += [g for p in plan_ifc.elementos if p.accion != "sin_cambios" for g in p.previos]

    return Preparacion(ruta, paquete, requisitos, plan_pisos, omitidos, geo_actual, geo_payload, plan_info,
                       plan_atributos, capas_necesarias, plan_muros, plan_aberturas, plan_losas, plan_estructura,
                       plan_escaleras, plan_zonas, plan_mobiliario, plan_instalaciones, plan_terreno, plan_propiedades,
                       plan_vistas, plan_anotaciones, plan_planos, estado=estado, ruta_estado=destino, plan_ifc=plan_ifc,
                       plan_armaduras=plan_armaduras,
                       plan_opciones=opciones.planificar(modelo),
                       plan_vinculos=vinculos.planificar(modelo, ruta, proyecto, estado,
                                                         vinculos.leer_vivos(c) if estado and estado.entradas else set()),
                       config=config,
                       plan_eliminados=plan_eliminados, proyecto=proyecto, reservar=reservar)


def _a_cambiar(planes) -> dict[str, str]:
    """UniqueId → nombre de lo que esta importación va a rehacer o modificar (accion «actualizar»), en cualquier etapa."""
    salida: dict[str, str] = {}
    for plan in planes:
        for valor in list(vars(plan).values()) + [getattr(plan, "todos", None) or []]:
            if not isinstance(valor, list):
                continue
            for p in valor:
                if getattr(p, "accion", None) != "actualizar":
                    continue
                try:
                    uid = p.firma["uniqueId"]
                except (AttributeError, KeyError, TypeError):
                    continue
                salida[uid] = str(getattr(p, "nombre", None) or p.firma.get("category") or uid)
    return salida


def nuevo_informe(prep: Preparacion) -> Informe:
    return Informe(bimbridge_file=str(prep.ruta), source_file_name=prep.paquete.manifest["source"]["fileName"],
                   archicad_version=str(prep.requisitos["archicad"].get("version", "")),
                   tapir_version=prep.requisitos["tapir"])


Avance = Callable[[int, str, str], None]  # (índice de etapa, estado "hecho"/"en curso"/…, texto)


def importar(c, prep: Preparacion, informe: Informe, avance: Avance | None = None,
             cancelado: Callable[[], bool] | None = None) -> bool:
    """Aplica las etapas en orden. Entre etapa y etapa mira si el usuario canceló: si es así, para,
    anota en el informe lo que no se hizo y devuelve False. Lo ya hecho queda en el informe."""
    avance = avance or (lambda *_: None)
    cancelado = cancelado or (lambda: False)
    if prep.bloqueos:
        raise ErrorBimBridge("Los pisos no se pueden aplicar así: " + "; ".join(prep.bloqueos))

    etapas = (_pisos, _ubicacion, _info, _atributos, _muros, _aberturas, _losas, _estructura, _escaleras, _zonas,
              _mobiliario, _instalaciones, _terreno, _eliminados, _ifc, _armaduras, _propiedades, _opciones, _vistas, _anotaciones, _planos)
    # Archicad no deja crear ni cambiar bien elementos en capas ocultas o bloqueadas (depende de la combinación de capas
    # puesta): se abren todas mientras dura la importación y luego quedan como estaban.
    vistas.abrir_planta(c)          # los elementos del modelo solo se crean con una planta delante
    if prep.proyecto.get("isTeamwork"):
        borrar = [b.guid for b in prep.plan_eliminados.elementos] if prep.plan_eliminados.borrar else []
        for a in eliminados.reservar(c, prep.reservar + borrar):
            informe.agregar("error", "Teamwork", a)
    with capas.accesibles(c):
        seguir = _etapas(c, prep, informe, etapas, avance, cancelado, final=False)
        _guardar_huellas(c, prep)
    if seguir:
        # Los vínculos cambian de proyecto (guardan, abren su archivo y vuelven): fuera del bloque de capas, que se
        # restauran en el proyecto que esté abierto.
        seguir = _etapas(c, prep, informe, (_vinculos,), avance, cancelado, inicio=len(etapas))
    guardar_proyecto(c, prep, informe)
    return seguir


GUARDAR = "Guardar proyecto"


def guardar_proyecto(c, prep: Preparacion, informe: Informe) -> None:
    """Al acabar (también si se canceló) se guarda el proyecto: lo importado no se pierde si Archicad se cierra.
    Un proyecto sin título no se puede guardar desde fuera, y en Teamwork se envía y recibe a mano."""
    proyecto = prep.proyecto or {}
    if proyecto.get("isTeamwork"):
        informe.guardado = "Proyecto de Teamwork: pulsa Enviar y recibir para compartir lo importado."
        return
    if proyecto.get("isUntitled") or not proyecto.get("projectPath"):
        informe.agregar("skipped", GUARDAR, "El proyecto no tiene nombre todavía: no se ha podido guardar.",
                        hint="Guárdalo tú con Archivo → Guardar como… para no perder lo importado.")
        return
    try:
        r = c.tapir("SaveProject")
    except ErrorArchicad as exc:
        r = {"success": False, "error": {"message": str(exc)}}
    if isinstance(r, dict) and r.get("success") is False:
        informe.agregar("error", GUARDAR, f"Archicad no pudo guardar el proyecto: {(r.get('error') or {}).get('message', r)}",
                        hint="Guárdalo tú con Archivo → Guardar (Ctrl+S).")
        return
    nombre = re.split(r"[\\/]", proyecto["projectPath"])[-1]
    informe.guardado = f"Proyecto guardado: {nombre}"


def _guardar_huellas(c, prep: Preparacion) -> None:
    """Lo que Archicad tiene ahora de cada elemento importado, para notar en la próxima si alguien lo editó a mano."""
    if prep.estado is None or prep.ruta_estado is None or not prep.estado.entradas:
        return
    try:
        eliminados.guardar_huellas(c, prep.estado, ifc.leer_vivos(c))
    except ErrorArchicad:
        return
    prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
    prep.estado.guardar(prep.ruta_estado)


def _etapas(c, prep: Preparacion, informe: Informe, etapas, avance: Avance, cancelado: Callable[[], bool],
            inicio: int = 0, final: bool = True) -> bool:
    for i, etapa in enumerate(etapas, start=inicio):
        if cancelado():
            for j in range(i, len(ETAPAS)):
                informe.agregar("skipped", ETAPAS[j], "Importación cancelada antes de esta etapa.")
                avance(j, "cancelado", "No hecho")
            informe.terminar(cancelado=True)
            return False
        avance(i, "en curso", "Aplicando…")
        try:
            texto = etapa(c, prep, informe)
        except ErrorBimBridge as exc:
            informe.agregar("error", ETAPAS[i], str(exc))
            texto = "Con errores"
        errores = sum(1 for it in informe.items if it["category"] == ETAPAS[i] and it["status"] == "error")
        avance(i, "error" if errores else "hecho", texto if not errores else f"{errores} errores")
    if final:
        informe.terminar()
    return True


def _pisos(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_pisos
    if plan.hay_cambios:
        c.tapir("SetStories", plan.payload)
    for cambio in plan.cambios:
        if cambio.accion == "conservar":
            continue
        estado = {"añadir": "created", "sin-cambios": "unchanged"}.get(cambio.accion, "updated")
        informe.agregar(estado, "Pisos", cambio.describir(), revit_unique_id=cambio.revit_unique_id,
                        name=cambio.nombre, command="SetStories")
    for nombre in prep.omitidos:
        informe.agregar("skipped", "Pisos", "No es planta de edificio en Revit.", name=nombre)
    if plan.del_anfitrion:
        for nota in plan.notas:
            informe.agregar("skipped", "Pisos", nota, hint="No hace falta hacer nada: el elemento queda a su altura.")
        return "Los del proyecto (modelo vinculado)"
    for nivel, destino in pisos.fusionados(prep.paquete.model["levels"]):
        informe.agregar("skipped", "Pisos", f"A la misma cota que \"{destino['name']}\": Archicad no admite dos pisos a "
                        "la misma cota, así que lo de esta planta va en ese piso.", revit_unique_id=nivel["uniqueId"],
                        name=nivel["name"], hint="Si deben ser pisos distintos, cambia la cota de uno en Revit.")
    for fallo in pisos.comprobar(c.tapir("GetStories")["stories"], prep.paquete.model["levels"]):
        informe.agregar("error", "Pisos", fallo)
    return "Coinciden con Revit (±1 mm)"


def _ubicacion(c, prep: Preparacion, informe: Informe) -> str:
    if prep.geo_payload is None:
        informe.agregar("skipped", "Ubicación", "El paquete no trae ubicación.")
        return "Sin ubicación"
    cambios = ubicacion.diferencias(prep.geo_actual, prep.geo_payload)
    if not cambios:
        informe.agregar("unchanged", "Ubicación", "Ya coincidía.")
        return "Ya coincidía"
    c.tapir("SetGeoLocation", prep.geo_payload)
    informe.agregar("updated", "Ubicación", "; ".join(cambios), command="SetGeoLocation")
    return "Actualizada"


def _info(c, prep: Preparacion, informe: Informe) -> str:
    # Un campo que Archicad rechace no detiene el resto; la comprobación final lo cuenta.
    plan = prep.plan_info
    errores_crear: list[str] = []
    ya_existian: list[tuple[str, str]] = []
    for comando, parametros in info_proyecto.payloads(plan):
        try:
            respuesta = c.tapir(comando, parametros)
        except ErrorBimBridge as exc:
            informe.agregar("error", "Información del proyecto", str(exc), command=comando)
            continue
        if comando == "CreateProjectInfoFields":
            if plan.importado_antes:
                # Un campo creado por una importación de antes de que el estado de mapeo los recordara (Casa Larrea):
                # Archicad no lo lista y rechaza crearlo otra vez. Se avisa y se recuerda; no es un error.
                ya_existian = info_proyecto.rechazados(respuesta, plan)
                for nombre, valor in ya_existian:
                    informe.agregar("skipped", "Información del proyecto",
                                    info_proyecto.TEXTO_YA_EXISTIA.format(valor=valor), name=nombre, command=comando)
                    if prep.estado is not None:
                        info_proyecto.registrar_creado(prep.estado, nombre, valor)
                continue
            errores_crear += info_proyecto.errores_creacion(respuesta)
            for error in info_proyecto.errores_creacion(respuesta):
                informe.agregar("error", "Información del proyecto", f"Respuesta de Archicad: {error}", command=comando)
    sin_ya_existian = info_proyecto.PlanInfo(actualizar=plan.actualizar,
                                             crear=[cv for cv in plan.crear if cv not in ya_existian])
    fallos = info_proyecto.comprobar(c.tapir("GetProjectInfoFields")["fields"], sin_ya_existian)
    for _id, nombre, antes, nuevo in plan.actualizar:
        if nombre not in fallos:
            informe.agregar("updated", "Información del proyecto", f"\"{antes}\" → \"{nuevo}\"", name=nombre)
    for nombre, valor in sin_ya_existian.crear:
        if nombre not in fallos:
            informe.agregar("created", "Información del proyecto", f"\"{valor}\"", name=nombre)
        if prep.estado is not None and not any(nombre in e for e in errores_crear):
            # Archicad no lista los campos propios creados por la API y rechaza crearlos otra vez: se recuerda
            # aquí para no dar un error en cada reimportación (Casa Larrea, «Fecha de emisión»).
            info_proyecto.registrar_creado(prep.estado, nombre, valor)
    for nombre, valor in plan.ya_creados:
        informe.agregar("unchanged", "Información del proyecto", info_proyecto.TEXTO_YA_CREADO.format(valor=valor),
                        name=nombre)
    for nombre, fallo in fallos.items():
        informe.agregar("skipped", "Información del proyecto", fallo, name=nombre)
    cuantos = len(plan.actualizar) + len(sin_ya_existian.crear) - len(fallos)
    if errores_crear:
        return f"{cuantos} campos"
    return "Sin cambios" if not plan.actualizar and not plan.crear else f"{cuantos} campos"


def _atributos(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_atributos
    carpeta = carpeta_de_archivos(prep.ruta) if (plan.texturas or plan.completar) else None
    errores = atributos.aplicar(c, plan, carpeta) if plan.hay_cambios else []
    for error in errores:
        informe.agregar("error", "Atributos", error)
    for n in plan.capas:
        informe.agregar("created", "Atributos", "Capa", name=n, command="CreateLayers")
    for r in plan.rellenos:
        informe.agregar("created", "Atributos", "Trama de Revit", name=r["name"], command="CreateFills")
    for t in plan.texturas:
        informe.agregar("created", "Atributos", f"Imagen en la biblioteca del proyecto ({t.destino})", name=t.nombre,
                        command="AddFilesToEmbeddedLibrary")
    for m in plan.materiales:
        relleno = "sólido" if m.relleno == atributos.RELLENO_SOLIDO else m.relleno
        informe.agregar("created", "Atributos", "Material" + (f" · relleno {relleno}" if relleno else ""),
                        revit_unique_id=m.revit_unique_id or None, name=m.nombre, command="CreateBuildingMaterials")
    for comp in plan.compuestos:
        informe.agregar("created", "Atributos", f"Compuesto · {len(comp.capas)} capas, {comp.espesor * 1000:.0f} mm",
                        revit_unique_id=comp.tipos_revit[0], name=comp.nombre, command="CreateComposites")
    for nombre in plan.reutilizados:
        informe.agregar("unchanged", "Atributos", "Compuesto que ya existía igual.", name=nombre)
    for z in plan.categorias_zona:
        informe.agregar("created", "Atributos", "Categoría de zona", name=z["name"], command="CreateZoneCategories")
    for aviso in plan.avisos:
        informe.agregar("skipped", "Atributos", aviso)
    prefijo = (prep.config.materials.get("namePrefix", "") if prep.config else "")
    for nombre in atributos.reparar_superficies(c, prefijo):
        informe.agregar("updated", "Atributos", "Superficie que se veía negra en 3D: ahora con su color.", name=nombre,
                        command="CreateSurfaces")
    actualizados, fallos = atributos.completar_apariencia(c, plan, carpeta)
    for nombre in actualizados:
        informe.agregar("updated", "Atributos", "Material de una importación anterior: ahora con la trama y la imagen "
                        "de Revit.", name=nombre, command="CreateSurfaces")
    for nombre in plan.apartadas:
        informe.agregar("updated", "Atributos", "Es la superficie de antes, con la imagen vieja. Se conserva por si la pusiste a "
                        "mano en algún elemento; si no, puedes borrarla.", name=nombre, command="CreateSurfaces")
    for fallo in fallos:
        informe.agregar("error", "Atributos", fallo)
    for fallo in atributos.comprobar(c, plan, prep.capas_necesarias):
        informe.agregar("error", "Atributos", fallo)
    return f"{len(prep.capas_necesarias)} capas, {len(plan.compuestos_esperados)} compuestos"


def _muros(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_muros
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae muros"
    resultados = muros.aplicar(c, plan)
    try:
        revision = muros.comprobar(c, resultados)
    except ErrorArchicad as e:
        # Los muros ya están en Archicad: se anotan como pendientes para que la próxima importación
        # los revise en lugar de duplicarlos.
        revision = {id(r): ([f"No se pudo releer de Archicad: {e}"], None) for r in resultados if r.guid}
    estado = prep.estado
    bien = 0
    for r in resultados:
        p = r.plan
        uid = p.elemento["uniqueId"]
        ruta = p.elemento.get("route", "N")
        comando = "CreateMorphs" if isinstance(p, muros.FormaPlan) else "CreateWalls"
        fallos, medida = revision.get(id(r), ([], None))
        avisos = "; ".join(r.avisos) or None
        if r.guid and not r.errores:
            prep.guid_muros[uid] = r.guid
        if medida is not None:
            largo = informe.diferencia(category=muros.ETIQUETA, quantity="length", revit=medida.largo_revit,
                                       archicad=medida.largo_archicad, revit_unique_id=uid,
                                       causa="Longitud del eje del muro.")
            informe.diferencia(category=muros.ETIQUETA, quantity="area",
                               revit=medida.largo_revit * medida.alto_revit,
                               archicad=medida.largo_archicad * medida.alto_archicad, revit_unique_id=uid,
                               causa="Área de una cara, medida en el eje del muro.")
            if largo > UMBRAL_CANTIDAD:
                fallos.append(f"La longitud difiere un {largo:.2f} % de la de Revit.")
        if r.errores or fallos:
            for texto in r.errores + fallos:
                informe.agregar("error", muros.ETIQUETA, texto, revit_unique_id=uid, name=p.nombre, route=ruta,
                                archicad_guid=r.guid, command=comando, hint=avisos)
            if estado is not None and r.guid:
                # Existe en Archicad pero no quedó bien: la próxima importación lo corrige en lugar de duplicarlo.
                estado.registrar({**p.firma, "pendiente": True}, r.guid, comando)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(r.accion, "unchanged")
        informe.agregar(estado_informe, muros.ETIQUETA, _describir_muro(p), revit_unique_id=uid, name=p.nombre,
                        route=ruta, archicad_guid=r.guid, command=comando if r.accion == "crear" else None, hint=avisos)
        bien += 1
        if estado is not None and r.guid:
            estado.registrar(p.firma, r.guid, comando)
    for uid, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", muros.ETIQUETA, motivo, revit_unique_id=uid, name=nombre)
    for uid, guid in plan.eliminados:
        informe.agregar("skipped", muros.ETIQUETA, "Ya no está en Revit. No se borra en Archicad: bórralo a mano si sobra.",
                        revit_unique_id=uid, archicad_guid=guid)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)} muros"


def _aberturas(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_aberturas
    if not plan.aberturas and not plan.omitidos:
        return "El paquete no trae puertas, ventanas ni huecos"
    resultados = aberturas.aplicar(c, plan, prep.paquete.model, prep.guid_muros)
    try:
        revision = aberturas.comprobar(c, resultados)
    except ErrorArchicad as e:
        revision = {id(r): [f"No se pudo releer de Archicad: {e}"] for r in resultados if r.guid and not r.errores}
    estado = prep.estado
    bien = 0
    for r in resultados:
        a = r.plan
        uid = a.elemento["uniqueId"]
        comando = aberturas.COMANDO.get(a.categoria, ("CreateOpenings",))[0]
        fallos = revision.get(id(r), [])
        avisos = "; ".join(r.avisos) or None
        if r.errores or fallos:
            for texto in r.errores + fallos:
                informe.agregar("error", aberturas.ETIQUETA, texto, revit_unique_id=uid, name=a.nombre,
                                archicad_guid=r.guid, command=comando, hint=avisos)
            if estado is not None and r.guid:
                estado.registrar({**a.firma, "pendiente": True}, r.guid, comando)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(r.accion, "unchanged")
        informe.agregar(estado_informe, aberturas.ETIQUETA, aberturas.describir(r), revit_unique_id=uid, name=a.nombre,
                        archicad_guid=r.guid, command=comando if r.accion != "sin_cambios" else None, hint=avisos)
        bien += 1
        if estado is not None and r.guid:
            estado.registrar(a.firma, r.guid, comando)
    for uid, _categoria, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", aberturas.ETIQUETA, motivo, revit_unique_id=uid, name=nombre)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)}"


def _losas(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_losas
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae losas, cielos rasos ni cubiertas"
    resultados = losas.aplicar(c, plan)
    try:
        revision = losas.comprobar(c, resultados)
    except ErrorArchicad as e:
        revision = {id(r): ([f"No se pudo releer de Archicad: {e}"], None) for r in resultados if r.guid and not r.errores}
    estado = prep.estado
    bien = 0
    for r in resultados:
        p = r.plan
        uid = p.elemento["uniqueId"]
        ruta = p.elemento.get("route", "N")
        comando = ("CreateMorphs" if isinstance(p, muros.FormaPlan)
                   else "CreateRoofs" if isinstance(p, losas.CubiertaPlan) else "CreateSlabs")
        fallos, medida = revision.get(id(r), ([], None))
        avisos = "; ".join(dict.fromkeys(r.avisos)) or None
        if medida is not None:
            pct = informe.diferencia(category=losas.ETIQUETA, quantity="area", revit=medida.area_revit,
                                     archicad=medida.area_archicad, revit_unique_id=uid,
                                     causa="Área en planta descontando huecos.")
            if pct > UMBRAL_CANTIDAD:
                fallos.append(f"El área es {medida.area_archicad:.2f} m² y en Revit {medida.area_revit:.2f} m² "
                              f"({pct:.2f} % de diferencia).")
        if r.errores or fallos:
            for texto in r.errores + fallos:
                informe.agregar("error", losas.ETIQUETA, texto, revit_unique_id=uid, name=p.nombre, route=ruta,
                                archicad_guid=r.guid, command=comando, hint=avisos)
            if estado is not None and r.guid:
                estado.registrar({**p.firma, "pendiente": True}, r.guid, comando)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(r.accion, "unchanged")
        informe.agregar(estado_informe, losas.ETIQUETA, losas.describir(r), revit_unique_id=uid, name=p.nombre,
                        route=ruta, archicad_guid=r.guid, command=comando if r.accion != "sin_cambios" else None,
                        hint=avisos)
        bien += 1
        if estado is not None and r.guid:
            estado.registrar(p.firma, r.guid, comando)
    for uid, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", losas.ETIQUETA, motivo, revit_unique_id=uid, name=nombre)
    for uid, guid in plan.eliminados:
        informe.agregar("skipped", losas.ETIQUETA, "Ya no está en Revit. No se borra en Archicad: bórralo a mano si sobra.",
                        revit_unique_id=uid, archicad_guid=guid)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)}"


def _estructura(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_estructura
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae pilares, vigas ni cimentaciones"
    return _etapa_de_elementos(c, prep, informe, estructura, plan)


def _escaleras(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_escaleras
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae escaleras ni barandillas"
    return _etapa_de_elementos(c, prep, informe, escaleras, plan)


def _zonas(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_zonas
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae habitaciones"
    return _etapa_de_elementos(c, prep, informe, zonas, plan)


def _mobiliario(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_mobiliario
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae mobiliario ni familias"
    return _etapa_de_elementos(c, prep, informe, mobiliario, plan)


def _instalaciones(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_instalaciones
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae tuberías ni conductos"
    return _etapa_de_elementos(c, prep, informe, instalaciones, plan)


def _terreno(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_terreno
    if not plan.todos and not plan.omitidos:
        return "El paquete no trae terreno"
    return _etapa_de_elementos(c, prep, informe, terreno, plan)


def _eliminados(c, prep: Preparacion, informe: Informe) -> str:
    """Lo borrado en Revit: solo se borra en Archicad si el usuario lo marcó en la vista previa."""
    plan = prep.plan_eliminados
    if not plan.elementos:
        return "Nada borrado en Revit"
    if not plan.borrar:
        for b in plan.elementos:
            informe.agregar("skipped", eliminados.ETIQUETA, "Ya no está en Revit. No se ha borrado en Archicad: marca "
                            "«Borrar también en Archicad» al importar, o bórralo a mano.", revit_unique_id=b.uid.split("#")[0],
                            name=b.nombre, archicad_guid=b.guid)
        return f"{len(plan.elementos)} sin borrar"
    bien = 0
    for b, error in eliminados.aplicar(c, plan, prep.estado):
        if error:
            informe.agregar("error", eliminados.ETIQUETA, error, revit_unique_id=b.uid.split("#")[0], name=b.nombre,
                            archicad_guid=b.guid, command="DeleteElements")
            continue
        informe.agregar("deleted", eliminados.ETIQUETA, "Borrado: ya no está en Revit.", revit_unique_id=b.uid.split("#")[0],
                        name=b.nombre, command="DeleteElements")
        bien += 1
    if prep.estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        prep.estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(plan.elementos)} borrados"


def _ifc(c, prep: Preparacion, informe: Informe) -> str:
    """Antes de las propiedades: los objetos fusionados reciben luego los parámetros de Revit como los demás."""
    plan = prep.plan_ifc
    for a in plan.avisos:
        informe.agregar("skipped", ifc.ETIQUETA, a, name="IFC de Revit")
    if not plan.elementos or plan.archivo is None:
        return "El paquete no trae elementos por IFC"
    resultados, avisos = ifc.aplicar(c, plan)
    for a in avisos:
        informe.agregar("skipped", ifc.ETIQUETA, a, name="IFC de Revit")
    estado = prep.estado
    bien = 0
    for r in resultados:
        p = r.plan
        avisos_el = "; ".join(r.avisos) or None
        if r.errores:
            for texto in r.errores:
                informe.agregar("error", ifc.ETIQUETA, texto, revit_unique_id=p.uid, name=p.nombre, route="H",
                                command=ifc.COMANDO, hint=avisos_el)
            if estado is not None:
                ifc.olvidar(estado, p.uid)     # lo de antes ya se borró
            continue
        if p.accion == "sin_cambios":
            informe.agregar("unchanged", ifc.ETIQUETA, ifc.describir(r), revit_unique_id=p.uid, name=p.nombre,
                            route="H", archicad_guid=r.guid)
            bien += 1
            continue
        informe.agregar("updated" if p.previos else "created", ifc.ETIQUETA, ifc.describir(r), revit_unique_id=p.uid,
                        name=p.nombre, route="H", archicad_guid=r.guid, command=ifc.COMANDO, hint=avisos_el)
        bien += 1
        if estado is not None:
            ifc.registrar(estado, r)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)}"


def _armaduras(c, prep: Preparacion, informe: Informe) -> str:
    """Antes de las propiedades, que les ponen diámetro, cantidad, peso y elemento armado."""
    plan = prep.plan_armaduras
    if not plan.elementos:
        return "El paquete no trae armaduras"
    resultados, avisos = armaduras.aplicar(c, plan)
    for a in avisos:
        informe.agregar("skipped", armaduras.ETIQUETA, a, name="Armaduras",
                        hint="No hace falta hacer nada: las varillas están en su sitio y en su capa.")
    estado = prep.estado
    bien = 0
    for r in resultados:
        p = r.plan
        avisos_el = "; ".join(r.avisos) or None
        comando = armaduras.COMANDOS.get(r.metodo or "")
        if r.errores:
            for texto in r.errores:
                informe.agregar("error", armaduras.ETIQUETA, texto, revit_unique_id=p.uid, name=p.nombre, route="H",
                                command=comando, hint=avisos_el)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(p.accion, "unchanged")
        texto = f"{p.varillas} varillas" if p.accion == "sin_cambios" else armaduras.describir(r)
        informe.agregar(estado_informe, armaduras.ETIQUETA, texto, revit_unique_id=p.uid, name=p.nombre, route="H",
                        archicad_guid=r.guid, command=comando, hint=avisos_el)
        bien += 1
        if estado is not None and p.accion != "sin_cambios":
            armaduras.registrar(estado, r)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)}"


def _propiedades(c, prep: Preparacion, informe: Informe) -> str:
    """Va la última: escribe los parámetros de Revit en los elementos que ya están en Archicad y los relee."""
    plan = prep.plan_propiedades
    if not plan.elementos:
        return "El paquete no trae parámetros"
    resultados, avisos = propiedades.aplicar(c, plan, prep.estado)
    for a in avisos:
        informe.agregar("error", propiedades.ETIQUETA, a)
    try:
        revision = propiedades.comprobar(c, plan, resultados)
    except ErrorArchicad as e:
        revision = {id(r): [f"No se pudo releer de Archicad: {e}"] for r in resultados if r.guid}
    bien = 0
    for r in resultados:
        el = r.elemento
        if r.guid is None:
            informe.agregar("skipped", propiedades.ETIQUETA, "El elemento no está en Archicad: sus parámetros no se escriben.",
                            revit_unique_id=el.uid, name=el.nombre)
            continue
        fallos = r.errores + revision.get(id(r), [])
        if fallos:
            for texto in fallos:
                informe.agregar("error", propiedades.ETIQUETA, texto, revit_unique_id=el.uid, name=el.nombre,
                                archicad_guid=r.guid, command="SetPropertyValuesOfElements")
            continue
        if r.sin_cambios:
            informe.agregar("unchanged", propiedades.ETIQUETA, propiedades.describir(r), revit_unique_id=el.uid,
                            name=el.nombre, archicad_guid=r.guid)
            bien += 1
            continue
        informe.agregar("updated", propiedades.ETIQUETA, propiedades.describir(r), revit_unique_id=el.uid, name=el.nombre,
                        archicad_guid=r.guid, command="SetPropertyValuesOfElements")
        bien += 1
    pasos = propiedades.pasos_reforma(plan)
    if pasos:
        informe.agregar("skipped", propiedades.ETIQUETA, pasos[0], name="Fases de Revit", hint=pasos[1])
    return f"{bien} de {len(resultados)}"


def _opciones(c, prep: Preparacion, informe: Informe) -> str:
    """Tras crear los elementos: cada uno que en Revit está en una opción de diseño pasa a la suya en Archicad."""
    plan = prep.plan_opciones
    if not plan.opciones:
        return "El paquete no trae opciones de diseño"
    resultados = opciones.aplicar(c, plan, prep.estado)
    for a in plan.avisos:
        informe.agregar("skipped", opciones.ETIQUETA, a)
    bien = 0
    for r in resultados:
        nombre = r.opcion.titulo
        if r.errores:
            for texto in r.errores:
                informe.agregar("error", opciones.ETIQUETA, texto, revit_unique_id=r.opcion.uid, name=nombre,
                                archicad_guid=r.guid, command="MoveElementsToDesignOptions")
            continue
        informe.agregar("created" if r.creada else "unchanged", opciones.ETIQUETA, opciones.describir(r),
                        revit_unique_id=r.opcion.uid, name=nombre, archicad_guid=r.guid, command="CreateDesignOptions")
        bien += 1
    return f"{bien} de {len(resultados)}"


def _vistas(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_vistas
    if not plan.vistas and not plan.omitidos:
        return "El paquete no trae vistas"
    resultados = vistas.aplicar(c, plan)
    try:
        revision = vistas.comprobar(c, resultados)
    except ErrorArchicad as e:
        revision = {id(r): [f"No se pudo releer de Archicad: {e}"] for r in resultados if r.guid and not r.errores}
    estado = prep.estado
    bien = 0
    for r in resultados:
        p = r.plan
        comando = vistas.comando_de(p)
        fallos = r.errores + revision.get(id(r), [])
        avisos = "; ".join(dict.fromkeys(r.avisos)) or None
        if fallos:
            for texto in fallos:
                informe.agregar("error", vistas.ETIQUETA, texto, revit_unique_id=p.uid, name=p.nombre,
                                route=p.vista.get("route", "N"), archicad_guid=r.guid, command=comando, hint=avisos)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(r.accion, "unchanged")
        informe.agregar(estado_informe, vistas.ETIQUETA, vistas.describir(r), revit_unique_id=p.uid, name=p.nombre,
                        route=p.vista.get("route", "N"), archicad_guid=r.guid,
                        command=comando if r.accion != "sin_cambios" else None, hint=avisos)
        bien += 1
        if estado is not None and r.guid:
            estado.registrar(p.firma, r.guid, comando, tipo="navigator", origen=r.origen)
    for uid, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", vistas.ETIQUETA, motivo, revit_unique_id=uid, name=nombre)
    for uid, nombre, archivo in plan.externos:
        ruta = prep.ruta / archivo
        if not ruta.exists():
            continue
        mensaje, pista = vistas.externo(nombre, ruta)
        informe.agregar("skipped", vistas.ETIQUETA, mensaje, revit_unique_id=uid, name=nombre, route="H", hint=pista)
    for uid, guid in plan.eliminados:
        informe.agregar("skipped", vistas.ETIQUETA, "Ya no está en Revit. No se borra en Archicad: bórrala a mano si sobra.",
                        revit_unique_id=uid, archicad_guid=guid)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)} vistas"


def _anotaciones(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_anotaciones
    if not plan.anotaciones and not plan.omitidos:
        return "Las vistas no traen anotaciones"
    estado = prep.estado if prep.estado is not None else EstadoMapeo(prep.paquete.manifest["source"]["documentUniqueId"])
    resultados = anotaciones.aplicar(c, plan, estado, prep.paquete.model)
    try:
        revision = anotaciones.comprobar(c, plan, resultados)
    except ErrorArchicad as e:
        revision = {id(r): [f"No se pudo releer de Archicad: {e}"] for r in resultados if r.guid and not r.errores}
    bien = 0
    de_tabla: dict[str, list] = {}       # las líneas y textos de cada tabla van al informe en una sola fila
    for r in resultados:
        p = r.plan
        fallos = r.errores + revision.get(id(r), [])
        avisos = "; ".join(dict.fromkeys(p.avisos)) or None
        if fallos:
            for texto in fallos:
                informe.agregar("error", anotaciones.ETIQUETA, texto, revit_unique_id=p.uid, name=p.nombre,
                                route=p.vista.get("route", "N"), archicad_guid=r.guid, command=p.comando, hint=avisos)
            continue
        if p.vista.get("bimbridgeTable"):
            de_tabla.setdefault(p.vista["uniqueId"], []).append(r)
        else:
            estado_informe = {"crear": "created", "actualizar": "updated"}.get(p.accion, "unchanged")
            informe.agregar(estado_informe, anotaciones.ETIQUETA, anotaciones.describir(r), revit_unique_id=p.uid,
                            name=p.nombre, route=p.vista.get("route", "N"), archicad_guid=r.guid,
                            command=p.comando if p.accion != "sin_cambios" else None, hint=avisos)
        bien += 1
        if prep.estado is not None and r.guid:
            prep.estado.registrar(p.firma, r.guid, p.comando, tipo="annotation", lugar=p.lugar)
    for uid, filas in de_tabla.items():
        vista = filas[0].plan.vista
        acciones = {r.plan.accion for r in filas}
        estado_informe = "created" if acciones == {"crear"} else "unchanged" if acciones == {"sin_cambios"} else "updated"
        textos = sum(1 for r in filas if r.plan.tipo == "text")
        informe.agregar(estado_informe, anotaciones.ETIQUETA,
                        f"Tabla dibujada en su hoja de trabajo: {textos} textos y {len(filas) - textos} líneas "
                        "(copia de Revit; no se actualiza sola)", revit_unique_id=uid, name=vista["name"], route="2D",
                        command=None if estado_informe == "unchanged" else "CreateTexts")
    for uid, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", anotaciones.ETIQUETA, motivo, revit_unique_id=uid, name=nombre)
    if prep.estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        prep.estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)} anotaciones"


def _planos(c, prep: Preparacion, informe: Informe) -> str:
    plan = prep.plan_planos
    if not plan.hojas and not plan.omitidos:
        return "El paquete no trae planos"
    estado = prep.estado if prep.estado is not None else EstadoMapeo(prep.paquete.manifest["source"]["documentUniqueId"])
    resultados = planos.aplicar(c, plan, estado)
    try:
        revision = planos.comprobar(c, resultados)
    except ErrorArchicad as e:
        revision = {id(rd): [f"No se pudo releer de Archicad: {e}"] for r in resultados for rd in r.dibujos if rd.guid}
    bien = 0
    for r in resultados:
        p = r.plan
        avisos = "; ".join(dict.fromkeys(p.avisos + r.avisos)) or None
        if r.errores:
            for texto in r.errores:
                informe.agregar("error", planos.ETIQUETA, texto, revit_unique_id=p.uid, name=p.nombre, route="N",
                                archicad_guid=r.guid, command="CreateLayout", hint=avisos)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(p.accion, "unchanged")
        informe.agregar(estado_informe, planos.ETIQUETA, planos.describir(r), revit_unique_id=p.uid, name=p.nombre,
                        route="N", archicad_guid=r.guid, command="CreateLayout" if p.accion == "crear" else
                        ("SetLayoutSettings" if p.accion == "actualizar" else None), hint=avisos)
        bien += 1
        if prep.estado is not None and r.guid:
            prep.estado.registrar(p.firma, r.guid, "CreateLayout", tipo="layout")
        for rd in r.dibujos:
            d = rd.plan
            fallos = rd.errores + revision.get(id(rd), [])
            aviso_d = "; ".join(dict.fromkeys(d.avisos)) or None
            nombre = f"{d.nombre} en {p.hoja['number']}"
            if fallos:
                for texto in fallos:
                    informe.agregar("error", planos.ETIQUETA, texto, revit_unique_id=d.uid, name=nombre, route="N",
                                    archicad_guid=rd.guid, command="CreateDrawings", hint=aviso_d)
                if prep.estado is not None and rd.guid and rd.vista:
                    # Existe pero no quedó bien: se recuerda como pendiente para rehacerlo, no duplicarlo.
                    prep.estado.registrar({**d.firma, "pendiente": True}, rd.guid, "CreateDrawings", tipo="drawing",
                                          origen=rd.vista, lugar=f"db:{r.guid.upper()}")
                continue
            informe.agregar({"crear": "created", "actualizar": "updated"}.get(d.accion, "unchanged"), planos.ETIQUETA,
                            planos.describir_dibujo(rd, p), revit_unique_id=d.uid, name=nombre, route="N",
                            archicad_guid=rd.guid, command="CreateDrawings" if d.accion != "sin_cambios" else None, hint=aviso_d)
            if prep.estado is not None and rd.guid and rd.vista:
                prep.estado.registrar(d.firma, rd.guid, "CreateDrawings", tipo="drawing", origen=rd.vista,
                                      lugar=f"db:{r.guid.upper()}")
    for uid, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", planos.ETIQUETA, motivo, revit_unique_id=uid, name=nombre)
    for uid, guid in plan.eliminados:
        informe.agregar("skipped", planos.ETIQUETA, "Ya no está en Revit. No se borra en Archicad: bórralo a mano si sobra.",
                        revit_unique_id=uid, archicad_guid=guid)
    if prep.estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        prep.estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)} planos"


def _vinculos(c, prep: Preparacion, informe: Informe) -> str:
    """Cada vínculo de Revit en su propio archivo de Archicad, colocado aquí como módulo vinculado."""
    plan = prep.plan_vinculos
    for a in plan.avisos:
        informe.agregar("skipped", vinculos.ETIQUETA, a)
    for v in plan.sin_cambios:
        informe.agregar("unchanged", vinculos.ETIQUETA, "Módulo vinculado: su paquete no cambió.", revit_unique_id=v.uid,
                        name=v.archivo, route="H", archicad_guid=prep.estado.guid_de(v.uid) if prep.estado else None)
    if not plan.pendientes:
        if plan.sin_cambios:
            return f"{len(plan.sin_cambios)} sin cambios"
        return "No hay" if not plan.vinculos else "Ninguno"

    def importar_vinculo(c, v: vinculos.VinculoPlan) -> str:
        sub = preparar(c, v.paquete, prep.config, carpeta_estado=v.destino.parent / "estado", pisos_del_anfitrion=True)
        propios = sorted((round(p["level"], 3), p["index"]) for p in c.tapir("GetStories")["stories"])
        if propios != pisos_anfitrion:
            raise ErrorBimBridge(f"{v.destino.name} no tiene los mismos pisos que este proyecto, y el módulo vinculado "
                                 "caería desplazado en altura. Cierra Archicad, borra ese archivo (se vuelve a crear "
                                 "en la próxima importación) y vuelve a importar.")
        if sub.bloqueos:
            raise ErrorBimBridge("los pisos del vínculo no se pueden aplicar así: " + "; ".join(sub.bloqueos))
        inf = nuevo_informe(sub)
        importar(c, sub, inf)
        v.capas = list(sub.capas_necesarias)
        ruta = inf.guardar(v.destino.parent / f"{v.destino.stem} - informe")[1]
        cuenta = {e: sum(1 for it in inf.items if it["status"] == e) for e in ("created", "updated", "error")}
        texto = f"{cuenta['created'] + cuenta['updated']} elementos importados en {v.destino.name}"
        if cuenta["error"]:
            texto += f", {cuenta['error']} con errores (mira {ruta})"
        return texto

    pisos_anfitrion = sorted((round(p["level"], 3), p["index"]) for p in c.tapir("GetStories")["stories"])
    resultados = vinculos.aplicar(c, plan, prep.estado, importar_vinculo)
    if prep.estado is not None and prep.ruta_estado is not None:
        prep.estado.guardar(prep.ruta_estado)
    bien = 0
    for r in resultados:
        v = r.plan
        if r.errores:
            for e in r.errores:
                informe.agregar("error", vinculos.ETIQUETA, e, revit_unique_id=v.uid, name=v.archivo,
                                archicad_guid=r.guid, command=vinculos.COMANDO)
            continue
        estado = "created" if r.accion == "colocado" else "updated"
        informe.agregar(estado, vinculos.ETIQUETA, f"Módulo vinculado ({r.texto}).", revit_unique_id=v.uid,
                        name=v.archivo, route="H", archicad_guid=r.guid,
                        command=vinculos.COMANDO if r.accion == "colocado" else "UpdateHotlinks")
        bien += 1
    return f"{bien} de {len(resultados)} · proyecto guardado"


def _etapa_de_elementos(c, prep: Preparacion, informe: Informe, modulo, plan) -> str:
    """Aplicar, releer y anotar en el informe y en el estado: igual para estructura y escaleras."""
    etiqueta = modulo.ETIQUETA
    resultados = modulo.aplicar(c, plan)
    try:
        revision = modulo.comprobar(c, resultados)
    except ErrorArchicad as e:
        revision = {id(r): [f"No se pudo releer de Archicad: {e}"] for r in resultados if r.guid and not r.errores}
    estado = prep.estado
    bien = 0
    for r in resultados:
        p = r.plan
        uid = p.elemento["uniqueId"]
        ruta = p.elemento.get("route", "N")
        comando = modulo.comando_de(p)
        fallos = revision.get(id(r), [])
        avisos = "; ".join(dict.fromkeys(r.avisos)) or None
        if r.errores or fallos:
            for texto in r.errores + fallos:
                informe.agregar("error", etiqueta, texto, revit_unique_id=uid, name=p.nombre, route=ruta,
                                archicad_guid=r.guid, command=comando, hint=avisos)
            if estado is not None and r.guid:
                estado.registrar({**p.firma, "pendiente": True}, r.guid, comando)
            continue
        estado_informe = {"crear": "created", "actualizar": "updated"}.get(r.accion, "unchanged")
        informe.agregar(estado_informe, etiqueta, modulo.describir(r), revit_unique_id=uid, name=p.nombre,
                        route=ruta, archicad_guid=r.guid, command=comando if r.accion != "sin_cambios" else None,
                        hint=avisos)
        bien += 1
        if estado is not None and r.guid:
            estado.registrar(p.firma, r.guid, comando)
    for uid, nombre, motivo in plan.omitidos:
        informe.agregar("skipped", etiqueta, motivo, revit_unique_id=uid, name=nombre)
    for uid, guid in plan.eliminados:
        informe.agregar("skipped", etiqueta, "Ya no está en Revit. No se borra en Archicad: bórralo a mano si sobra.",
                        revit_unique_id=uid, archicad_guid=guid)
    if estado is not None and prep.ruta_estado is not None:
        prep.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
        estado.guardar(prep.ruta_estado)
    return f"{bien} de {len(resultados)}"


def _describir_muro(p) -> str:
    if isinstance(p, muros.FormaPlan):
        return "Muro cortina como Forma (cuerpo exacto)"
    linea = muros.NOMBRE_LINEA.get(p.elemento["locationLine"], p.elemento["locationLine"])
    largo = p.linea.largo_a(p.estructura.espesor / 2)
    curvo = " curvo" if p.linea.es_arco else ""
    return (f"Muro{curvo} de {largo:.2f} × {p.altura:.2f} m, {p.estructura.describir()}, "
            f"línea de Revit: {linea}, capa «{p.capa}»")


def buscar_paquetes(carpeta: Path) -> list[Path]:
    """Paquetes .bimbridge de una carpeta, el más reciente primero."""
    if not carpeta.is_dir():
        return []
    paquetes = [p for p in carpeta.iterdir() if p.is_dir() and p.suffix == ".bimbridge" and (p / "manifest.json").exists()]
    return sorted(paquetes, key=lambda p: (p / "manifest.json").stat().st_mtime, reverse=True)


def carpeta_documentos() -> Path:
    """Documentos del usuario de Windows (aunque esté en OneDrive). Fuera de Windows, ~/Documents."""
    if sys.platform != "win32":
        return Path.home() / "Documents"
    import ctypes
    from ctypes import wintypes
    from uuid import UUID

    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    u = UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7")  # FOLDERID_Documents
    guid = _GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
    ruta = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ruta)) != 0:
        return Path.home() / "Documents"
    resultado = Path(ruta.value)
    ctypes.windll.ole32.CoTaskMemFree(ruta)
    return resultado
