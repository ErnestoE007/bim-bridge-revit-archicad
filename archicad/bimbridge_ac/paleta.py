"""Fase 4 · Paleta "Importar desde Revit" dentro de Archicad (ShowScriptUI de Tapir).

Cuatro pantallas: elegir el paquete, vista previa de cambios, importar con progreso y el informe.
Cada pantalla es un HTML completo, sin CDN ni fuentes externas. La página manda lo que pulsa el usuario
con window.ACAPI.SubmitResult(JSON) y este guion lo recoge con GetScriptUIResult.
"""
from __future__ import annotations

import html
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import importacion
from .errores import ErrorBimBridge
from .informe import Informe

TITULO = "Importar desde Revit"
# Archicad oculta sus paletas cuando otra aplicación (Revit) está delante, y entonces Tapir dice
# que la paleta no está abierta. Solo se da por cerrada si sigue así este tiempo, o si el usuario
# pulsa «Cerrar» en la propia paleta.
ESPERA_CERRADA = 15 * 60  # s
PASOS = ("Elegir paquete", "Vista previa", "Importar", "Informe")
COLOR_RESALTADO = [217, 119, 6, 255]

_CSS = """
:root{--primario:#1E40AF;--secundario:#3B82F6;--acento:#D97706;--ambar-fondo:#FEF3C7;--ambar-texto:#92400E;
--fondo:#F8FAFC;--superficie:#FFFFFF;--texto:#0F172A;--suave:#475569;--borde:#CBD5E1;--error:#DC2626;
--error-texto:#991B1B;--error-fondo:#FEF2F2;--ok:#166534;--ok-fondo:#DCFCE7}
*{box-sizing:border-box}html,body{margin:0;background:var(--fondo);color:var(--texto);
font:13px/1.45 "Segoe UI",system-ui,sans-serif}
main{padding:12px 14px 70px}h1:focus{outline:none}
h1{font-size:16px;margin:0 0 2px}h2{font-size:14px;margin:14px 0 6px}
.pasos{display:flex;gap:4px;margin:8px 0 12px;padding:0;list-style:none;flex-wrap:wrap}
.pasos li{padding:3px 8px;border-bottom:3px solid transparent;color:var(--suave)}
.pasos li[aria-current=step]{color:var(--primario);border-color:var(--primario);font-weight:600}
.suave{color:var(--suave)}.cifra{font-family:Consolas,"Cascadia Code",monospace}
.tarjeta{background:var(--superficie);border:1px solid var(--borde);border-radius:4px;padding:8px 10px;margin-bottom:8px}
.tarjeta ul{margin:4px 0 0;padding-left:18px}.tarjeta li{margin:1px 0}
.aviso{background:var(--ambar-fondo);color:var(--ambar-texto);border-left:4px solid var(--acento);padding:6px 8px;margin:4px 0}
.error{background:var(--error-fondo);color:var(--error-texto);border-left:4px solid var(--error);padding:6px 8px;margin:4px 0}
.ok{background:var(--ok-fondo);color:var(--ok);border-left:4px solid var(--ok);padding:6px 8px;margin:4px 0;font-weight:600}
.error a{color:var(--error-texto)}
label.paquete{display:block;cursor:pointer}label.paquete input{margin-right:6px}
input[type=text]{width:100%;font:inherit;padding:5px 6px;border:1px solid var(--borde);border-radius:3px}
button{font:inherit;padding:6px 14px;border-radius:3px;border:1px solid var(--primario);background:var(--superficie);
color:var(--primario);cursor:pointer}
button.principal{background:var(--primario);color:#FFFFFF;font-weight:600}
button:disabled{background:#F1F5F9;color:var(--suave);border-color:var(--borde);cursor:default}
button:focus-visible,input:focus-visible,a:focus-visible,[tabindex]:focus-visible{outline:2px solid var(--secundario);outline-offset:2px}
.barra{position:fixed;left:0;right:0;bottom:0;background:var(--superficie);border-top:1px solid var(--borde);
padding:8px 14px;display:flex;gap:8px;justify-content:flex-end;align-items:center}
.barra .estado{margin-right:auto;color:var(--suave)}
.etapa{display:grid;grid-template-columns:150px 1fr 110px;gap:8px;align-items:center;margin:6px 0}
.pista{height:10px;background:#E2E8F0;border-radius:5px;overflow:hidden}.pista span{display:block;height:100%;background:var(--secundario)}
.etapa.error .pista span{background:var(--error)}.etapa.cancelado .pista span{background:var(--borde)}
nav[role=tablist]{display:flex;gap:2px;border-bottom:1px solid var(--borde);margin:8px 0}
nav button{border:0;border-bottom:3px solid transparent;background:none;color:var(--suave);padding:6px 10px;border-radius:0}
nav button[aria-selected=true]{color:var(--primario);border-color:var(--primario);font-weight:600}
table{border-collapse:collapse;width:100%;background:var(--superficie)}
th,td{text-align:left;padding:5px 6px;border-bottom:1px solid var(--borde);vertical-align:top}
th{background:#F1F5F9;font-weight:600}td button{padding:2px 8px}
.vacio{color:var(--suave);padding:8px}
"""

