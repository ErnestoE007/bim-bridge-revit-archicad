"""Fase 4 · La paleta "Importar desde Revit" recorrida contra un Archicad y una paleta simulados."""
import shutil

import pytest

from bimbridge_ac import importacion, paleta
from bimbridge_ac.cliente import _sin_errores_por_elemento
from bimbridge_ac.errores import ErrorArchicad
from test_atributos import ArchicadFalso as AtributosFalso
from simulador_muros import SimuladorMuros
from test_importar_proyecto import ArchicadFalso as ProyectoFalso


class ArchicadFalso(AtributosFalso):
    """Pisos, ubicación e información del proyecto como en la Fase 2; atributos como en la Fase 3; muros con la regla P4."""

    validar_respuestas = True

    def __init__(self):
        super().__init__()
        self.proyecto = ProyectoFalso()
        self.seleccion = []
        self.muros = SimuladorMuros(lambda: self.proyecto.pisos,
                                    lambda guid: [s["thickness"] for s in self.compuestos[guid]])
        self.muros.capa_editable = lambda indice: not any(
            h["index"] == indice and (h.get("isHidden") or h.get("isLocked")) for h in self.attrs["Layer"])

    def tapir(self, comando, parametros=None):
        respuesta = self.muros.atiende(comando, parametros)
        if respuesta is not None:
            self.validador.validar_entrada(comando, parametros)
            # La respuesta pasa por la misma validación que en Archicad (salvo si quien llama la apaga, como el cliente).
            problemas = self.validador.problemas_salida(comando, _sin_errores_por_elemento(respuesta)) \
                if getattr(self, "validar_respuestas", True) else []
            if problemas:
                raise ErrorArchicad(comando, "respuesta inesperada: " + "; ".join(map(str, problemas[:3])))
            self.enviados.append(comando)
            return respuesta
        if comando in ("GetStories", "SetStories", "GetGeoLocation", "SetGeoLocation", "GetProjectInfoFields",
                       "SetProjectInfoField", "CreateProjectInfoFields"):
            self.enviados.append(comando)
            return self.proyecto.tapir(comando, parametros)
        if comando in ("ChangeSelectionOfElements", "HighlightElements"):
            self.validador.validar_entrada(comando, parametros)
            self.seleccion.append(comando)
            return {}
        return super().tapir(comando, parametros)

    def api(self, comando, parametros=None):
        return self.muros.atiende_api(comando, parametros)


class PaletaFalsa:
    """Guarda cada pantalla y devuelve, en orden, lo que «pulsa» el usuario."""

    def __init__(self, acciones):
        self.acciones = list(acciones)
        self.pantallas = []

    def mostrar(self, contenido):
        assert contenido.startswith("<!doctype html>") and "http" not in contenido.split("<script>")[0].split("</style>")[0]
        self.pantallas.append(contenido)

    def leer(self):
        if not self.acciones:
            return {"accion": "cerrar"}, True
        accion = self.acciones.pop(0)
        if accion == "oculta":
            return None, False
        return accion, True


@pytest.fixture
def paquete(raiz, tmp_path):
    destino = tmp_path / "BIM Bridge" / "Caso Patron.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", destino)
    return destino


def _sesion(acciones, paquete):
    falso = ArchicadFalso()
    ui = PaletaFalsa(acciones)
    return paleta.Sesion(falso, ui, paquete.parent, esperar=lambda _s: None, abrir_archivo=lambda _p: None), falso, ui


def test_recorre_los_cuatro_pasos(paquete):
    sesion, falso, ui = _sesion([
        None,
        {"accion": "elegir", "ruta": str(paquete)},
        {"accion": "importar", "confirmado": True},
        None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,  # nadie cancela durante las etapas
        {"accion": "abrir_informe"},
    ], paquete)
    sesion.ejecutar()
    assert "Paso 1 de 4" in ui.pantallas[0] and "Caso Patron.bimbridge" in ui.pantallas[0]
    assert "Paso 2 de 4" in ui.pantallas[1] and "Añadir" in ui.pantallas[1]
    assert any("Paso 3 de 4" in p for p in ui.pantallas)
    final = ui.pantallas[-1]
    assert "Paso 4 de 4" in final and "Creado o actualizado (" in final and "Omitido (" in final and "Errores (" in final
    assert [p["name"] for p in falso.proyecto.pisos] == ["Sótano", "Planta baja", "Planta 1", "Planta 2"]
    assert any(h["name"] == "Ladrillo 25" for h in falso.attrs["Composite"])
    assert (paquete.parent / "report.html").exists()


