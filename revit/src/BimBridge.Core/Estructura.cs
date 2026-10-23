namespace BimBridge.Core;

/// <summary>Segmento 3D del contrato (<c>curva3</c>): recta o arco. Ángulo positivo = antihorario visto desde la normal.</summary>
public sealed record Curva3(Punto3 Inicio, Punto3 Fin, Punto3? Centro = null, double? Radio = null, Punto3? Normal = null,
    double? Angulo = null)
{
    public bool EsArco => Angulo is not null;
}

/// <summary>Sección de pilar o viga en coordenadas locales de la familia. Forma: rectangular o circular.</summary>
public sealed record SeccionExportada(string Forma, double Ancho, double Fondo);

/// <summary>Pilar de Revit (contrato: <c>elements.columns</c>).</summary>
public sealed record ColumnaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    /// <summary>OST_StructuralColumns u OST_Columns.</summary>
    public required string Categoria { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    /// <summary>Centro de la sección en la base; z = cota absoluta de la base.</summary>
    public required Punto3 Ubicacion { get; init; }
    /// <summary>Giro en planta del eje x local de la sección (antihorario).</summary>
    public required double Giro { get; init; }
    public required SeccionExportada Seccion { get; init; }
    public required double DesfaseBase { get; init; }
    public required double Altura { get; init; }
    public string? NivelSuperiorUniqueId { get; init; }
    public double? DesfaseSuperior { get; init; }
    /// <summary>Eje de un pilar inclinado (de la base a la cabeza).</summary>
    public Curva3? Inclinado { get; init; }
    public bool Estructural { get; init; }
    public string? MaterialUniqueId { get; init; }
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Viga de Revit (contrato: <c>elements.beams</c>).</summary>
public sealed record VigaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    /// <summary>Línea de ubicación, en cotas absolutas.</summary>
    public required Curva3 Eje { get; init; }
    public required SeccionExportada Seccion { get; init; }
    /// <summary>Giro de la sección alrededor del eje.</summary>
    public required double Giro { get; init; }
    /// <summary>Top, Center, Origin o Bottom.</summary>
    public required string JustificacionZ { get; init; }
    /// <summary>Left, Center, Origin o Right.</summary>
    public required string JustificacionY { get; init; }
    public double DesfaseZ { get; init; }
    public double DesfaseY { get; init; }
    public string? MaterialUniqueId { get; init; }
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Cimentación de Revit (contrato: <c>elements.foundations</c>).</summary>
public sealed record CimentacionExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    /// <summary>isolated, wall o slab.</summary>
    public required string Clase { get; init; }
    public required double Espesor { get; init; }
    public required double CotaSuperior { get; init; }
    /// <summary>Zapata aislada: centro de la cara superior.</summary>
    public Punto3? Ubicacion { get; init; }
    public double Giro { get; init; }
    public double? Ancho { get; init; }
    public double? Largo { get; init; }
    public string? MuroUniqueId { get; init; }
    /// <summary>Zapata corrida y losa de cimentación.</summary>
    public IReadOnlyList<BucleExportado> Contorno { get; init; } = [];
    public string? MaterialUniqueId { get; init; }
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Reglas de pilares, vigas y cimentaciones que no dependen de la API de Revit.</summary>
public static class GeometriaEstructura
{
    /// <summary>3 %: lo que puede separarse el área real de la sección de la de un rectángulo o un círculo.</summary>
    private const double ToleranciaArea = 0.03;
    private const double Tolerancia = 0.001;

    /// <summary>
    /// Forma de la sección a partir de la geometría local: <paramref name="ancho"/> y <paramref name="fondo"/> son la
    /// caja de la sección y <paramref name="area"/> su área real (volumen entre largo). Rectangular si llena la caja,
    /// circular si es cuadrada y su área es la del círculo inscrito. Null si no es ninguna de las dos (perfil).
    /// </summary>
    public static SeccionExportada? Seccion(double ancho, double fondo, double area)
    {
        if (ancho <= Tolerancia || fondo <= Tolerancia || area <= 0) return null;
        if (Math.Abs(area - ancho * fondo) <= ToleranciaArea * ancho * fondo)
            return new SeccionExportada("rectangular", ancho, fondo);
        var circulo = Math.PI * ancho * ancho / 4;
        if (Math.Abs(ancho - fondo) <= Tolerancia && Math.Abs(area - circulo) <= ToleranciaArea * circulo)
            return new SeccionExportada("circular", ancho, ancho);
        return null;
    }

    /// <summary>Z_JUSTIFICATION de Revit (0 arriba, 1 centro, 2 origen, 3 abajo) → contrato.</summary>
    public static string JustificacionZ(int valor) => valor switch
    {
        0 => "Top",
        1 => "Center",
        2 => "Origin",
        _ => "Bottom",
    };

    /// <summary>Y_JUSTIFICATION de Revit (0 izquierda, 1 centro, 2 origen, 3 derecha) → contrato.</summary>
    public static string JustificacionY(int valor) => valor switch
    {
        0 => "Left",
        1 => "Center",
        2 => "Origin",
        _ => "Right",
    };
}
