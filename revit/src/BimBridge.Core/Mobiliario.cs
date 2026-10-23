namespace BimBridge.Core;

/// <summary>
/// Ejemplar de una familia cargable: mobiliario, aparatos sanitarios o modelo genérico (contrato:
/// <c>elements.familyInstances</c>). Siempre lleva su cuerpo exacto en <c>geometryKey</c>: en Archicad va como objeto
/// GDL si hay mapeo y el objeto existe en la biblioteca, y si no, como Forma con ese cuerpo.
/// </summary>
public sealed record EjemplarFamiliaExportado
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string Categoria { get; init; }
    public required string Familia { get; init; }
    public required string NombreTipo { get; init; }
    public required string TipoUniqueId { get; init; }
    public required string NivelUniqueId { get; init; }
    /// <summary>Punto de inserción, cota absoluta.</summary>
    public required Punto3 Ubicacion { get; init; }
    /// <summary>Giro en planta del eje x local, en radianes.</summary>
    public required double Giro { get; init; }
    public required bool Espejado { get; init; }
    public bool CaraInvertida { get; init; }
    public bool ManoInvertida { get; init; }
    /// <summary>Caja en coordenadas locales de la familia (x ancho, y fondo, z alto).</summary>
    public required Punto3 Tamano { get; init; }
    public string? AnfitrionUniqueId { get; init; }
    public string? GrupoUniqueId { get; init; }
    public string? OpcionDisenoUniqueId { get; init; }
    public required string ClaveGeometria { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Familia in situ: solo geometría (contrato: <c>elements.genericForms</c>), con el cuerpo en coordenadas del modelo.</summary>
public sealed record FormaGenericaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string Categoria { get; init; }
    public string? Familia { get; init; }
    public string? NivelUniqueId { get; init; }
    public required string ClaveGeometria { get; init; }
    public string? GrupoUniqueId { get; init; }
    public string? Comentarios { get; init; }
}
