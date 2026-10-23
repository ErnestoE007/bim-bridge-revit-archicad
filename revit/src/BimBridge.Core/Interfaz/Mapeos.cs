using System.Text.Json;
using System.Text.Json.Nodes;

namespace BimBridge.Core.Interfaz;

public enum EstadoMapeo
{
    /// <summary>Hay una regla exacta para este tipo o familia.</summary>
    Mapeado,
    /// <summary>No hay regla propia; se usa el favorito por defecto de la categoría.</summary>
    PorDefecto,
    /// <summary>No hay regla ni favorito por defecto: se marca en ámbar.</summary>
    Falta,
}

/// <summary>Un tipo de Revit en uso, como lo lee el exportador.</summary>
public sealed record TipoEnUso(string Categoria, string? Familia, string Tipo, int Cantidad);

/// <summary>Una familia cargable en uso (mobiliario, sanitarios, genéricos).</summary>
public sealed record FamiliaEnUso(string Categoria, string Familia, int Cantidad);

/// <summary>
/// Las dos tablas del paso 2: tipo de Revit → favorito de Archicad (config/type_to_favorite.json) y
/// familia → objeto GDL (config/family_to_gdl.json). Se leen, se editan y se guardan en el mismo formato,
/// conservando lo que el asistente no toca (favoritos por defecto, mapas de parámetros).
/// </summary>
public sealed class Mapeos
{
    private readonly JsonObject _favoritos;
    private readonly JsonObject _gdl;

    private Mapeos(JsonObject favoritos, JsonObject gdl)
    {
        _favoritos = favoritos;
        _gdl = gdl;
    }

    public static Mapeos Vacio() => new(
        new JsonObject { ["schemaVersion"] = Contrato.VersionEsquema, ["defaults"] = new JsonObject(), ["mappings"] = new JsonArray() },
        new JsonObject { ["schemaVersion"] = Contrato.VersionEsquema, ["mappings"] = new JsonArray() });

    public static Mapeos Desde(string jsonFavoritos, string jsonGdl) =>
        new(Objeto(jsonFavoritos, "type_to_favorite.json"), Objeto(jsonGdl, "family_to_gdl.json"));

    /// <summary>Lee la carpeta config/ del repositorio. Si falta un archivo, empieza vacío.</summary>
    public static Mapeos Cargar(string carpetaConfig)
    {
        var vacio = Vacio();
        var fav = Path.Combine(carpetaConfig, ArchivoFavoritos);
        var gdl = Path.Combine(carpetaConfig, ArchivoGdl);
        return new Mapeos(
            File.Exists(fav) ? Objeto(File.ReadAllText(fav), ArchivoFavoritos) : vacio._favoritos,
            File.Exists(gdl) ? Objeto(File.ReadAllText(gdl), ArchivoGdl) : vacio._gdl);
    }

    public const string ArchivoFavoritos = "type_to_favorite.json";
    public const string ArchivoGdl = "family_to_gdl.json";

    public void Guardar(string carpetaConfig)
    {
        Directory.CreateDirectory(carpetaConfig);
        File.WriteAllText(Path.Combine(carpetaConfig, ArchivoFavoritos), Texto(_favoritos));
        File.WriteAllText(Path.Combine(carpetaConfig, ArchivoGdl), Texto(_gdl));
    }

    /// <summary>Un solo archivo con las dos tablas, para llevar los mapeos a otro proyecto.</summary>
    public string Exportar() => Texto(new JsonObject
    {
        ["schemaVersion"] = Contrato.VersionEsquema,
        ["typeToFavorite"] = _favoritos.DeepClone(),
        ["familyToGdl"] = _gdl.DeepClone(),
    });

