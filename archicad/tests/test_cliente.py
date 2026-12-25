"""El cliente nunca envía un payload inválido a Archicad."""
import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from bimbridge_ac.cliente import ClienteArchicad
from bimbridge_ac.diario import SinRespuesta
from bimbridge_ac.errores import ErrorArchicad, PayloadInvalido


class _ArchicadFalso(BaseHTTPRequestHandler):
    recibidos: list = []
    version = "1.7.1"

    def do_POST(self):  # noqa: N802
        cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).recibidos.append(cuerpo)
        cmd = cuerpo["command"]
        if cmd == "API.IsAlive":
            r = {"succeeded": True, "result": {"isAlive": True}}
        elif cmd == "API.GetProductInfo":
            r = {"succeeded": True, "result": {"version": 29, "buildNumber": 3000, "languageCode": "INT"}}
        elif cmd == "API.ExecuteAddOnCommand":
            nombre = cuerpo["parameters"]["addOnCommandId"]["commandName"]
            if nombre == "GetAddOnVersion":
                resp = {"version": type(self).version}
            elif nombre == "ShowAlert":
                resp = {"clickedButton": 1}
            else:
                resp = {"error": {"code": 1, "message": "no simulado"}}
            r = {"succeeded": True, "result": {"addOnCommandResponse": resp}}
        else:
            r = {"succeeded": False, "error": {"code": 2, "message": "desconocido"}}
        datos = json.dumps(r).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def log_message(self, *a):
        pass


@pytest.fixture
def archicad():
    _ArchicadFalso.recibidos = []
    _ArchicadFalso.version = "1.7.1"
    srv = HTTPServer(("127.0.0.1", 0), _ArchicadFalso)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    yield srv.server_address[1], _ArchicadFalso
    srv.shutdown()


def test_payload_invalido_no_llega_a_archicad(archicad, validador):
    puerto, falso = archicad
    c = ClienteArchicad(puerto=puerto, validador=validador)
    with pytest.raises(PayloadInvalido):
        c.tapir("CreateWalls", {"wallsData": [{"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 1, "y": 0},
                                              "referenceLine": "OutsideFace"}]})
    assert falso.recibidos == []


def test_hola_con_showalert(archicad, validador):
    puerto, falso = archicad
    c = ClienteArchicad(puerto=puerto, validador=validador)
    r = c.tapir("ShowAlert", {"alertType": "information", "title": "BIM Bridge", "message": "Hola", "button1": "Aceptar"})
    assert r == {"clickedButton": 1}
    enviado = falso.recibidos[-1]["parameters"]
    assert enviado["addOnCommandId"] == {"commandNamespace": "TapirCommand", "commandName": "ShowAlert"}


def test_requisitos_ok(archicad, validador):
    puerto, _ = archicad
    info = ClienteArchicad(puerto=puerto, validador=validador).comprobar_requisitos()
    assert info["tapir"] == "1.7.1"


def test_requisitos_tapir_antiguo(archicad, validador):
    puerto, falso = archicad
    falso.version = "1.6.0"
    with pytest.raises(ErrorArchicad, match="anterior a la mínima 1.7.0"):
        ClienteArchicad(puerto=puerto, validador=validador).comprobar_requisitos()


def test_error_de_tapir_no_se_silencia(archicad, validador):
    puerto, _ = archicad
    with pytest.raises(ErrorArchicad, match="no simulado"):
        ClienteArchicad(puerto=puerto, validador=validador).tapir("GetStories")


def test_sin_archicad_da_error_claro(validador):
    with pytest.raises(ErrorArchicad, match="sin conexión"):
        ClienteArchicad(puerto=1, timeout=1, validador=validador).api("API.IsAlive")


def test_una_lectura_larga_va_por_partes_y_vuelve_entera(monkeypatch):
    c = ClienteArchicad()
    enviados = []

    def api(comando, parametros=None):
        elementos = parametros["addOnCommandParameters"]["elements"]
        enviados.append(len(elementos))
        return {"addOnCommandResponse": {"boundingBoxes3D": [
            {"boundingBox3D": {"xMin": float(int(e["elementId"]["guid"][-12:])), "yMin": 0.0, "zMin": 0.0,
                               "xMax": 1.0, "yMax": 1.0, "zMax": 1.0}} for e in elementos]}}
    monkeypatch.setattr(c, "api", api)
    elementos = [{"elementId": {"guid": f"00000000-0000-4000-8000-{i:012d}"}} for i in range(1201)]
    cajas = c.tapir("Get3DBoundingBoxes", {"elements": elementos})["boundingBoxes3D"]
    assert enviados == [500, 500, 201]
    assert [int(x["boundingBox3D"]["xMin"]) for x in cajas] == list(range(1201))


@pytest.mark.parametrize("fallo", [TimeoutError("timed out"), ConnectionResetError("cerrado"),
                                   http.client.RemoteDisconnected("cerrado sin contestar")])
def test_si_archicad_no_contesta_el_error_llega_al_informe(monkeypatch, fallo):
    def urlopen(*_a, **_k):
        raise fallo
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    with pytest.raises(SinRespuesta, match="GetStories.*sin conexión con Archicad"):
        ClienteArchicad().tapir("GetStories")
