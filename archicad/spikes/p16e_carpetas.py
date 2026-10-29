"""P16e: cómo se ven las carpetas del Mapa de Vistas en GetNavigatorItemTree."""
import json, urllib.request

def tapir(cmd, p=None):
    body = json.dumps({"command": "API.ExecuteAddOnCommand", "parameters": {"addOnCommandId": {"commandNamespace": "TapirCommand", "commandName": cmd}, "addOnCommandParameters": p or {}}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:19723", body, {"Content-Type": "application/json"})))
    return r["result"]["addOnCommandResponse"]

def ver(n, nivel=0):
    datos = {k: v for k, v in n.items() if k != "children"}
    if nivel < 3:
        print("  " * nivel + json.dumps(datos, ensure_ascii=False))
    for h in n.get("children", []):
        ver(h["navigatorItem"], nivel + 1)

ver(tapir("GetNavigatorItemTree", {"navigatorMapId": "PublicViewMap"})["navigatorItemTree"])
