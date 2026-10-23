namespace BimBridge.Core;

/// <summary>Habitación de Revit (contrato: <c>elements.rooms</c>). Llega a Archicad como zona.</summary>
public sealed record HabitacionExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string NivelUniqueId { get; init; }
    public required string Nombre { get; init; }
    public required string Numero { get; init; }
    public string? Departamento { get; init; }
    public string? Ocupacion { get; init; }
    /// <summary>Finish, Center, CoreCenter o CoreBoundary: de dónde sale el contorno.</summary>
    public required string Limite { get; init; }
    /// <summary>Primer bucle = exterior; los demás, huecos (pilares exentos, patios).</summary>
    public required IReadOnlyList<BucleExportado> Contorno { get; init; }
    public required double Area { get; init; }
    public double Perimetro { get; init; }
    public double? Volumen { get; init; }
    public double DesfaseBase { get; init; }
    public string? LimiteSuperiorUniqueId { get; init; }
    public double DesfaseLimite { get; init; }
    public double AlturaSinLimite { get; init; }
    public Punto2? PuntoEtiqueta { get; init; }
    public string? Comentarios { get; init; }
}
