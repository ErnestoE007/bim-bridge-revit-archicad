namespace BimBridge.Core;

/// <summary>
/// Tubería, conducto, bandeja, accesorio, terminal o equipo de instalaciones (contrato: <c>elements.mep</c>). Siempre
/// lleva su cuerpo exacto en <c>geometryKey</c>; los tramos rectos llevan además su eje y su sección.
/// </summary>
public sealed record InstalacionExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string Categoria { get; init; }
    /// <summary>duct, pipe, cableTray, equipment, terminal o fitting.</summary>
    public required string Sistema { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public string? NivelUniqueId { get; init; }
    public Curva3? Eje { get; init; }
    public SeccionExportada? Seccion { get; init; }
    /// <summary>Nombre del sistema de Revit (p. ej. «Agua fría doméstica 1»).</summary>
    public string? NombreSistema { get; init; }
    public required string ClaveGeometria { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}
