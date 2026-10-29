"""Quita del Mapa de Vistas las carpetas «Revit» y «Revit (n)» que dejó la primera importación de vistas."""
import json, re, urllib.request

def tapir(cmd, p=None):
    body = json.dumps({"command": "API.ExecuteAddOnCommand", "parameters": {"addOnCommandId": {"commandNamespace": "TapirCommand", "commandName": cmd}, "addOnCommandParameters": p or {}}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:19723", body, {"Content-Type": "application/json"})))
    return r["result"]["addOnCommandResponse"]

raiz = tapir("GetNavigatorItemTree", {"navigatorMapId": "PublicViewMap"})["navigatorItemTree"]
proyecto = raiz["children"][0]["navigatorItem"]
revit = [h["navigatorItem"] for h in proyecto.get("children", [])
         if h["navigatorItem"]["type"] == "FolderItem" and re.fullmatch(r"Revit( \(\d+\))?", h["navigatorItem"]["name"])]
print([n["name"] for n in revit])
print(tapir("DeleteNavigatorItems", {"navigatorItemIds": [{"navigatorItemId": n["navigatorItemId"]} for n in revit]}))