_JS = """
function enviar(datos, boton){
  document.querySelectorAll('button[data-envia]').forEach(function(b){b.disabled=true});
  var estado=document.getElementById('estado'); if(estado){estado.textContent='Esperando a Archicad…'}
  var texto=JSON.stringify(datos), intentos=0;
  (function probar(){
    if(window.ACAPI && window.ACAPI.SubmitResult){window.ACAPI.SubmitResult(texto);return}
    if(++intentos<40){setTimeout(probar,50);return}
    if(estado){estado.textContent='No hay conexión con el guion de BIM Bridge. Cierra la paleta y vuelve a lanzarlo.'}
  })();
}
function cerrar(){
  if(window.ACAPI && window.ACAPI.SubmitResult){window.ACAPI.SubmitResult(JSON.stringify({accion:'cerrar'}))}
  setTimeout(function(){ if(window.ACAPI && window.ACAPI.ClosePalette){window.ACAPI.ClosePalette()} },300);
}
document.querySelectorAll('nav[role=tablist] button').forEach(function(b){
  b.addEventListener('click',function(){
    document.querySelectorAll('nav[role=tablist] button').forEach(function(x){x.setAttribute('aria-selected','false');x.tabIndex=-1});
    document.querySelectorAll('[role=tabpanel]').forEach(function(p){p.hidden=true});
    b.setAttribute('aria-selected','true');b.tabIndex=0;document.getElementById(b.getAttribute('aria-controls')).hidden=false;
  });
  b.addEventListener('keydown',function(e){
    var t=[].slice.call(document.querySelectorAll('nav[role=tablist] button')),i=t.indexOf(b),n=-1;
    if(e.key==='ArrowRight'){n=(i+1)%t.length} if(e.key==='ArrowLeft'){n=(i-1+t.length)%t.length}
    if(n>=0){t[n].click();t[n].focus()}
  });
});
var foco=document.querySelector('[data-foco]'); if(foco){foco.focus()}
"""


def _e(texto: object) -> str:
    return html.escape(str(texto), quote=True)


def _accion(datos: dict) -> str:
    """Atributo onclick que manda `datos` al guion."""
    return _e(f"enviar({json.dumps(datos, ensure_ascii=False)},this)")


def _pagina(paso: int, cuerpo: str, barra: str) -> str:
    pasos = "".join(
        f'<li{" aria-current=step" if i == paso else ""}>{i}. {_e(n)}</li>' for i, n in enumerate(PASOS, 1))
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{TITULO}</title>'
            f'<style>{_CSS}</style></head><body><main>'
            f'<h1 tabindex="-1" data-foco>{TITULO}</h1>'
            f'<p class="suave">Paso {paso} de {len(PASOS)} · {_e(PASOS[paso - 1])}</p>'
            f'<ol class="pasos" aria-label="Pasos">{pasos}</ol>{cuerpo}</main>'
            f'<div class="barra"><span id="estado" class="estado" role="status" aria-live="polite"></span>{barra}</div>'
            f'<script>{_JS}</script></body></html>')


def _lista(lineas: list[str], vacio: str = "Sin cambios.") -> str:
    if not lineas:
        return f'<p class="suave">{_e(vacio)}</p>'
    return "<ul>" + "".join(f"<li>{_e(l)}</li>" for l in lineas) + "</ul>"


# --- Pantallas ---------------------------------------------------------------------------

@dataclass
class PaqueteEncontrado:
    ruta: Path
    resumen: dict[str, str] | None = None
    problema: str | None = None


