namespace BimBridge.Core;

/// <summary>Puerta o ventana de Revit ya en metros y en el origen elegido (contrato: <c>elements.doors/windows</c>).</summary>
public sealed record AberturaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    /// <summary>OST_Doors u OST_Windows.</summary>
    public required string Categoria { get; init; }
    public required string TipoUniqueId { get; init; }
    public required string Familia { get; init; }
    public required string NombreTipo { get; init; }
    public string? NivelUniqueId { get; init; }
    public required string AnfitrionUniqueId { get; init; }
    public required Punto3 Ubicacion { get; init; }
    /// <summary>Desde el inicio del muro hasta el centro, sobre su línea (longitud de arco en curvos).</summary>
    public required double DistanciaAnfitrion { get; init; }
    public required double Ancho { get; init; }
    public required double Alto { get; init; }
    /// <summary>typeParameter, instanceParameter o geometry.</summary>
    public required string FuenteAncho { get; init; }
    public required string FuenteAlto { get; init; }
    public required double Alfeizar { get; init; }
    public required bool CaraVolteada { get; init; }
    public required bool ManoVolteada { get; init; }
    public bool Espejada { get; init; }
    /// <summary>FacingOrientation en planta: hacia dónde abre la hoja.</summary>
    public required Punto2 Cara { get; init; }
    /// <summary>HandOrientation en planta: hacia dónde queda la bisagra, desde el centro.</summary>
    public required Punto2 Mano { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Hueco de Revit (contrato: <c>elements.openings</c>). En muro: contorno en planta y cotas absolutas.</summary>
public sealed record HuecoExportado
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string Categoria { get; init; }
    public string? AnfitrionUniqueId { get; init; }
    public string? NivelUniqueId { get; init; }
    public required IReadOnlyList<Punto2> Contorno { get; init; }
    public required bool EsRectangular { get; init; }
    public double? CotaInferior { get; init; }
    public double? CotaSuperior { get; init; }
}

/// <summary>Reglas de puertas, ventanas y huecos que no dependen de la API de Revit.</summary>
public static class MedidasAbertura
{
    /// <summary>
    /// Primera medida que exista, en este orden: parámetro de ejemplar, de tipo y geometría. Nunca un valor
    /// inventado: si no hay ninguna, null (la abertura se omite con su motivo).
    /// </summary>
    public static (double Valor, string Fuente)? Elegir(double? ejemplar, double? tipo, double? geometria)
    {
        if (ejemplar is > 0) return (ejemplar.Value, "instanceParameter");
        if (tipo is > 0) return (tipo.Value, "typeParameter");
        if (geometria is > 0) return (geometria.Value, "geometry");
        return null;
    }

    /// <summary>Hueco rectangular en un muro recto: rectángulo en planta del ancho del muro entre las dos esquinas.</summary>
    public static IReadOnlyList<Punto2> RectanguloEnMuro(Punto2 a, Punto2 b, Punto2 normal, double espesor)
    {
        var n = GeometriaMuros.Unitario(normal);
        var h = espesor / 2;
        return
        [
            new(a.X + n.X * h, a.Y + n.Y * h), new(b.X + n.X * h, b.Y + n.Y * h),
            new(b.X - n.X * h, b.Y - n.Y * h), new(a.X - n.X * h, a.Y - n.Y * h),
        ];
    }
}
