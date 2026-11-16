using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Un modelo de Revit vinculado (model.links). Viaja como paquete propio dentro del anfitrión
/// (links/&lt;nombre&gt;.bimbridge) con la geometría ya en coordenadas del anfitrión: en Archicad se importa en su
/// propio archivo y se coloca como módulo vinculado en el origen, sin giro.
/// </summary>
/// <param name="Origen">Dónde cae el origen interno del vínculo, en coordenadas del paquete (m).</param>
/// <param name="EjeX">Eje X del vínculo en coordenadas del paquete.</param>
public sealed record VinculoExportado(string UniqueId, string Archivo, Punto3 Origen, Punto3 EjeX, string? Paquete);

public static class Vinculos
{
    public const string Carpeta = "links";

    /// <summary>Casilla del paso 1 del asistente.</summary>
    public const string Clave = "VINCULOS";

    /// <summary>Ruta del paquete del vínculo dentro del anfitrión, sin caracteres que Windows no admite y sin repetir.</summary>
    public static string Ruta(string archivo, ISet<string> usadas)
    {
        // Sin Path.GetFileNameWithoutExtension: en Windows «a:b.rvt» se lee como unidad «a:» y se perdía «a».
        var nombre = archivo[(archivo.LastIndexOfAny(['/', '\\']) + 1)..];
        var punto = nombre.LastIndexOf('.');
        if (punto > 0) nombre = nombre[..punto];
        var limpio = new string(nombre.Select(ch => Path.GetInvalidFileNameChars().Contains(ch) || ch is '/' or '\\' or ':' ? '_' : ch).ToArray()).Trim();
        if (limpio.Length == 0) limpio = "vinculo";
        var ruta = $"{Carpeta}/{limpio}.bimbridge";
        for (var i = 2; !usadas.Add(ruta.ToLowerInvariant()); i++) ruta = $"{Carpeta}/{limpio} ({i}).bimbridge";
        return ruta;
    }

    /// <summary>Pone `links` en el modelo.</summary>
    public static void Anadir(JsonObject modelo, IReadOnlyList<VinculoExportado> vinculos)
    {
        if (vinculos.Count == 0) return;
        modelo["links"] = new JsonArray(vinculos.Select(v =>
        {
            var ejeY = new Punto3(-v.EjeX.Y, v.EjeX.X, 0);
            return (JsonNode)new JsonObject
            {
                ["uniqueId"] = v.UniqueId,
                ["fileName"] = v.Archivo,
                ["transform"] = new JsonObject
                {
                    ["origin"] = Punto(v.Origen),
                    ["basisX"] = Punto(v.EjeX),
                    ["basisY"] = Punto(ejeY),
                    ["basisZ"] = Punto(new Punto3(0, 0, 1)),
                },
                ["bimbridgeFile"] = v.Paquete,
            };
        }).ToArray());
    }

    private static JsonObject Punto(Punto3 p) => new() { ["x"] = p.X, ["y"] = p.Y, ["z"] = p.Z };
}