def describir_paquete(ruta: Path) -> PaqueteEncontrado:
    """Resumen corto del manifiesto para la lista del paso 1 (sin validar todo el paquete)."""
    try:
        m = json.loads((ruta / "manifest.json").read_text(encoding="utf-8"))
        return PaqueteEncontrado(ruta, {
            "Revit": m["source"]["fileName"],
            "Exportado": str(m.get("exportedAt", ""))[:16].replace("T", " "),
            "Plantas": str(m.get("counts", {}).get("levels", "?")),
        })
    except (OSError, ValueError, KeyError) as exc:
        return PaqueteEncontrado(ruta, problema=f"No se puede leer su manifest.json ({exc}).")


def pantalla_elegir(paquetes: list[PaqueteEncontrado], carpeta: Path, error: str | None = None,
                    elegido: str | None = None) -> str:
    cuerpo = ""
    if error:
        cuerpo += f'<div class="error" role="alert">{_e(error)}</div>'
    cuerpo += f'<p>Elige el paquete exportado desde Revit. Busco en <span class="cifra">{_e(carpeta)}</span>.</p>'
    if paquetes:
        filas = []
        for i, p in enumerate(paquetes):
            marcado = " checked" if (elegido == str(p.ruta) or (elegido is None and i == 0)) else ""
            detalle = (" · ".join(f"{k}: {v}" for k, v in p.resumen.items()) if p.resumen else p.problema or "")
            filas.append(f'<label class="paquete tarjeta"><input type="radio" name="paquete" value="{_e(p.ruta)}"{marcado}>'
                         f'<b>{_e(p.ruta.name)}</b><br><span class="suave">{_e(detalle)}</span></label>')
        cuerpo += f'<fieldset style="border:0;padding:0;margin:0"><legend class="suave">Paquetes encontrados</legend>{"".join(filas)}</fieldset>'
    else:
        cuerpo += '<div class="aviso">No hay paquetes en esa carpeta. Exporta desde Revit con el botón «Exportar a Archicad».</div>'
    cuerpo += ('<h2><label for="otra">Otra ruta (opcional)</label></h2>'
               '<input type="text" id="otra" placeholder="Pega aquí la ruta de una carpeta .bimbridge">')
    js = ("var o=document.getElementById('otra').value.trim();var r=document.querySelector('input[name=paquete]:checked');"
          "var ruta=o||(r?r.value:'');if(!ruta){document.getElementById('estado').textContent='Elige un paquete o pega su ruta.';return}"
          "enviar({accion:'elegir',ruta:ruta},this)")
    barra = (f'<button onclick="cerrar()">Cerrar</button>'
             f'<button class="principal" data-envia onclick="{_e(js)}">Ver cambios</button>')
    return _pagina(1, cuerpo, barra)


def pantalla_vista_previa(prep: importacion.Preparacion, error: str | None = None) -> str:
    cuerpo = ""
    if error:
        cuerpo += f'<div class="error" role="alert">{_e(error)}</div>'
    resumen = "".join(f"<li><b>{_e(k)}:</b> {_e(v)}</li>" for k, v in prep.resumen_manifiesto.items())
    cuerpo += f'<div class="tarjeta"><b>{_e(prep.ruta.name)}</b><ul>{resumen}</ul></div>'
    if prep.bloqueos:
        cuerpo += ('<div class="error" role="alert"><b>No se puede importar así:</b>'
                   + _lista(prep.bloqueos) + "</div>")
    for s in prep.secciones:
        cuerpo += f'<h2>{_e(s.titulo)}</h2><div class="tarjeta">{_lista(s.lineas)}'
        cuerpo += "".join(f'<div class="aviso">⚠ {_e(a)}</div>' for a in s.avisos)
        cuerpo += "".join(f'<div class="error">✗ {_e(b)}</div>' for b in s.bloqueos)
        cuerpo += "</div>"
    destructivo = prep.destructivo
    if destructivo:
        cuerpo += ('<div class="aviso" role="alert"><b>Esto cambia lo que ya hay en Archicad:</b>' + _lista(destructivo)
                   + '<label><input type="checkbox" id="confirmo" aria-describedby="ayuda-confirmo"> Entiendo y quiero aplicarlo</label>'
                   '<br><span class="suave" id="ayuda-confirmo">Lo cambiado a mano en esos elementos se sustituye por lo '
                   'de Revit. Si dudas, guarda antes una copia del proyecto.</span></div>')
    if prep.plan_eliminados.elementos:
        cuerpo += ('<div class="aviso"><b>Ya no están en Revit:</b> ' + _e(prep.plan_eliminados.resumen())
                   + '<label><input type="checkbox" id="borrar" aria-describedby="ayuda-borrar"> Borrar también en Archicad</label>'
                   '<br><span class="suave" id="ayuda-borrar">Sin marcar, se quedan en Archicad y el informe los lista en '
                   '«Omitido» para que decidas tú.</span></div>')
    if not prep.hay_cambios:
        cuerpo += '<div class="ok">Archicad ya coincide con el paquete: no hay nada que cambiar.</div>'
    js = ("var c=document.getElementById('confirmo');"
          "if(c&&!c.checked){document.getElementById('estado').textContent='Marca «Entiendo y quiero aplicarlo» para seguir.';c.focus();return}"
          "var b=document.getElementById('borrar');enviar({accion:'importar',confirmado:!!c,borrar:!!(b&&b.checked)},this)")
    desactivado = " disabled" if prep.bloqueos else ""
    texto = "Importar" if prep.hay_cambios else "Comprobar y ver informe"
    barra = (f'<button data-envia onclick="{_accion({"accion": "volver"})}">Atrás</button>'
             f'<button class="principal" data-envia{desactivado} onclick="{_e(js)}">{texto}</button>')
    return _pagina(2, cuerpo, barra)


