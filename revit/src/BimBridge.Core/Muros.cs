namespace BimBridge.Core;

/// <summary>Punto o vector en planta, en metros.</summary>
public readonly record struct Punto2(double X, double Y);

/// <summary>
/// Segmento en planta del contrato (<c>curva2</c>). Un arco lleva centro, radio y ángulo con signo:
/// positivo si va en sentido antihorario de inicio a fin, visto desde +Z.
/// </summary>
public sealed record Curva2(Punto2 Inicio, Punto2 Fin, Punto2? Centro = null, double? Radio = null, double? Angulo = null)
{
    public bool EsArco => Angulo is not null;
}

/// <summary>Muro de Revit ya en metros y en el origen elegido (contrato: <c>elements.walls</c>).</summary>
public sealed record MuroExportado
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    /// <summary>Basic, Curtain, Stacked o StackedMember.</summary>
    public required string Clase { get; init; }
    public string? PadreApiladoUniqueId { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    public required Curva2 Curva { get; init; }
    /// <summary>Nombre del contrato de WALL_KEY_REF_PARAM (WallCenterline, CoreFaceExterior…).</summary>
    public required string LineaUbicacion { get; init; }
    public required double Ancho { get; init; }
    /// <summary>Normal hacia el exterior, en planta. En curvos, en el punto medio.</summary>
    public required Punto2 Orientacion { get; init; }
    public required bool Volteado { get; init; }
    public required double DesfaseBase { get; init; }
    public required double Altura { get; init; }
    public string? NivelSuperiorUniqueId { get; init; }
    public double DesfaseSuperior { get; init; }
    /// <summary>unconnected, topConstraint o geometry.</summary>
    public required string FuenteAltura { get; init; }
    public bool Estructural { get; init; }
    /// <summary>N (nativo) o G (Forma con su cuerpo: muros cortina).</summary>
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Malla cerrada o abierta, en coordenadas del modelo (metros).</summary>
public sealed record MallaExportada(IReadOnlyList<Punto3> Vertices, IReadOnlyList<int[]> Caras, bool Cerrada);

/// <summary>Elemento que el exportador vio y no trasladó, con el motivo.</summary>
public sealed record OmitidoExportado(string UniqueId, string Categoria, string Motivo);

/// <summary>Reglas de los muros que no dependen de la API de Revit.</summary>
public static class GeometriaMuros
{
    /// <summary>WALL_KEY_REF_PARAM (enum WallLocationLine de Revit) → nombre del contrato.</summary>
    public static string LineaUbicacion(int valor) => valor switch
    {
        0 => "WallCenterline",
        1 => "CoreCenterline",
        2 => "FinishFaceExterior",
        3 => "FinishFaceInterior",
        4 => "CoreFaceExterior",
        5 => "CoreFaceInterior",
        _ => throw new ArgumentOutOfRangeException(nameof(valor), valor, "Línea de ubicación desconocida."),
    };

    /// <summary>
    /// Arco de Revit → curva del contrato. Revit recorre el arco en sentido antihorario alrededor de su
    /// normal: si la normal mira hacia abajo, visto desde +Z es horario y el ángulo va negativo.
    /// </summary>
    public static Curva2 Arco(Punto2 centro, double radio, Punto2 inicio, Punto2 fin, double barrido, double normalZ)
    {
        if (radio <= 0 || barrido <= 0)
        {
            throw new ArgumentException("Arco sin radio o sin barrido.");
        }
        return new Curva2(inicio, fin, centro, radio, normalZ >= 0 ? barrido : -barrido);
    }

    /// <summary>
    /// Normal exterior de un muro curvo en el punto medio del arco. El exterior de un muro curvo mira siempre
    /// hacia fuera del centro o siempre hacia el centro; el sentido se toma de la normal que da Revit,
    /// comparándola con el radio en el inicio, el medio y el final (vale aunque Revit la dé en un extremo).
    /// </summary>
    public static Punto2 OrientacionArco(Curva2 arco, Punto2 orientacionRevit)
    {
        if (!arco.EsArco || arco.Centro is not { } c)
        {
            throw new ArgumentException("No es un arco.", nameof(arco));
        }
        var a0 = Math.Atan2(arco.Inicio.Y - c.Y, arco.Inicio.X - c.X);
        var angulo = arco.Angulo!.Value;
        var mejor = 0.0;
        foreach (var t in new[] { a0, a0 + angulo / 2, a0 + angulo })
        {
            var producto = Math.Cos(t) * orientacionRevit.X + Math.Sin(t) * orientacionRevit.Y;
            if (Math.Abs(producto) > Math.Abs(mejor)) mejor = producto;
        }
        if (Math.Abs(mejor) < 1e-6)
        {
            throw new ArgumentException("La normal de Revit no indica hacia qué lado está el exterior.");
        }
        var medio = a0 + angulo / 2;
        var signo = mejor > 0 ? 1.0 : -1.0;
        return new Punto2(signo * Math.Cos(medio), signo * Math.Sin(medio));
    }

    /// <summary>Vector unitario en planta. Lanza si es nulo.</summary>
    public static Punto2 Unitario(Punto2 v)
    {
        var n = Math.Sqrt(v.X * v.X + v.Y * v.Y);
        if (n < 1e-9) throw new ArgumentException("Vector nulo.");
        return new Punto2(v.X / n, v.Y / n);
    }

    /// <summary>
    /// Altura real del muro y de dónde sale. Unido arriba a cubierta o losa: hasta la Z más alta de su geometría
    /// (Archicad no tiene esa unión). Con restricción superior: hasta el nivel superior más su desfase. Si no: la
    /// altura sin conexión.
    /// </summary>
    public static (double Altura, string Fuente) Altura(
        double cotaNivelBase, double desfaseBase, double? cotaNivelSuperior, double desfaseSuperior,
        double alturaSinConexion, bool unidoArriba, double? zMaximaGeometria)
    {
        var baseMuro = cotaNivelBase + desfaseBase;
        if (unidoArriba && zMaximaGeometria is { } z && z - baseMuro > 0)
        {
            return (z - baseMuro, "geometry");
        }
        if (cotaNivelSuperior is { } arriba && arriba + desfaseSuperior - baseMuro > 0)
        {
            return (arriba + desfaseSuperior - baseMuro, "topConstraint");
        }
        return (alturaSinConexion, "unconnected");
    }
}
