using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>Una opción de diseño de Revit (model.designOptions): su conjunto, su nombre y si es la principal.</summary>
public sealed record OpcionDiseno(string UniqueId, string Conjunto, string Nombre, bool Principal);

/// <summary>Opciones de diseño del documento y en cuál está cada elemento exportado (los del modelo principal no salen).</summary>
public sealed record OpcionesExportadas(IReadOnlyList<OpcionDiseno> Opciones, IReadOnlyDictionary<string, string> OpcionDeElemento)
{
    public static readonly OpcionesExportadas Vacio = new([], new Dictionary<string, string>());
}

public static class PaqueteOpciones
{
    /// <summary>Pone `designOptions` en el modelo y `designOptionUniqueId` en cada elemento que está en una opción.</summary>
    public static void Anadir(JsonObject modelo, OpcionesExportadas o)
    {
        if (o.Opciones.Count == 0) return;
        modelo["designOptions"] = new JsonArray(o.Opciones.Select(x => (JsonNode)new JsonObject
        {
            ["uniqueId"] = x.UniqueId, ["setName"] = x.Conjunto, ["name"] = x.Nombre, ["isPrimary"] = x.Principal,
        }).ToArray());
        if (modelo["elements"] is not JsonObject elementos) return;
        foreach (var (lista, nodo) in elementos)
        {
            if (lista == "skipped" || nodo is not JsonArray arr) continue;
            foreach (var e in arr.OfType<JsonObject>())
            {
                if (e["uniqueId"]?.GetValue<string>() is { } uid && o.OpcionDeElemento.TryGetValue(uid, out var opcion))
                    e["designOptionUniqueId"] = opcion;
            }
        }
    }
}
