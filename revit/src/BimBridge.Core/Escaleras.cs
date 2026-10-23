namespace BimBridge.Core;

/// <summary>Tramo recto de una escalera: su eje (centro del ancho) de abajo arriba y sus cotas absolutas.</summary>
public sealed record TramoExportado(string UniqueId, Punto2 Inicio, Punto2 Fin, double Ancho, int Contrahuellas,
    double CotaBase, double CotaSuperior);

/// <summary>Descanso: contorno en planta y cota absoluta de su cara superior.</summary>
public sealed record DescansoExportado(string UniqueId, BucleExportado Contorno, double Cota, double Espesor);

/// <summary>Escalera de Revit (contrato: <c>elements.stairs</c>). Sin tramos si viaja como Forma (ruta G).</summary>
public sealed record EscaleraExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    public string? NivelSuperiorUniqueId { get; init; }
    public required double CotaBase { get; init; }
    public required double CotaSuperior { get; init; }
    public required double Contrahuella { get; init; }
    public required double Huella { get; init; }
    public IReadOnlyList<TramoExportado> Tramos { get; init; } = [];
    public IReadOnlyList<DescansoExportado> Descansos { get; init; } = [];
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Barandilla de Revit (contrato: <c>elements.railings</c>). Siempre viaja como Forma.</summary>
public sealed record BarandillaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    public required IReadOnlyList<Curva3> Camino { get; init; }
    public required double Altura { get; init; }
    public string? AnfitrionUniqueId { get; init; }
    public required string ClaveGeometria { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Reglas de escaleras que no dependen de la API de Revit.</summary>
public static class GeometriaEscaleras
{
    /// <summary>
    /// Eje de un tramo recto a partir de su huella en planta: <paramref name="direccion"/> es hacia dónde sube.
    /// Se toma el centro del ancho, así no importa la justificación con que se dibujó en Revit.
    /// </summary>
    public static (Punto2 Inicio, Punto2 Fin, double Ancho) Eje(IReadOnlyList<Punto2> huella, Punto2 direccion)
    {
        var largo = Math.Sqrt(direccion.X * direccion.X + direccion.Y * direccion.Y);
        var d = new Punto2(direccion.X / largo, direccion.Y / largo);
        var n = new Punto2(-d.Y, d.X);
        var a = huella.Select(p => p.X * d.X + p.Y * d.Y).ToList();
        var b = huella.Select(p => p.X * n.X + p.Y * n.Y).ToList();
        var medio = (b.Min() + b.Max()) / 2;
        Punto2 En(double s) => new(s * d.X + medio * n.X, s * d.Y + medio * n.Y);
        return (En(a.Min()), En(a.Max()), b.Max() - b.Min());
    }
}