    /// <summary>Importa un archivo hecho con <see cref="Exportar"/>. Las reglas importadas mandan sobre las actuales.</summary>
    public int Importar(string json)
    {
        var doc = Objeto(json, "el archivo de mapeos");
        var n = 0;
        foreach (var m in Reglas(doc["typeToFavorite"]))
        {
            PonerFavorito(Texto(m, "category"), Texto(m, "familyName"), Texto(m, "typeName") ?? "", Texto(m, "favoriteName"));
            n++;
        }
        foreach (var m in Reglas(doc["familyToGdl"]))
        {
            PonerGdl(Texto(m, "category"), Texto(m, "familyName") ?? "", Texto(m, "libraryPartName"));
            n++;
        }
        if (doc["typeToFavorite"]?["defaults"] is JsonObject defectos)
        {
            foreach (var (cat, valor) in defectos)
            {
                ((JsonObject)_favoritos["defaults"]!)[cat] = valor?.DeepClone();
            }
        }
        if (n == 0 && doc["typeToFavorite"] is null && doc["familyToGdl"] is null)
        {
            throw new FormatException("El archivo no tiene mapeos de BIM Bridge (faltan typeToFavorite y familyToGdl).");
        }
        return n;
    }

    // --- Favoritos ---------------------------------------------------------------------

    public (string? Favorito, EstadoMapeo Estado) Favorito(string categoria, string? familia, string tipo)
    {
        var regla = BuscarFavorito(categoria, familia, tipo);
        if (regla is not null)
        {
            return (Texto(regla, "favoriteName"), EstadoMapeo.Mapeado);
        }
        var defecto = Texto(_favoritos["defaults"], categoria);
        return defecto is null ? (null, EstadoMapeo.Falta) : (defecto, EstadoMapeo.PorDefecto);
    }

    /// <summary>Pone o quita (con favorito vacío) la regla de un tipo.</summary>
    public void PonerFavorito(string? categoria, string? familia, string tipo, string? favorito)
    {
        if (categoria is null) return;
        var lista = (JsonArray)_favoritos["mappings"]!;
        var actual = BuscarFavorito(categoria, familia, tipo);
        if (actual is not null) lista.Remove(actual);
        if (string.IsNullOrWhiteSpace(favorito)) return;
        var regla = new JsonObject { ["category"] = categoria };
        if (!string.IsNullOrEmpty(familia)) regla["familyName"] = familia;
        regla["typeName"] = tipo;
        regla["favoriteName"] = favorito.Trim();
        lista.Add(regla);
    }

    private JsonObject? BuscarFavorito(string categoria, string? familia, string tipo) =>
        Reglas(_favoritos).FirstOrDefault(m =>
            Texto(m, "category") == categoria && Texto(m, "typeName") == tipo &&
            (Texto(m, "familyName") is not { } f || f == familia));

    // --- Objetos GDL -------------------------------------------------------------------

    public (string? Objeto, EstadoMapeo Estado) Gdl(string categoria, string familia)
    {
        var regla = BuscarGdl(categoria, familia);
        return regla is null ? (null, EstadoMapeo.Falta) : (Texto(regla, "libraryPartName"), EstadoMapeo.Mapeado);
    }

    public void PonerGdl(string? categoria, string familia, string? objeto)
    {
        var lista = (JsonArray)_gdl["mappings"]!;
        var actual = BuscarGdl(categoria, familia);
        if (string.IsNullOrWhiteSpace(objeto))
        {
            if (actual is not null) lista.Remove(actual);
            return;
        }
        if (actual is not null)
        {
            // Se conserva el mapa de parámetros que ya tuviera.
            actual["libraryPartName"] = objeto.Trim();
            return;
        }
        var regla = new JsonObject();
        if (categoria is not null) regla["category"] = categoria;
        regla["familyName"] = familia;
        regla["libraryPartName"] = objeto.Trim();
        lista.Add(regla);
    }

    private JsonObject? BuscarGdl(string? categoria, string familia) =>
        Reglas(_gdl).FirstOrDefault(m =>
            Texto(m, "familyName") == familia && Texto(m, "typeName") is null &&
            (Texto(m, "category") is not { } c || categoria is null || c == categoria));

    // --- utilidades --------------------------------------------------------------------

    private static IEnumerable<JsonObject> Reglas(JsonNode? doc) =>
        (doc?["mappings"] as JsonArray)?.OfType<JsonObject>().ToList() ?? [];

