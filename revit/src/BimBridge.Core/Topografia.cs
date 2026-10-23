namespace BimBridge.Core;

/// <summary>
/// Sólido topográfico (o superficie topográfica antigua) de Revit (contrato: <c>elements.topography</c>): el contorno 3D
/// de su cara superior y los puntos interiores de la forma, con cotas absolutas.
/// </summary>
public sealed record TopografiaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    /// <summary>OST_Toposolid u OST_Topography.</summary>
    public required string Categoria { get; init; }
    public string? NombreTipo { get; init; }
    public string? NivelUniqueId { get; init; }
    public required IReadOnlyList<Punto3> Contorno { get; init; }
    public required IReadOnlyList<Punto3> Puntos { get; init; }
    /// <summary>Espesor del sólido bajo la cara superior; null en la superficie antigua, que no tiene.</summary>
    public double? Espesor { get; init; }
    /// <summary>Si es una subdivisión, el sólido del que sale.</summary>
    public string? SubdivisionDe { get; init; }
    public string? Comentarios { get; init; }
}
