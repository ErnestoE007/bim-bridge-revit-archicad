using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Tabla de planificación de Revit tal como va en schedules/&lt;nombre&gt;.json: su definición (campos, filtros, orden)
/// para que los datos y el Listado de Archicad se puedan rehacer, y sus celdas formateadas tal como las ve Revit para la
/// copia 2D. Anchos y altos en metros de papel.
/// </summary>
public sealed record TablaExportada
{
    public required string UniqueId { get; init; }
    public required string Nombre { get; init; }
    public string? Categoria { get; init; }
    public bool Desglosada { get; init; } = true;
    public IReadOnlyList<CampoTabla> Campos { get; init; } = [];
    public IReadOnlyList<FiltroTabla> Filtros { get; init; } = [];
    public IReadOnlyList<OrdenTabla> Orden { get; init; } = [];
    public bool TotalGeneral { get; init; }
    public IReadOnlyList<IReadOnlyList<string>> Cabecera { get; init; } = [];
    public IReadOnlyList<IReadOnlyList<string>> Cuerpo { get; init; } = [];
    public IReadOnlyList<double> AnchosColumna { get; init; } = [];
    public IReadOnlyList<double> AltosCabecera { get; init; } = [];
    public IReadOnlyList<double> AltosCuerpo { get; init; } = [];
}

public sealed record CampoTabla(string Nombre, string Encabezado, string? Parametro, string? BuiltIn, bool Calculado,
    string? Formula, bool Oculto, string Totales);

public sealed record FiltroTabla(string Campo, string Operador, object? Valor);

public sealed record OrdenTabla(string Campo, string Orden, bool Cabecera, bool Pie);

public static class PaqueteTablas
{
    public const string Carpeta = "schedules";

    /// <summary>Ruta dentro del paquete: el nombre de la tabla sin los caracteres que Windows no admite.</summary>
    public static string Ruta(TablaExportada t, ISet<string> usadas)
    {
        var limpio = new string(t.Nombre.Select(ch => Path.GetInvalidFileNameChars().Contains(ch) || ch is '/' or '\\' ? '_' : ch)
            .ToArray()).Trim().TrimEnd('.');
        if (limpio.Length == 0) limpio = "Tabla";
        var ruta = $"{Carpeta}/{limpio}.json";
        for (var n = 2; !usadas.Add(ruta.ToLowerInvariant()); n++) ruta = $"{Carpeta}/{limpio} ({n}).json";
        return ruta;
    }

    public static JsonObject Documento(TablaExportada t)
    {
        var e = new JsonObject
        {
            ["schemaVersion"] = "4.0.0",
            ["uniqueId"] = t.UniqueId,
            ["name"] = t.Nombre,
            ["category"] = t.Categoria,
            ["isItemized"] = t.Desglosada,
            ["fields"] = new JsonArray(t.Campos.Select(c => (JsonNode)new JsonObject
            {
                ["name"] = c.Nombre, ["heading"] = c.Encabezado, ["parameterName"] = c.Parametro, ["builtIn"] = c.BuiltIn,
                ["isCalculated"] = c.Calculado, ["formula"] = c.Formula, ["isHidden"] = c.Oculto, ["totals"] = c.Totales,
                ["propertyName"] = NombrePropiedad(c),
            }).ToArray()),
        };
        if (t.Filtros.Count > 0)
        {
            e["filters"] = new JsonArray(t.Filtros.Select(f =>
            {
                var o = new JsonObject { ["field"] = f.Campo, ["operator"] = f.Operador };
                if (f.Valor is not null) o["value"] = JsonValue.Create(f.Valor);
                return (JsonNode)o;
            }).ToArray());
        }
        if (t.Orden.Count > 0)
        {
            e["sortGroup"] = new JsonArray(t.Orden.Select(o => (JsonNode)new JsonObject
            {
                ["field"] = o.Campo, ["order"] = o.Orden, ["showHeader"] = o.Cabecera, ["showFooter"] = o.Pie,
            }).ToArray());
        }
        e["showGrandTotal"] = t.TotalGeneral;
        e["table"] = new JsonObject
        {
            ["header"] = Filas(t.Cabecera),
            ["body"] = Filas(t.Cuerpo),
            ["columnWidths"] = Numeros(t.AnchosColumna),
            ["headerRowHeights"] = Numeros(t.AltosCabecera),
            ["bodyRowHeights"] = Numeros(t.AltosCuerpo),
        };
        e["csvFile"] = null;
        return e;
    }

    /// <summary>Propiedad de Archicad (grupo «Revit») donde llega el campo: la del parámetro o, si es calculado, una con
    /// su nombre. Null si el campo no es de un parámetro (p. ej. Recuento).</summary>
    public static string? NombrePropiedad(CampoTabla c) => c.Calculado || c.Parametro is not null ? c.Nombre : null;

    /// <summary>Parámetros que las tablas muestran, por categoría: viajan como propiedades aunque no estén en la lista
    /// blanca, para que los Listados de Archicad puedan usarlos. Los calculados van aparte (sus valores se leen de la
    /// tabla).</summary>
    public static IReadOnlyDictionary<string, IReadOnlyList<string>> CamposPorCategoria(IEnumerable<TablaExportada> tablas) =>
        tablas.Where(t => t.Categoria is not null)
            .GroupBy(t => t.Categoria!)
            .ToDictionary(g => g.Key, g => (IReadOnlyList<string>)g
                .SelectMany(t => t.Campos.Where(c => !c.Calculado && c.Parametro is not null).Select(c => c.Nombre))
                .Distinct().ToList());

    private static JsonArray Filas(IReadOnlyList<IReadOnlyList<string>> filas) =>
        new(filas.Select(f => (JsonNode)new JsonArray(f.Select(c => (JsonNode)c).ToArray())).ToArray());

    private static JsonArray Numeros(IReadOnlyList<double> valores) =>
        new(valores.Select(v => (JsonNode)(Math.Round(v, 6) + 0.0)).ToArray());
}
