"""Cliente de la API JSON de Archicad con validación previa de cada comando de Tapir.

Habla el mismo protocolo que el paquete oficial `archicad` (POST a localhost:19723),
sin dependencias externas, para que funcione con el Python que tenga el equipo.
"""
from __future__ import annotations

import json
import http.client
import urllib.error
from collections import deque
import urllib.request
from dataclasses import dataclass, field

from . import VERSION_TAPIR_MINIMA
from .diario import Diario, SinRespuesta
from .errores import ErrorArchicad
from .validacion_tapir import ValidadorTapir, validador_por_defecto

PUERTO_POR_DEFECTO = 19723
# Lecturas con una respuesta por elemento, en el mismo orden.
LECTURAS_LARGAS = {"GetDetailsOfElements", "Get3DBoundingBoxes", "GetPropertyValuesOfElements"}
MAX_LECTURA = 500


@dataclass
class LlamadaRegistrada:
    comando: str
    parametros: object
    respuesta: object = None


@dataclass
class ClienteArchicad:
    puerto: int = PUERTO_POR_DEFECTO
    timeout: float = 120.0
    validador: ValidadorTapir = field(default_factory=validador_por_defecto)
    validar_respuestas: bool = True
    # Solo las últimas llamadas: guardarlas todas retenía en memoria cada malla enviada (cientos de MB en un modelo real).
    historial: deque[LlamadaRegistrada] = field(default_factory=lambda: deque(maxlen=50))
    # Dónde se anota lo que se va creando, mientras dura una importación (lo pone importacion.importar).
    diario: Diario | None = None

    # --- transporte -------------------------------------------------------------
    def _post(self, cuerpo: dict) -> dict:
        datos = json.dumps(cuerpo).encode("utf-8")
        peticion = urllib.request.Request(
            f"http://127.0.0.1:{self.puerto}", data=datos, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(peticion, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (OSError, http.client.HTTPException) as exc:
            # URLError es un OSError; también lo son agotar el tiempo o que Archicad se cierre a mitad de la respuesta.
            motivo = getattr(exc, "reason", None) or str(exc) or type(exc).__name__
            nombre = (cuerpo.get("parameters") or {}).get("addOnCommandId", {}).get("commandName") or cuerpo.get("command", "?")
            raise SinRespuesta(nombre, f"sin conexión con Archicad en el puerto {self.puerto} ({motivo})") from exc

    def api(self, comando: str, parametros: dict | None = None) -> dict:
        """Comando de la API oficial, p. ej. 'API.IsAlive'."""
        cuerpo: dict = {"command": comando}
        if parametros is not None:
            cuerpo["parameters"] = parametros
        r = self._post(cuerpo)
        if not r.get("succeeded"):
            err = r.get("error", {})
            raise ErrorArchicad(comando, err.get("message", json.dumps(r)), err.get("code"))
        return r.get("result", {})

    # --- Tapir ------------------------------------------------------------------
    def tapir(self, comando: str, parametros: dict | None = None) -> dict:
        """Valida y ejecuta un comando de Tapir. Si el payload no es válido, no se envía."""
        elementos = (parametros or {}).get("elements")
        if comando in LECTURAS_LARGAS and isinstance(elementos, list) and len(elementos) > MAX_LECTURA:
            # Miles de elementos en una sola lectura agotan el tiempo de espera: por partes, y se juntan aquí.
            juntos: dict = {}
            for i in range(0, len(elementos), MAX_LECTURA):
                parte = self.tapir(comando, {**parametros, "elements": elementos[i:i + MAX_LECTURA]})
                for k, v in parte.items():
                    juntos[k] = juntos[k] + v if isinstance(v, list) and k in juntos else v
            return juntos
        self.validador.validar_entrada(comando, parametros)
        registro = LlamadaRegistrada(comando, parametros)
        self.historial.append(registro)

        resultado = self.api(
            "API.ExecuteAddOnCommand",
            {
                "addOnCommandId": {"commandNamespace": "TapirCommand", "commandName": comando},
                "addOnCommandParameters": parametros or {},
            },
        )
        respuesta = resultado.get("addOnCommandResponse", {})
        registro.respuesta = respuesta
        if isinstance(respuesta, dict) and "error" in respuesta and len(respuesta) == 1:
            err = respuesta["error"]
            raise ErrorArchicad(comando, err.get("message", ""), err.get("code"))
        if self.validar_respuestas:
            # Los comandos por lotes devuelven {"error": …} en lugar del elemento que falló;
            # eso lo trata quien llama, así que no cuenta como respuesta inesperada.
            problemas = self.validador.problemas_salida(comando, _sin_errores_por_elemento(respuesta))
            if problemas:
                # La respuesta no coincide con el esquema: probablemente otra versión de Tapir.
                raise ErrorArchicad(comando, "respuesta inesperada: " + "; ".join(map(str, problemas[:3])))
        return respuesta

    # --- comprobaciones de arranque --------------------------------------------
    def version_tapir(self) -> tuple[int, ...]:
        v = self.tapir("GetAddOnVersion")["version"]
        return tuple(int(p) for p in v.split("."))

    def comprobar_requisitos(self) -> dict:
        """Archicad vivo y Tapir ≥ 1.7.0. Lanza ErrorArchicad si algo falta."""
        if not self.api("API.IsAlive").get("isAlive"):
            raise ErrorArchicad("API.IsAlive", "Archicad responde pero no está listo")
        producto = self.api("API.GetProductInfo")
        version = self.version_tapir()
        if version < VERSION_TAPIR_MINIMA:
            minima = ".".join(map(str, VERSION_TAPIR_MINIMA))
            raise ErrorArchicad("GetAddOnVersion", f"Tapir {'.'.join(map(str, version))} es anterior a la mínima {minima}")
        return {"archicad": producto, "tapir": ".".join(map(str, version))}


def _sin_errores_por_elemento(respuesta: object) -> object:
    if not isinstance(respuesta, dict):
        return respuesta
    return {k: [e for e in v if not (isinstance(e, dict) and set(e) == {"error"})] if isinstance(v, list) else v
            for k, v in respuesta.items()}
