using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>Una familia de líneas paralelas de un patrón de relleno de Revit (FillGrid), en metros.</summary>
/// <param name="Angulo">Dirección de las líneas, radianes, antihorario desde X.</param>
/// <param name="Separacion">Distancia perpendicular entre dos líneas (FillGrid.Offset).</param>
/// <param name="Corrimiento">Desplazamiento a lo largo de la línea entre una y la siguiente (FillGrid.Shift).</param>
/// <param name="Segmentos">Trazo, hueco, trazo, hueco… Vacío: línea continua.</param>
public sealed record LineaTrama(double Angulo, double OrigenX, double OrigenY, double Separacion, double Corrimiento,
    IReadOnlyList<double> Segmentos);

/// <summary>Patrón de relleno de Revit. DeModelo: medidas reales; si no, medidas en el papel (patrón de dibujo).</summary>
public sealed record TramaExportada(string Nombre, bool DeModelo, bool Solida, IReadOnlyList<LineaTrama> Lineas);

/// <summary>Imagen de la apariencia del material. Origen: ruta en el equipo (no viaja); Archivo: dentro del paquete.</summary>
/// <param name="Ancho">Tamaño real de la imagen repetida, en metros.</param>
/// <param name="Ajustes">Cambios que hay que hacer a la copia de la imagen; null: viaja tal cual.</param>
public sealed record TexturaExportada(string Origen, string Archivo, double Ancho, double Alto, double Giro,
    AjustesImagen? Ajustes = null);

public static class Tramas
{
    public const string CarpetaTexturas = "textures";

    public static JsonObject Json(TramaExportada t) => new()
    {
        ["name"] = t.Nombre,
        ["target"] = t.DeModelo ? "model" : "drafting",
        ["solid"] = t.Solida,
        ["grids"] = new JsonArray(t.Lineas.Select(l => (JsonNode)new JsonObject
        {
            ["angle"] = Math.Round(l.Angulo, 9),
            ["origin"] = new JsonObject { ["x"] = Math.Round(l.OrigenX, 6), ["y"] = Math.Round(l.OrigenY, 6) },
            ["offset"] = Math.Round(l.Separacion, 6),
            ["shift"] = Math.Round(l.Corrimiento, 6),
            ["segments"] = new JsonArray(l.Segmentos.Select(s => (JsonNode)Math.Round(s, 6)).ToArray()),
        }).ToArray()),
    };

    public static JsonObject Json(TexturaExportada t) => new()
    {
        ["file"] = t.Archivo,
        ["width"] = Math.Round(t.Ancho, 6),
        ["height"] = Math.Round(t.Alto, 6),
        ["rotation"] = Math.Round(t.Giro, 9),
    };

    /// <summary>
    /// Ruta de la imagen dentro del paquete: textures/&lt;archivo&gt;, sin caracteres raros. La misma imagen usada por
    /// varios materiales viaja una vez; dos imágenes distintas con el mismo nombre no se pisan. Con ajustes (tinte,
    /// mezcla…) hay un archivo por combinación.
    /// </summary>
    /// <param name="asignadas">Origen (en minúsculas) → ruta ya dada.</param>
    public static string RutaTextura(string origen, IDictionary<string, string> asignadas,
        AjustesImagen? ajustes = null)
    {
        var clave = origen.Replace('\\', '/').ToLowerInvariant();
        if (ajustes is not null) clave += "|" + ajustes.Clave;
        if (asignadas.TryGetValue(clave, out var ya)) return ya;
        var nombre = origen[(origen.LastIndexOfAny(['/', '\\']) + 1)..];
        var punto = nombre.LastIndexOf('.');
        var (baseNombre, ext) = punto > 0 ? (nombre[..punto], nombre[punto..].ToLowerInvariant()) : (nombre, "");
        var limpio = new string(baseNombre.Select(ch => char.IsAsciiLetterOrDigit(ch) || ch is '-' or '_' ? ch : '_').ToArray());
        if (limpio.Length == 0) limpio = "textura";
        if (ajustes is not null) limpio += "_" + ajustes.Clave;
        var usadas = asignadas.Values.Select(v => v.ToLowerInvariant()).ToHashSet();
        var ruta = $"{CarpetaTexturas}/{limpio}{ext}";
        for (var i = 2; usadas.Contains(ruta.ToLowerInvariant()); i++) ruta = $"{CarpetaTexturas}/{limpio}_{i}{ext}";
        asignadas[clave] = ruta;
        return ruta;
    }
}
