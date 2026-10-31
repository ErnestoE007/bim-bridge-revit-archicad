"""Informe de importación: report.json (máquina) y report.html (persona)."""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import VERSION_ESQUEMA
from .contrato import validar_documento

ESTADOS = ("created", "updated", "unchanged", "deleted", "skipped", "error")
ETIQUETA = {
    "created": "Creado",
    "updated": "Actualizado",
    "unchanged": "Sin cambios",
    "deleted": "Eliminado",
    "skipped": "Omitido",
    "error": "Error",
}
UMBRAL_CANTIDAD = 0.5  # %

# Qué hacer con cada omitido o error que no trae su propia pista: (texto que aparece en el motivo, pista).
# Se mira en orden; la primera que encaja gana.
PISTAS = (
    (r"cancelada antes de esta etapa", "Vuelve a importar el mismo paquete: lo ya hecho no se repite."),
    (r"Ya no está en Revit", "Al reimportar, marca «Borrar también en Archicad» en la vista previa, o bórralo a mano."),
    (r"no está en Archicad: sus parámetros", "Si es un muro apilado (llega como un muro por miembro) o un patinillo "
                                             "(se recorta en la losa), no hace falta hacer nada. Si no, mira en "
                                             "«Omitido» o «Errores» por qué no se creó."),
    (r"etiqueta de una habitación", "No hace falta hacer nada: el sello de la zona ya muestra nombre y área."),
    (r"Sin muro anfitrión", "No hace falta hacer nada: el hueco se recorta en su losa."),
    (r"cotas de Revit no se traducen|tiene cotas", "Acota en Archicad con la herramienta Cota, o usa el DWG con "
                                                   "cotas que va en la carpeta «external» del paquete."),
    (r"vistas? 3D", "Crea la vista 3D a mano en Archicad; la imagen de Revit va como PDF para ponerla en un Plano."),
    (r"No es planta de edificio", "No hace falta hacer nada. Si quieres ese piso, marca «Planta de edificio» en el "
                                  "nivel de Revit y exporta de nuevo."),
    (r"no lleva compuesto", "No hace falta hacer nada: el muro llega igualmente."),
    (r"no trae ubicación", "Pon la ubicación en Revit (Gestionar → Ubicación) y exporta de nuevo si la necesitas."),
    (r"Failed to set property|edge type|capas? .*(oculta|bloquead)", "Comprueba en Archicad que las capas de BIM Bridge no estén bloqueadas y "
                                     "vuelve a importar."),
    (r"reservad", "Pide a quien lo tiene reservado en Teamwork que lo libere y vuelve a importar."),
    (r"IFC", "Exporta de nuevo desde Revit, o desmarca «por IFC» en el paso 3 para que lleguen como Forma."),
    (r"no se pudo leer|dañad|JSON", "Exporta de nuevo el paquete desde Revit."),
)
PISTA_OMITIDO = "Si lo necesitas en Archicad, créalo a mano o cámbialo en Revit y exporta de nuevo."
PISTA_ERROR = "Vuelve a importar. Si el error se repite, guarda report.json y envíalo a soporte de BIM Bridge."


def pista(status: str, message: str) -> str | None:
    """Qué hacer con un elemento omitido o con error, en una línea."""
    if status not in ("skipped", "error"):
        return None
    for patron, texto in PISTAS:
        if re.search(patron, message, re.IGNORECASE):
            return texto
    return PISTA_ERROR if status == "error" else PISTA_OMITIDO


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Informe:
    bimbridge_file: str
    source_file_name: str = ""
    archicad_version: str | None = None
    tapir_version: str | None = None
    inicio: str = field(default_factory=_ahora)
    fin: str | None = None
    cancelado: bool = False
    items: list[dict] = field(default_factory=list)
    diferencias: list[dict] = field(default_factory=list)
    guardado: str | None = None          # «Proyecto guardado: …», lo dice la pantalla final

    def agregar(self, status: str, category: str, message: str = "", *, revit_unique_id: str | None = None,
                name: str = "", route: str | None = None, archicad_guid: str | None = None,
                command: str | None = None, hint: str | None = None) -> None:
        if status not in ESTADOS:
            raise ValueError(f"estado desconocido: {status}")
        if status in ("skipped", "error") and not message:
            raise ValueError("un elemento omitido o con error necesita su motivo")
        item = {"status": status, "revitUniqueId": revit_unique_id, "category": category, "message": message,
                "archicadGuid": archicad_guid, "command": command, "hint": hint or pista(status, message)}
        if name:
            item["name"] = name
        if route:
            item["route"] = route
        self.items.append(item)

    def diferencia(self, *, category: str, quantity: str, revit: float, archicad: float,
                   revit_unique_id: str | None = None, scope: str = "element", causa: str | None = None) -> float:
        """Registra la diferencia si supera el 0,5 %. Devuelve el porcentaje."""
        base = abs(revit) if revit else 1.0
        pct = abs(archicad - revit) / base * 100.0
        if pct > UMBRAL_CANTIDAD:
            self.diferencias.append({"revitUniqueId": revit_unique_id, "scope": scope, "category": category,
                                     "quantity": quantity, "revitValue": revit, "archicadValue": archicad,
                                     "diffPercent": round(pct, 3), "probableCause": causa})
        return pct

    def resumen(self) -> dict:
        claves = {"created": "created", "updated": "updated", "unchanged": "unchanged",
                  "deleted": "deleted", "skipped": "skipped", "error": "errors"}
        r = {v: 0 for v in claves.values()}
        for it in self.items:
            r[claves[it["status"]]] += 1
        return r

    def terminar(self, cancelado: bool = False) -> None:
        self.fin = _ahora()
        self.cancelado = cancelado

    def a_dict(self) -> dict:
        return {
            "schemaVersion": VERSION_ESQUEMA,
            "bimbridgeFile": self.bimbridge_file,
            "sourceFileName": self.source_file_name,
            "startedAt": self.inicio,
            "finishedAt": self.fin,
            "cancelled": self.cancelado,
            "archicadVersion": self.archicad_version,
            "tapirVersion": self.tapir_version,
            "summary": self.resumen(),
            "items": self.items,
            "quantityDiffs": self.diferencias,
        }

    def guardar(self, carpeta: Path) -> tuple[Path, Path]:
        carpeta.mkdir(parents=True, exist_ok=True)
        doc = self.a_dict()
        validar_documento("report.schema.json", doc, "report.json")
        rj = carpeta / "report.json"
        rh = carpeta / "report.html"
        rj.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        rh.write_text(html_informe(doc), encoding="utf-8")
        return rj, rh


