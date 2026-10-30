using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Fases de Revit. Archicad no tiene fases, sino un estado de reforma por elemento (Existente, Derribo, Nuevo), y
/// Tapir no deja ponerlo. Por eso cada elemento lleva tres propiedades: su fase de creación, la de derribo y el
/// estado de reforma que le toca respecto a la última fase del proyecto, para seleccionarlos por él en Archicad.
/// </summary>
public static class Fases
{
    public const string Creacion = "Fase de creación";
    public const string Derribo = "Fase de derribo";
    public const string Estado = "Estado de reforma";

    public const string Existente = "Existente";
    public const string Derribado = "Derribo";
    public const string Nuevo = "Nuevo";

    /// <summary>
    /// Estado de reforma respecto a la última fase: derribado en cualquier fase → Derribo; creado en la última →
    /// Nuevo; creado antes y no derribado → Existente. Los índices son la posición en el orden de fases del proyecto.
    /// </summary>
    public static string EstadoReforma(int creada, int? derribada, int ultima) =>
        derribada is not null && derribada <= ultima ? Derribado
        : creada >= ultima ? Nuevo
        : Existente;

    /// <summary>Los tres valores de un elemento, como parámetros exportados (la fase de derribo solo si la tiene).</summary>
    public static IReadOnlyDictionary<string, object?> Valores(IReadOnlyList<string> fases, int creada, int? derribada)
    {
        var ultima = fases.Count - 1;
        var valores = new Dictionary<string, object?>
        {
            [Creacion] = fases[creada],
            [Estado] = EstadoReforma(creada, derribada, ultima),
        };
        if (derribada is { } d) valores[Derribo] = fases[d];
        return valores;
    }

    /// <summary>Las definiciones de las tres propiedades (texto, de ejemplar).</summary>
    public static IReadOnlyList<DefinicionParametro> Definiciones(bool conDerribo) =>
        new[] { Creacion, Estado }.Concat(conDerribo ? [Derribo] : Array.Empty<string>())
            .Select(n => new DefinicionParametro(n, "", "String", "", true)).ToList();

    /// <summary>Pone `phases` (nombre y orden) en el modelo.</summary>
    public static void Anadir(JsonObject modelo, IReadOnlyList<string> fases)
    {
        if (fases.Count == 0) return;
        modelo["phases"] = new JsonArray(fases.Select((n, i) => (JsonNode)new JsonObject { ["name"] = n, ["sequence"] = i }).ToArray());
    }
}