def test_cancelar_entre_etapas_para_y_lo_anota(paquete):
    sesion, falso, ui = _sesion([
        {"accion": "elegir", "ruta": str(paquete)},
        {"accion": "importar", "confirmado": True},
        None,                    # antes de Pisos: sigue
        {"accion": "cancelar"},  # antes de Ubicación: cancela
    ], paquete)
    sesion.ejecutar()
    assert "SetStories" in falso.enviados
    assert "SetGeoLocation" not in falso.enviados and "CreateComposites" not in falso.enviados
    final = ui.pantallas[-1]
    assert "Importación cancelada" in final
    omitidos = [it for it in sesion.informe.items if it["status"] == "skipped" and "cancelada" in it["message"]]
    assert {it["category"] for it in omitidos} == {"Ubicación", "Información del proyecto", "Atributos", "Muros",
                                                    "Puertas, ventanas y huecos", "Losas, cielos rasos y cubiertas",
                                                        "Columnas, vigas y cimentaciones", "Escaleras y barandillas",
                                                    "Habitaciones → zonas", "Mobiliario y familias",
                                                    "Tuberías y conductos", "Terreno",
                                                    "Eliminados en Revit", "Elementos por IFC", "Armaduras", "Propiedades y clasificaciones", "Opciones de diseño", "Vistas", "Anotaciones", "Planos",
                                                    "Modelos vinculados"}
    assert sesion.informe.cancelado


def test_lo_destructivo_exige_confirmar(paquete):
    sesion, falso, ui = _sesion([], paquete)
    falso.proyecto.pisos = [{"index": 0, "floorId": 1, "dispOnSections": True, "level": 0.5, "name": "Planta baja"}]
    sesion.ui.acciones = [{"accion": "elegir", "ruta": str(paquete)}, {"accion": "importar", "confirmado": False}]
    sesion.ejecutar()
    assert "Entiendo y quiero aplicarlo" in ui.pantallas[1] and "cota +0.500 → +0.000 m" in ui.pantallas[1]
    assert "role=\"alert\"" in ui.pantallas[-1] and "Marca «Entiendo" in ui.pantallas[-1]
    assert "SetStories" not in falso.enviados


def test_paquete_inexistente_vuelve_a_la_lista_con_el_error(paquete, tmp_path):
    sesion, falso, ui = _sesion([{"accion": "elegir", "ruta": str(tmp_path / "no.bimbridge")}], paquete)
    sesion.ejecutar()
    assert "Paso 1 de 4" in ui.pantallas[-1] and "no existe" in ui.pantallas[-1] and 'role="alert"' in ui.pantallas[-1]


def test_mostrar_selecciona_y_resalta(paquete):
    sesion, falso, ui = _sesion([{"accion": "mostrar", "guid": "0A1B2C3D-0000-0000-0000-000000000001"}], paquete)
    sesion.ejecutar()
    assert falso.seleccion == ["ChangeSelectionOfElements", "HighlightElements"]


def test_ruta_desde_revit_va_directo_a_la_vista_previa(paquete):
    sesion, _falso, ui = _sesion([], paquete)
    sesion.ejecutar(paquete)
    assert "Paso 2 de 4" in ui.pantallas[0]


def test_segunda_importacion_solo_reintenta_lo_que_archicad_no_guardo(paquete):
    sesion, falso, ui = _sesion([{"accion": "elegir", "ruta": str(paquete)}, {"accion": "importar", "confirmado": True},
                                 None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
                                 None, None, None, None, None, {"accion": "inicio"},
                                 {"accion": "elegir", "ruta": str(paquete)}],
                                paquete)
    sesion.ejecutar()
    import re
    texto = re.sub("<[^>]+>", " ", ui.pantallas[-1])
    pisos = texto[texto.index(" Pisos "):texto.index(" Ubicación ")]
    assert "Sin cambios" in pisos
    assert "Crear capa" not in texto and "\"Ladrillo 25\" ya existe igual" in texto.replace("&quot;", '"')
    # Archicad 29 crea el campo propio la primera vez pero luego no lo lista y rechaza crearlo otra vez: el estado de
    # mapeo recuerda que ya se creó y no se vuelve a proponer.
    assert "Campo nuevo" not in texto


def test_html_escapa_lo_que_viene_del_paquete():
    p = paleta.PaqueteEncontrado(importacion.Path("/x/<b>malo</b>.bimbridge"), {"Revit": "<script>alert(1)</script>"})
    contenido = paleta.pantalla_elegir([p], importacion.Path("/x"))
    assert "<script>alert(1)</script>" not in contenido and "&lt;script&gt;" in contenido


def test_buscar_paquetes_ordena_por_fecha(tmp_path, raiz):
    a = tmp_path / "a.bimbridge"
    b = tmp_path / "b.bimbridge"
    shutil.copytree(raiz / "caso_patron" / "paquete", a)
    shutil.copytree(raiz / "caso_patron" / "paquete", b)
    (tmp_path / "suelta.txt").write_text("x")
    import os
    os.utime(a / "manifest.json", (1, 1))
    assert importacion.buscar_paquetes(tmp_path) == [b, a]


def test_paleta_oculta_porque_revit_esta_delante_no_termina(paquete):
    """Archicad oculta la paleta mientras Revit está delante: el guion espera y sigue atendiendo."""
    sesion, falso, ui = _sesion(["oculta", "oculta", {"accion": "elegir", "ruta": str(paquete)}], paquete)
    sesion.ejecutar()
    assert "Paso 2 de 4" in ui.pantallas[-1]


def test_oculta_demasiado_tiempo_termina(paquete):
    sesion, falso, ui = _sesion(["oculta"] * 5, paquete)
    t = iter(range(0, 10_000, 600))
    sesion.reloj = lambda: next(t)
    sesion.ejecutar()
    assert "paleta oculta o cerrada demasiado tiempo" in sesion.registro
