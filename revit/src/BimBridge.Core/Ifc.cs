using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>Un elemento que viaja por IFC (elements.ifc del modelo): Archicad lo fusiona desde ifc/elementos.ifc.</summary>
public sealed record ElementoIfc(string UniqueId, string Categoria, string Nombre, string IfcGuid);

/// <summary>
/// Fase 17 · vía IFC: las categorías que el usuario elige (muros cortina y barandillas) salen en un IFC de Revit en
/// vez de como Forma; en Archicad se fusionan y se buscan por su GlobalId para darles capa y propiedades.
/// </summary>
public static class Ifc
{
    public const string Archivo = "ifc/elementos.ifc";
    public const string Lista = "ifc";

    private const string Alfabeto = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$";

    /// <summary>GlobalId de IFC (22 caracteres) de un GUID, como lo comprime el exportador IFC de Revit.</summary>
    public static string GlobalId(Guid guid)
    {
        var hex = guid.ToString("N");
        var b = Enumerable.Range(0, 16).Select(i => Convert.ToByte(hex.Substring(2 * i, 2), 16)).ToArray();
        var salida = new char[22];
        Escribir(b[0], 2, salida, 0);
        for (var i = 0; i < 5; i++)
            Escribir((b[1 + 3 * i] << 16) | (b[2 + 3 * i] << 8) | b[3 + 3 * i], 4, salida, 2 + 4 * i);
        return new string(salida);
    }

    private static void Escribir(int valor, int digitos, char[] salida, int desde)
    {
        for (var i = digitos - 1; i >= 0; i--)
        {
            salida[desde + i] = Alfabeto[valor % 64];
            valor /= 64;
        }
    }

    /// <summary>Pone `elements.ifc` y `ifcFile` en el modelo.</summary>
    public static void Anadir(JsonObject modelo, IReadOnlyList<ElementoIfc> elementos)
    {
        if (elementos.Count == 0 || modelo["elements"] is not JsonObject lista) return;
        lista[Lista] = new JsonArray(elementos.Select(e => (JsonNode)new JsonObject
        {
            ["uniqueId"] = e.UniqueId, ["category"] = e.Categoria, ["typeName"] = e.Nombre, ["route"] = "H",
            ["ifcGuid"] = e.IfcGuid,
        }).ToArray());
        modelo["ifcFile"] = Archivo;
    }
}