@dataclass
class EstadoEtapa:
    nombre: str
    estado: str = "en espera"  # en espera | en curso | hecho | error | cancelado
    texto: str = "En espera"

    @property
    def porcentaje(self) -> int:
        return {"en espera": 0, "en curso": 50}.get(self.estado, 100)


def pantalla_progreso(etapas: list[EstadoEtapa], cancelando: bool = False) -> str:
    filas = "".join(
        f'<div class="etapa {_e(e.estado)}"><span>{_e(e.nombre)}</span>'
        f'<div class="pista" role="progressbar" aria-label="{_e(e.nombre)}" aria-valuemin="0" aria-valuemax="100" '
        f'aria-valuenow="{e.porcentaje}"><span style="width:{e.porcentaje}%"></span></div>'
        f'<span class="suave">{_e(e.texto)}</span></div>' for e in etapas)
    cuerpo = f'<p>Importando por etapas. Si cancelas, se para al terminar la etapa en curso.</p><div class="tarjeta">{filas}</div>'
    boton = ('<button disabled>Cancelando…</button>' if cancelando
             else f'<button data-envia onclick="{_accion({"accion": "cancelar"})}">Cancelar</button>')
    return _pagina(3, cuerpo, boton)


_PESTANAS = (("created", "Creado o actualizado", ("created", "updated")), ("skipped", "Omitido", ("skipped",)), ("error", "Errores", ("error",)))


def pantalla_informe(informe: Informe, ruta_html: Path | None, terminado: bool) -> str:
    items = informe.items
    errores = [it for it in items if it["status"] == "error"]
    cuerpo = ""
    if not terminado:
        cuerpo += ('<div class="aviso" role="alert">Importación cancelada. Lo ya aplicado está en «Creado o actualizado»; '
                   'lo que no se hizo, en «Omitido».</div>')
    elif errores:
        enlaces = "".join(f'<li><a href="#fila-error-{i}">{_e(it["category"])}: {_e(it["message"][:120])}</a></li>'
                          for i, it in enumerate(errores))
        cuerpo += (f'<div class="error" role="alert" tabindex="-1"><b>{len(errores)} errores.</b> '
                   f'Pulsa uno para ir a su fila.<ul>{enlaces}</ul></div>')
    else:
        cuerpo += '<div class="ok" role="status">✓ Importación terminada sin errores.</div>'
    if informe.guardado:
        cuerpo += f'<p class="suave" role="status">{_e(informe.guardado)}</p>'

    botones, paneles = [], []
    for n, (clave, titulo, estados) in enumerate(_PESTANAS):
        filas = [it for it in items if it["status"] in estados]
        botones.append(f'<button role="tab" id="tab-{clave}" aria-controls="panel-{clave}" '
                       f'aria-selected="{"true" if n == 0 else "false"}" tabindex="{0 if n == 0 else -1}">'
                       f'{titulo} ({len(filas)})</button>')
        paneles.append(f'<div role="tabpanel" id="panel-{clave}" aria-labelledby="tab-{clave}"{"" if n == 0 else " hidden"}>'
                       f'{_tabla(filas, clave, sum(1 for it in items if it["status"] == "unchanged"))}</div>')
    cuerpo += f'<nav role="tablist" aria-label="Resultado">{"".join(botones)}</nav>{"".join(paneles)}'
    if ruta_html:
        cuerpo += f'<p class="suave">Informe completo: <span class="cifra">{_e(ruta_html)}</span></p>'
    barra = ""
    if ruta_html:
        barra += f'<button onclick="{_accion({"accion": "abrir_informe"})}">Abrir informe completo</button>'
    barra += (f'<button data-envia onclick="{_accion({"accion": "inicio"})}">Importar otro</button>'
              f'<button class="principal" onclick="cerrar()">Cerrar</button>')
    return _pagina(4, cuerpo, barra)