# --- HTML -------------------------------------------------------------------------

_CSS = """
:root{--primario:#1E40AF;--secundario:#3B82F6;--acento:#B45309;--fondo:#F8FAFC;--superficie:#FFFFFF;
--texto:#0F172A;--suave:#475569;--borde:#E2E8F0;--error:#B91C1C;--ok:#15803D}
*{box-sizing:border-box}body{margin:0;background:var(--fondo);color:var(--texto);
font:14px/1.45 "Segoe UI",system-ui,sans-serif}
main{max-width:1200px;margin:0 auto;padding:24px 16px}
h1{font-size:20px;margin:0 0 4px}p.meta{color:var(--suave);margin:0 0 16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin-bottom:16px}
.kpi{background:var(--superficie);border:1px solid var(--borde);border-radius:6px;padding:10px 12px}
.kpi b{display:block;font:600 22px "Cascadia Code",Consolas,monospace}
.kpi.error b{color:var(--error)}.kpi.skipped b{color:var(--acento)}.kpi.created b{color:var(--ok)}
.alerta{border:2px solid var(--error);background:#FEF2F2;padding:10px 12px;border-radius:6px;margin-bottom:16px}
.alerta a{color:var(--error)}
nav[role=tablist]{display:flex;gap:4px;border-bottom:1px solid var(--borde);margin-bottom:8px;flex-wrap:wrap}
nav button{font:inherit;border:0;background:none;padding:8px 12px;cursor:pointer;color:var(--suave);border-bottom:3px solid transparent}
nav button[aria-selected=true]{color:var(--primario);border-color:var(--primario);font-weight:600}
nav button:focus-visible,a:focus-visible{outline:2px solid var(--secundario);outline-offset:2px}
.tabla{overflow-x:auto;background:var(--superficie);border:1px solid var(--borde);border-radius:6px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--borde);vertical-align:top}
th{background:#F1F5F9;font-weight:600;position:sticky;top:0}
td.id{font:12px "Cascadia Code",Consolas,monospace;color:var(--suave);word-break:break-all}
tr.error td:first-child{border-left:3px solid var(--error)}tr.skipped td:first-child{border-left:3px solid var(--acento)}
.vacio{padding:16px;color:var(--suave)}
"""

_JS = """
document.querySelectorAll('nav[role=tablist] button').forEach(function(b){
 b.addEventListener('click',function(){
  document.querySelectorAll('nav[role=tablist] button').forEach(function(x){x.setAttribute('aria-selected','false');x.tabIndex=-1});
  document.querySelectorAll('[role=tabpanel]').forEach(function(p){p.hidden=true});
  b.setAttribute('aria-selected','true');b.tabIndex=0;document.getElementById(b.getAttribute('aria-controls')).hidden=false;
 });
 b.addEventListener('keydown',function(e){
  var t=[].slice.call(document.querySelectorAll('nav[role=tablist] button')),i=t.indexOf(b);
  if(e.key==='ArrowRight'){t[(i+1)%t.length].click();t[(i+1)%t.length].focus()}
  if(e.key==='ArrowLeft'){t[(i-1+t.length)%t.length].click();t[(i-1+t.length)%t.length].focus()}
 });
});
"""


