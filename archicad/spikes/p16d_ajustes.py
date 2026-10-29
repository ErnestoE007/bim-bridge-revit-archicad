"""P16d: qué devuelve GetViewSettings de verdad (para el esquema)."""
import json, urllib.request

def tapir(cmd, p=None):
    body = json.dumps({"command": "API.ExecuteAddOnCommand", "parameters": {"addOnCommandId": {"commandNamespace": "TapirCommand", "commandName": cmd}, "addOnCommandParameters": p or {}}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:19723", body, {"Content-Type": "application/json"})))
    return r["result"]["addOnCommandResponse"]

def hojas(n, out):
    if n.get("type") != "FolderItem":
        out.append(n)
    for h in n.get("children", []):
        hojas(h["navigatorItem"], out)
    return out

arbol = tapir("GetNavigatorItemTree", {"navigatorMapId": "PublicViewMap"})["navigatorItemTree"]
items = hojas(arbol, [])[:3]
print(json.dumps(tapir("GetViewSettings", {"navigatorItemIds": [{"navigatorItemId": i["navigatorItemId"]} for i in items]}), indent=1, ensure_ascii=False))