    private static string? Texto(JsonNode? nodo, string clave) =>
        nodo?[clave] is JsonValue v && v.TryGetValue<string>(out var s) ? s : null;

    private static JsonObject Objeto(string json, string origen)
    {
        try
        {
            if (JsonNode.Parse(json) is JsonObject o)
            {
                o["mappings"] ??= new JsonArray();
                return o;
            }
        }
        catch (JsonException ex)
        {
            throw new FormatException($"No se puede leer {origen}: {ex.Message}", ex);
        }
        throw new FormatException($"{origen} no es un objeto JSON.");
    }

    private static string Texto(JsonNode nodo) => nodo.ToJsonString(EscritorPaquete.Opciones) + "\n";
}

/// <summary>Sugerencias para los mapeos que faltan: el favorito de Archicad con el nombre más parecido.</summary>
public static class Sugerencias
{
    /// <summary>Por debajo de este parecido (0 a 1) no se sugiere nada.</summary>
    public const double Minimo = 0.6;

    public static string? MasParecido(string nombre, IEnumerable<string> candidatos)
    {
        string? mejor = null;
        var puntos = Minimo;
        foreach (var c in candidatos)
        {
            var p = Parecido(nombre, c);
            if (p > puntos || (p == puntos && mejor is null))
            {
                (mejor, puntos) = (c, p);
            }
        }
        return mejor;
    }

    /// <summary>Mezcla de palabras compartidas y distancia de edición, sin acentos ni mayúsculas.</summary>
    public static double Parecido(string a, string b)
    {
        var x = Normalizar(a);
        var y = Normalizar(b);
        if (x.Length == 0 || y.Length == 0) return 0;
        if (x == y) return 1;
        var px = Palabras(x);
        var py = Palabras(y);
        var comunes = px.Intersect(py).Count();
        var palabras = comunes == 0 ? 0 : 2.0 * comunes / (px.Count + py.Count);
        var edicion = 1.0 - (double)Distancia(x, y) / Math.Max(x.Length, y.Length);
        // "90 x 210" dentro de "Puerta 90x210": se comparan también sin espacios.
        var cx = x.Replace(" ", "");
        var cy = y.Replace(" ", "");
        var corto = Math.Min(cx.Length, cy.Length);
        // Un trozo corto ("sill" dentro de "silla") no basta: hacen falta 5 letras o más.
        var contenido = corto >= 5 && (cx.Contains(cy) || cy.Contains(cx)) ? 0.8 : 0;
        return Math.Max(contenido, Math.Max(palabras, edicion));
    }

    private static readonly char[] Separadores = [' ', '-', '_', '.', ',', '(', ')', '/'];

    private static HashSet<string> Palabras(string s) => s.Split(Separadores, StringSplitOptions.RemoveEmptyEntries).ToHashSet();

    private static string Normalizar(string s)
    {
        var d = s.Normalize(System.Text.NormalizationForm.FormD);
        var sb = new System.Text.StringBuilder();
        foreach (var ch in d)
        {
            if (System.Globalization.CharUnicodeInfo.GetUnicodeCategory(ch) != System.Globalization.UnicodeCategory.NonSpacingMark)
                sb.Append(char.ToLowerInvariant(ch));
        }
        return string.Join(' ', sb.ToString().Split(' ', StringSplitOptions.RemoveEmptyEntries));
    }

    private static int Distancia(string a, string b)
    {
        var previa = new int[b.Length + 1];
        var actual = new int[b.Length + 1];
        for (var j = 0; j <= b.Length; j++) previa[j] = j;
        for (var i = 1; i <= a.Length; i++)
        {
            actual[0] = i;
            for (var j = 1; j <= b.Length; j++)
            {
                var coste = a[i - 1] == b[j - 1] ? 0 : 1;
                actual[j] = Math.Min(Math.Min(actual[j - 1] + 1, previa[j] + 1), previa[j - 1] + coste);
            }
            (previa, actual) = (actual, previa);
        }
        return previa[b.Length];
    }
}
