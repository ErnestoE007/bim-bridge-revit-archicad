"""La comprobación rápida tiene que decir lo mismo que jsonschema en todos los esquemas de Tapir."""
import copy
import random

import pytest
from jsonschema import Draft202012Validator

from bimbridge_ac import _compilado


def _ejemplo(s, defs, azar, hondo=0):
    """Un dato que cumple (casi siempre) el esquema."""
    if "$ref" in s:
        return _ejemplo(defs[s["$ref"][8:]], defs, azar, hondo + 1)
    for k in ("oneOf", "anyOf"):
        if k in s:
            return _ejemplo(azar.choice(s[k]), defs, azar, hondo + 1)
    if "enum" in s:
        return azar.choice(s["enum"])
    tipo = s.get("type", "object" if "properties" in s else "string")
    tipo = azar.choice(tipo) if isinstance(tipo, list) else tipo
    if tipo == "object":
        pedidas = set(s.get("required", ()))
        return {n: _ejemplo(v, defs, azar, hondo + 1) for n, v in s.get("properties", {}).items()
                if n in pedidas or (hondo < 6 and azar.random() < 0.6)}
    if tipo == "array":
        n = max(s.get("minItems", 0), 0 if hondo > 6 else azar.randint(0, 2))
        return [_ejemplo(s.get("items", {}), defs, azar, hondo + 1) for _ in range(n)]
    return {"string": "3F2A9C1E-5B7D-4E8A-9C0F-1A2B3C4D5E6F", "number": 1.5, "integer": 2, "boolean": True, "null": None}[tipo]


def _estropear(dato, azar):
    """Cambia algo al azar: un valor, un campo que falta o uno que sobra."""
    dato = copy.deepcopy(dato)
    nodos = []

    def ver(x):
        if isinstance(x, (dict, list)):
            nodos.append(x)
            for v in x.values() if isinstance(x, dict) else x:
                ver(v)
    ver(dato)
    if not nodos:
        return azar.choice([None, 0, "x", [], {}])
    nodo = azar.choice(nodos)
    valor = azar.choice([None, -1, 0, 2.0, 2.5, True, "", "x", [], {}, [1], {"a": 1}])
    if isinstance(nodo, dict):
        accion = azar.random()
        if nodo and accion < 0.4:
            del nodo[azar.choice(sorted(nodo))]
        elif nodo and accion < 0.8:
            nodo[azar.choice(sorted(nodo))] = valor
        else:
            nodo["campoQueSobra"] = valor
    elif nodo and azar.random() < 0.7:
        nodo[azar.randrange(len(nodo))] = valor
    else:
        nodo.append(valor)
    return dato


@pytest.mark.parametrize("lado", ["entrada", "salida"])
def test_dice_lo_mismo_que_jsonschema(validador, lado):
    azar = random.Random(29)
    buenos = malos = 0
    for comando in validador.comandos:
        esquema = validador._info(comando)[lado]
        if esquema is None:
            continue
        rapido = _compilado.compilar(esquema, validador._defs)
        assert rapido is not None, f"{comando}.{lado} usa algo que la comprobación rápida no entiende"
        lento = validador._validador(comando, lado)
        for _ in range(6):
            bueno = _ejemplo(esquema, validador._defs, azar)
            for dato in (bueno, _estropear(bueno, azar), _estropear(bueno, azar)):
                esperado = lento.is_valid(dato)
                assert rapido(dato) == esperado, f"{comando}.{lado}: {dato!r}"
                buenos += esperado
                malos += not esperado
    assert buenos > 500 and malos > 500


def test_ante_una_palabra_desconocida_decide_jsonschema():
    assert _compilado.compilar({"type": "string", "contains": {}}, {}) is None
    assert _compilado.compilar({"$ref": "otro.json"}, {}) is None


def test_una_definicion_que_se_contiene_a_si_misma():
    defs = {"Nodo": {"type": "object", "properties": {"hijos": {"type": "array", "items": {"$ref": "#/$defs/Nodo"}}},
                     "additionalProperties": False}}
    prueba = _compilado.compilar({"$ref": "#/$defs/Nodo"}, defs)
    for dato in ({"hijos": [{"hijos": []}]}, {"hijos": [{"hijos": [{"x": 1}]}]}):
        assert prueba(dato) == Draft202012Validator({"$ref": "#/$defs/Nodo", "$defs": defs}).is_valid(dato)


def test_un_si_rapido_del_contrato_tambien_lo_es_de_jsonschema(_caso_patron):
    """En el contrato, un «no» rápido solo significa «que lo mire jsonschema»; un «sí» tiene que ser exacto."""
    from bimbridge_ac import contrato
    azar = random.Random(4)
    malos = 0
    for archivo, doc in _caso_patron["archivos"].items():
        esquema = contrato.esquema_para(archivo)
        if esquema is None:
            continue
        rapido, lento = contrato._rapido(esquema), contrato.validador_de(esquema)
        assert rapido is not None, f"{esquema} usa algo que la comprobación rápida no entiende"
        assert rapido(doc), f"{archivo} es bueno y la comprobación rápida lo rechaza"
        for _ in range(60):
            dato = _estropear(doc, azar)
            if rapido(dato):
                assert lento.is_valid(dato)
            else:
                malos += 1
    assert malos > 100
    for otro in ("mapping_state.schema.json", "report.schema.json"):
        assert contrato._rapido(otro) is not None
