using System.Text.Json;
using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Qué parámetros de Revit viajan como propiedades de Archicad (config/parameters_whitelist.json): los comunes a
/// todo elemento y los de cada categoría. Solo se exportan estos; no todos los de Revit.
/// </summary>
public sealed record ListaBlanca(
    string Grupo, bool IncluirTipo, IReadOnlyList<string> Comunes, IReadOnlyDictionary<string, IReadOnlyList<string>> PorCategoria)
{
    public const string Archivo = "parameters_whitelist.json";

    public static readonly ListaBlanca PorDefecto = new(
        "Revit", true,
        ["Marca", "Comentarios", "Fase de creación", "Código de montaje", "Descripción de montaje"],
        new Dictionary<string, IReadOnlyList<string>>
        {
            ["OST_Walls"] = ["Resistencia al fuego", "Función", "Área", "Volumen", "Longitud"],
            ["OST_Doors"] = ["Ancho", "Altura", "Resistencia al fuego", "Fabricante", "Modelo"],
            ["OST_Windows"] = ["Ancho", "Altura", "Altura de alféizar", "Fabricante"],
            ["OST_Floors"] = ["Área", "Volumen", "Espesor"],
            ["OST_Rooms"] = ["Departamento", "Ocupación", "Acabado de suelo", "Acabado de muro", "Acabado de techo"],
        });

    /// <summary>La misma lista con más nombres por categoría (los campos de las tablas).</summary>
    public ListaBlanca Con(IReadOnlyDictionary<string, IReadOnlyList<string>> extra)
    {
        var porCategoria = PorCategoria.ToDictionary(kv => kv.Key, kv => kv.Value);
        foreach (var (cat, nombres) in extra)
            porCategoria[cat] = (porCategoria.TryGetValue(cat, out var ya) ? ya : []).Concat(nombres).Distinct().ToList();
        return this with { PorCategoria = porCategoria };
    }

    /// <summary>Nombres a leer para un elemento de esa categoría, sin repetir y en orden.</summary>
    public IReadOnlyList<string> Nombres(string categoria) =>
        Comunes.Concat(PorCategoria.TryGetValue(categoria, out var propios) ? propios : []).Distinct().ToList();

    public static ListaBlanca Cargar(string? carpetaConfig)
    {
        var ruta = carpetaConfig is null ? null : Path.Combine(carpetaConfig, Archivo);
        return ruta is not null && File.Exists(ruta) ? Leer(File.ReadAllText(ruta)) : PorDefecto;
    }

    /// <summary>El JSON de config/parameters_whitelist.json.</summary>
    public string Texto()
    {
        var porCategoria = new JsonObject();
        foreach (var (cat, nombres) in PorCategoria.OrderBy(kv => kv.Key, StringComparer.Ordinal))
            porCategoria[cat] = new JsonArray(nombres.Select(n => (JsonNode)JsonValue.Create(n)!).ToArray());
        var raiz = new JsonObject
        {
            ["schemaVersion"] = Contrato.VersionEsquema,
            ["propertyGroup"] = Grupo,
            ["includeTypeParameters"] = IncluirTipo,
            ["common"] = new JsonArray(Comunes.Select(n => (JsonNode)JsonValue.Create(n)!).ToArray()),
            ["byCategory"] = porCategoria,
        };
        return raiz.ToJsonString(new JsonSerializerOptions
        {
            WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        }) + "\n";
    }

    public static ListaBlanca Leer(string json)
    {
        var raiz = JsonNode.Parse(json)?.AsObject() ?? throw new JsonException("La lista blanca está vacía.");
        static IReadOnlyList<string> Lista(JsonNode? n) =>
            n is JsonArray a ? a.Select(x => x?.GetValue<string>()).OfType<string>().ToList() : [];
        var porCategoria = new Dictionary<string, IReadOnlyList<string>>();
        if (raiz["byCategory"] is JsonObject cats)
            foreach (var (cat, lista) in cats) porCategoria[cat] = Lista(lista);
        return new ListaBlanca(
            raiz["propertyGroup"]?.GetValue<string>() ?? "Revit",
            raiz["includeTypeParameters"]?.GetValue<bool>() ?? true,
            Lista(raiz["common"]), porCategoria);
    }
}

/// <summary>Definición de un parámetro de Revit tal como va en model.parameterDefinitions.</summary>
public sealed record DefinicionParametro(
    string Nombre, string TipoDato, string Almacenamiento, string Unidad, bool EsEjemplar, string? BuiltIn = null,
    string? Guid = null);