def _tabla(filas: list[dict], clave: str, sin_cambios: int = 0) -> str:
    if not filas:
        if clave == "created" and sin_cambios:
            return f'<p class="vacio">Nada que cambiar: {sin_cambios} elementos ya coincidían con Revit.</p>'
        return '<p class="vacio">Nada en esta pestaña.</p>'
    cuerpo = []
    for i, it in enumerate(filas):
        ident = f' id="fila-error-{i}"' if clave == "error" else ""
        mostrar = (f'<button onclick="{_accion({"accion": "mostrar", "guid": it["archicadGuid"]})}">Mostrar</button>'
                   if it.get("archicadGuid") else "")
        pista = f'<br><span class="suave">Qué hacer: {_e(it["hint"])}</span>' if it.get("hint") and clave != "created" else ""
        cuerpo.append(f'<tr{ident}><td>{_e(it["category"])}</td><td>{_e(it.get("name", ""))}</td>'
                      f'<td>{_e(it["message"])}{pista}</td><td>{mostrar}</td></tr>')
    return ('<table><thead><tr><th>Etapa</th><th>Nombre</th><th>Detalle</th><th><span hidden>Acción</span></th></tr></thead>'
            f'<tbody>{"".join(cuerpo)}</tbody></table>')


# --- El guion que atiende la paleta -------------------------------------------------------

class InterfazScriptUI:
    """La paleta real de Archicad, a través de Tapir."""

    def __init__(self, c):
        self.c = c
        self._primera = True

    def mostrar(self, contenido: str) -> None:
        parametros = {"htmlContent": contenido}
        if self._primera:
            parametros.update(title=TITULO, width=560, height=760, contextMenuEnabled=False, navigationDisabled=True)
            self._primera = False
        self.c.tapir("ShowScriptUI", parametros)

    def leer(self) -> tuple[dict | None, bool]:
        r = self.c.tapir("GetScriptUIResult")
        datos = None
        if r.get("hasResult"):
            try:
                datos = json.loads(r.get("result") or "{}")
            except ValueError:
                datos = {"accion": "desconocida", "texto": r.get("result")}
        return datos, bool(r.get("isOpen"))