def _tabla_items(items: list[dict]) -> str:
    if not items:
        return '<p class="vacio">Nada en esta pestaña.</p>'
    filas = []
    for i, it in enumerate(items):
        filas.append(
            f'<tr class="{it["status"]}" id="fila-{it["status"]}-{i}">'
            f'<td>{html.escape(it["category"])}</td>'
            f'<td>{html.escape(it.get("name", ""))}</td>'
            f'<td>{html.escape(it.get("route") or "")}</td>'
            f'<td>{html.escape(it.get("message") or "")}'
            + (f'<br><small>{html.escape(it["hint"])}</small>' if it.get("hint") else "")
            + f'</td><td>{html.escape(it.get("command") or "")}</td>'
            f'<td class="id">{html.escape(it.get("revitUniqueId") or "")}</td>'
            f'<td class="id">{html.escape(it.get("archicadGuid") or "")}</td></tr>'
        )
    return ('<div class="tabla"><table><thead><tr><th scope="col">Categoría</th><th scope="col">Nombre</th>'
            '<th scope="col">Vía</th><th scope="col">Mensaje</th><th scope="col">Comando</th>'
            '<th scope="col">UniqueId Revit</th><th scope="col">GUID Archicad</th></tr></thead><tbody>'
            + "".join(filas) + "</tbody></table></div>")


def _tabla_diferencias(difs: list[dict]) -> str:
    if not difs:
        return '<p class="vacio">Todas las cantidades comparadas están dentro del 0,5 %.</p>'
    filas = "".join(
        f'<tr><td>{html.escape(d["category"])}</td><td>{html.escape(d["quantity"])}</td>'
        f'<td>{d["revitValue"]:.4f}</td><td>{d["archicadValue"]:.4f}</td><td>{d["diffPercent"]:.2f} %</td>'
        f'<td>{html.escape(d.get("probableCause") or "")}</td><td class="id">{html.escape(d.get("revitUniqueId") or "total")}</td></tr>'
        for d in difs)
    return ('<div class="tabla"><table><thead><tr><th scope="col">Categoría</th><th scope="col">Cantidad</th>'
            '<th scope="col">Revit</th><th scope="col">Archicad</th><th scope="col">Diferencia</th>'
            '<th scope="col">Causa probable</th><th scope="col">Elemento</th></tr></thead><tbody>' + filas + "</tbody></table></div>")


def html_informe(doc: dict) -> str:
    r = doc["summary"]
    grupos = {
        "creado": [i for i in doc["items"] if i["status"] in ("created", "updated", "unchanged", "deleted")],
        "omitido": [i for i in doc["items"] if i["status"] == "skipped"],
        "errores": [i for i in doc["items"] if i["status"] == "error"],
    }
    kpis = "".join(
        f'<div class="kpi {k}"><b>{r[k if k != "error" else "errors"]}</b>{ETIQUETA[k]}</div>' for k in ESTADOS)
    alerta = ""
    if grupos["errores"]:
        alerta = (f'<div class="alerta" role="alert" tabindex="-1" id="resumen-errores"><strong>'
                  f'{len(grupos["errores"])} elemento(s) con error.</strong> '
                  f'<a href="#panel-errores" onclick="document.getElementById(\'tab-errores\').click()">Ver errores</a></div>')
    estado = "Cancelado" if doc["cancelled"] else ("Terminado" if doc["finishedAt"] else "En curso")
    pestanas = [("creado", "Hecho"), ("omitido", "Omitido"), ("errores", "Errores"), ("cantidades", "Cantidades")]
    botones = "".join(
        f'<button role="tab" id="tab-{k}" aria-controls="panel-{k}" aria-selected="{"true" if i == 0 else "false"}" '
        f'tabindex="{0 if i == 0 else -1}">{t} ({len(grupos[k]) if k in grupos else len(doc["quantityDiffs"])})</button>'
        for i, (k, t) in enumerate(pestanas))
    paneles = "".join(
        f'<section role="tabpanel" id="panel-{k}" aria-labelledby="tab-{k}"{"" if i == 0 else " hidden"}>'
        + (_tabla_items(grupos[k]) if k in grupos else _tabla_diferencias(doc["quantityDiffs"])) + "</section>"
        for i, (k, _) in enumerate(pestanas))
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Informe de importación</title>
<style>{_CSS}</style></head><body><main>
<h1>Informe de importación desde Revit</h1>
<p class="meta">{html.escape(doc.get("sourceFileName") or doc["bimbridgeFile"])} · {estado} · inicio {html.escape(doc["startedAt"])}
· Archicad {html.escape(str(doc.get("archicadVersion") or "?"))} · Tapir {html.escape(str(doc.get("tapirVersion") or "?"))}</p>
{alerta}<div class="kpis">{kpis}</div>
<nav role="tablist" aria-label="Resultados">{botones}</nav>{paneles}
</main><script>{_JS}</script></body></html>"""