/// <summary>Parámetros leídos: valores por UniqueId de elemento y las definiciones usadas.</summary>
public sealed record ParametrosExportados(
    IReadOnlyDictionary<string, IReadOnlyDictionary<string, object?>> Valores, IReadOnlyList<DefinicionParametro> Definiciones)
{
    public static readonly ParametrosExportados Vacio = new(new Dictionary<string, IReadOnlyDictionary<string, object?>>(), []);

    /// <summary>Junta los dos: por elemento, los valores de <paramref name="otros"/> se añaden (y mandan si se repite un nombre).</summary>
    public ParametrosExportados Con(ParametrosExportados otros)
    {
        var valores = Valores.ToDictionary(kv => kv.Key, kv => kv.Value.ToDictionary(x => x.Key, x => x.Value));
        foreach (var (uid, propios) in otros.Valores)
        {
            if (!valores.TryGetValue(uid, out var ya)) valores[uid] = ya = [];
            foreach (var (k, v) in propios) ya[k] = v;
        }
        var definiciones = Definiciones.ToDictionary(d => d.Nombre);
        foreach (var d in otros.Definiciones) definiciones.TryAdd(d.Nombre, d);
        return new ParametrosExportados(
            valores.ToDictionary(kv => kv.Key, kv => (IReadOnlyDictionary<string, object?>)kv.Value),
            definiciones.Values.OrderBy(d => d.Nombre, StringComparer.Ordinal).ToList());
    }
}

public static class PaqueteParametros
{
    /// <summary>Listas de model.elements que llevan elementos de modelo (las demás, como skipped, no).</summary>
    private static readonly HashSet<string> Excluidas = ["skipped"];

    /// <summary>(UniqueId, categoría) de cada elemento del modelo ya serializado: de ellos se leen los parámetros.</summary>
    public static IReadOnlyList<(string UniqueId, string Categoria)> Elementos(JsonObject modelo)
    {
        var salida = new List<(string, string)>();
        if (modelo["elements"] is not JsonObject elementos) return salida;
        foreach (var (lista, nodo) in elementos)
        {
            if (Excluidas.Contains(lista) || nodo is not JsonArray arr) continue;
            foreach (var e in arr.OfType<JsonObject>())
            {
                if (e["uniqueId"]?.GetValue<string>() is { } uid && e["category"]?.GetValue<string>() is { } cat)
                    salida.Add((uid, cat));
            }
        }
        return salida;
    }

    /// <summary>Pone `parameters` en cada elemento que tenga valores y `parameterDefinitions` en el modelo.</summary>
    public static void Anadir(JsonObject modelo, ParametrosExportados p)
    {
        if (p.Definiciones.Count == 0) return;
        if (modelo["elements"] is JsonObject elementos)
        {
            foreach (var (lista, nodo) in elementos)
            {
                if (Excluidas.Contains(lista) || nodo is not JsonArray arr) continue;
                foreach (var e in arr.OfType<JsonObject>())
                {
                    if (e["uniqueId"]?.GetValue<string>() is not { } uid || !p.Valores.TryGetValue(uid, out var valores) || valores.Count == 0)
                        continue;
                    var obj = new JsonObject();
                    foreach (var (nombre, valor) in valores) obj[nombre] = Valor(valor);
                    e["parameters"] = obj;
                }
            }
        }
        modelo["parameterDefinitions"] = new JsonArray(p.Definiciones.Select(d =>
        {
            var o = new JsonObject
            {
                ["name"] = d.Nombre, ["dataType"] = d.TipoDato, ["storageType"] = d.Almacenamiento, ["unit"] = d.Unidad,
                ["isInstance"] = d.EsEjemplar,
            };
            if (d.BuiltIn is not null) o["builtIn"] = d.BuiltIn;
            if (d.Guid is not null) o["guid"] = d.Guid;
            return (JsonNode)o;
        }).ToArray());
    }

    private static JsonNode? Valor(object? v) => v switch
    {
        null => null,
        string s => JsonValue.Create(s),
        bool b => JsonValue.Create(b),
        int i => JsonValue.Create(i),
        long l => JsonValue.Create(l),
        double d => JsonValue.Create(Math.Round(d, 6)),
        _ => JsonValue.Create(v.ToString()),
    };
}