@dataclass
class Sesion:
    """Recorre las cuatro pantallas. `ui` tiene mostrar(html) y leer() -> (acción | None, abierta)."""

    c: object
    ui: object
    carpeta: Path
    esperar: Callable[[float], None] = time.sleep
    reloj: Callable[[], float] = time.monotonic
    abrir_archivo: Callable[[Path], None] = field(default=lambda p: os.startfile(p) if sys.platform == "win32" else None)
    prep: importacion.Preparacion | None = None
    informe: Informe | None = None
    ruta_html: Path | None = None
    registro: list[str] = field(default_factory=list)

    def ejecutar(self, ruta_inicial: Path | None = None) -> None:
        if ruta_inicial is not None:
            self._elegir(str(ruta_inicial))
        else:
            self._inicio()
        oculta_desde: float | None = None
        while True:
            accion, abierta = self.ui.leer()
            if accion is not None and accion.get("accion") == "cerrar":
                return
            if not abierta and accion is None:
                ahora = self.reloj()
                oculta_desde = ahora if oculta_desde is None else oculta_desde
                if ahora - oculta_desde > ESPERA_CERRADA:
                    self.registro.append("paleta oculta o cerrada demasiado tiempo")
                    return
                self.esperar(1.0)
                continue
            oculta_desde = None
            if accion is None:
                self.esperar(0.25)
                continue
            self._atender(accion)

    def _atender(self, accion: dict) -> None:
        tipo = accion.get("accion")
        self.registro.append(str(tipo))
        if tipo == "elegir":
            self._elegir(str(accion.get("ruta", "")))
        elif tipo in ("volver", "inicio"):
            self._inicio(elegido=str(self.prep.ruta) if self.prep else None)
        elif tipo == "importar" and self.prep is not None:
            if self.prep.destructivo and not accion.get("confirmado"):
                self.ui.mostrar(pantalla_vista_previa(self.prep, "Marca «Entiendo y quiero aplicarlo» para seguir."))
                return
            self.prep.plan_eliminados.borrar = bool(accion.get("borrar"))
            self._importar()
        elif tipo == "mostrar" and accion.get("guid"):
            elementos = [{"elementId": {"guid": accion["guid"]}}]
            try:
                self.c.tapir("ChangeSelectionOfElements", {"addElementsToSelection": elementos})
                self.c.tapir("HighlightElements", {"elements": elementos, "highlightedColors": [COLOR_RESALTADO]})
            except ErrorBimBridge as exc:
                if self.informe is not None:
                    self.informe.agregar("error", "Mostrar", str(exc), archicad_guid=accion["guid"])
                    self.ruta_html = self.informe.guardar(Path(self.informe.bimbridge_file).parent)[1]
                    self.ui.mostrar(pantalla_informe(self.informe, self.ruta_html, not self.informe.cancelado))
        elif tipo == "abrir_informe" and self.ruta_html is not None:
            self.abrir_archivo(self.ruta_html)

    def _inicio(self, error: str | None = None, elegido: str | None = None) -> None:
        paquetes = [describir_paquete(p) for p in importacion.buscar_paquetes(self.carpeta)]
        self.ui.mostrar(pantalla_elegir(paquetes, self.carpeta, error, elegido))

    def _elegir(self, ruta: str) -> None:
        ruta_limpia = ruta.strip().strip('"')
        if not ruta_limpia:
            self._inicio("Elige un paquete o pega su ruta.")
            return
        try:
            self.prep = importacion.preparar(self.c, Path(ruta_limpia), carpeta_estado=self.carpeta / "estado")
        except importacion.PaqueteNoValido as exc:
            self._inicio(str(exc), elegido=ruta_limpia)
            return
        except ErrorBimBridge as exc:
            self._inicio(f"Archicad no respondió como se esperaba: {exc}", elegido=ruta_limpia)
            return
        self.ui.mostrar(pantalla_vista_previa(self.prep))

    def _importar(self) -> None:
        prep = self.prep
        etapas = [EstadoEtapa(n) for n in importacion.ETAPAS]
        estado = {"cancelando": False}
        self.ui.mostrar(pantalla_progreso(etapas))

        def avance(i: int, est: str, texto: str) -> None:
            etapas[i].estado, etapas[i].texto = est, texto
            self.ui.mostrar(pantalla_progreso(etapas, estado["cancelando"]))

        def cancelado() -> bool:
            accion, _abierta = self.ui.leer()
            if accion and accion.get("accion") in ("cancelar", "cerrar"):
                estado["cancelando"] = True
            return estado["cancelando"]

        self.informe = importacion.nuevo_informe(prep)
        try:
            terminado = importacion.importar(self.c, prep, self.informe, avance, cancelado)
        except ErrorBimBridge as exc:
            self.informe.agregar("error", "Importación", str(exc))
            self.informe.terminar()
            terminado = True
        try:
            self.ruta_html = self.informe.guardar(prep.ruta.parent)[1]
        except ErrorBimBridge as exc:
            # Un informe que no cumple el contrato no puede dejar la paleta parada en «Importar»:
            # se quitan las diferencias de cantidades, se anota el fallo y se guarda lo demás.
            self.informe.diferencias.clear()
            self.informe.agregar("error", "Informe", f"El informe no se pudo guardar completo: {exc}")
            self.ruta_html = self.informe.guardar(prep.ruta.parent)[1]
        self.ui.mostrar(pantalla_informe(self.informe, self.ruta_html, terminado))
        # Lo aplicado ya está; una nueva vista previa se calcula si el usuario vuelve atrás.
        self.prep = None
