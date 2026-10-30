using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Vista de Revit tal como va en views.json. Las plantas llevan su nivel; secciones, alzados y detalles, su marco
/// (origen, dirección hacia el observador, arriba) y la caja de recorte en ese marco: x a la derecha, y hacia arriba,
/// z hacia el observador.
/// </summary>
public sealed record VistaExportada
{
    public required string UniqueId { get; init; }
    public required string Nombre { get; init; }
    /// <summary>FloorPlan, CeilingPlan, AreaPlan, EngineeringPlan, Section, Elevation, Detail, DraftingView, Legend o ThreeD.</summary>
    public required string Tipo { get; init; }
    /// <summary>Escala de la vista (100 = 1:100).</summary>
    public required int Escala { get; init; }
    public string? NivelUniqueId { get; init; }
    public string? Plantilla { get; init; }
    public Punto3? Origen { get; init; }
    public Punto3? Direccion { get; init; }
    public Punto3? Arriba { get; init; }
    public Punto3? CajaMin { get; init; }
    public Punto3? CajaMax { get; init; }
    public bool CajaActiva { get; init; }
    /// <summary>Distancia del plano lejano, si la vista recorta en profundidad.</summary>
    public double? Profundidad { get; init; }
    /// <summary>Textos, etiquetas, cotas, líneas de detalle y regiones rellenas, ya en el plano 2D de la vista.</summary>
    public IReadOnlyList<AnotacionExportada> Anotaciones { get; init; } = [];
    /// <summary>La vista como PDF o DWG dentro del paquete (external/…), si no se traduce entera.</summary>
    public string? ArchivoExterno { get; init; }

    /// <summary>
    /// Formato en que la vista viaja además como archivo: pdf si es 3D (Archicad no crea Documentos 3D desde fuera),
    /// dwg si tiene cotas (no se traducen y el DWG las conserva); null si se traduce entera.
    /// </summary>
    public string? FormatoExterno => Tipo == "ThreeD" ? "pdf"
        : Anotaciones.Any(a => a.Tipo == "dimension") ? "dwg"
        : null;

    /// <summary>N si Archicad la crea con su modelo; 2D si es una hoja de dibujo; X si no se traduce (3D).</summary>
    public string Ruta => Tipo switch
    {
        "DraftingView" or "Legend" => "2D",
        "ThreeD" => "X",
        _ => "N",
    };

    public static bool EsPlanta(string tipo) => tipo is "FloorPlan" or "CeilingPlan" or "AreaPlan" or "EngineeringPlan";

    public static bool EsCorte(string tipo) => tipo is "Section" or "Elevation" or "Detail";
}

public static class PaqueteVistas
{
    public const string Archivo = "views.json";
    public const string CarpetaExternos = "external";

    /// <summary>Nombre del archivo externo de una vista (sin extensión), sin caracteres que Windows no admite y sin repetir.</summary>
    public static string NombreExterno(VistaExportada v, ISet<string> usados)
    {
        var limpio = new string(v.Nombre.Select(ch => Path.GetInvalidFileNameChars().Contains(ch) || ch is '/' or '\\' or ':' or '{' or '}' ? '_' : ch).ToArray()).Trim();
        if (limpio.Length == 0) limpio = "vista";
        var nombre = limpio;
        for (var i = 2; !usados.Add(nombre.ToLowerInvariant()); i++) nombre = $"{limpio} ({i})";
        return nombre;
    }

    public static JsonObject Documento(IReadOnlyList<VistaExportada> vistas) => new()
    {
        ["schemaVersion"] = "4.0.0",
        ["views"] = new JsonArray(vistas.Select(v => (JsonNode)Vista(v)).ToArray()),
    };

    public static JsonObject Vista(VistaExportada v)
    {
        var e = new JsonObject
        {
            ["uniqueId"] = v.UniqueId, ["name"] = v.Nombre, ["viewType"] = v.Tipo, ["route"] = v.Ruta, ["scale"] = Math.Max(v.Escala, 1),
        };
        if (v.NivelUniqueId is { } nivel) e["levelUniqueId"] = nivel;
        e["templateName"] = string.IsNullOrWhiteSpace(v.Plantilla) ? null : v.Plantilla;
        if (VistaExportada.EsCorte(v.Tipo) && v is { Origen: { } o, Direccion: { } d, Arriba: { } a, CajaMin: { } min, CajaMax: { } max })
        {
            e["origin"] = Punto(o);
            e["viewDirection"] = Punto(d);
            e["upDirection"] = Punto(a);
            e["cropBox"] = new JsonObject { ["min"] = Punto(min), ["max"] = Punto(max), ["active"] = v.CajaActiva };
            if (v.Profundidad is { } p and > 0) e["farClipOffset"] = Math.Round(p, 6) + 0.0;
        }
        if (v.ArchivoExterno is { } externo) e["externalFile"] = externo;
        if (v.Anotaciones.Count > 0)
        {
            e["annotations"] = new JsonArray(v.Anotaciones.Select(a => (JsonNode)PaqueteAnotaciones.Anotacion(a)).ToArray());
        }
        return e;
    }

    private static JsonObject Punto(Punto3 p) => new()
    {
        ["x"] = Math.Round(p.X, 6) + 0.0, ["y"] = Math.Round(p.Y, 6) + 0.0, ["z"] = Math.Round(p.Z, 6) + 0.0,
    };
}
