namespace BimBridge.Core;

/// <summary>Punto o vector en metros.</summary>
public readonly record struct Punto3(double X, double Y, double Z);

/// <summary>Origen de coordenadas que el usuario elige al exportar (contrato: <c>location.origin</c>).</summary>
public enum OrigenCoordenadas
{
    ProjectBasePoint,
    SurveyPoint,
    InternalOrigin,
}

public static class OrigenCoordenadasExtensiones
{
    /// <summary>Valor del enum <c>origin</c> en model.json y manifest.json.</summary>
    public static string ValorContrato(this OrigenCoordenadas origen) => origen switch
    {
        OrigenCoordenadas.ProjectBasePoint => "projectBasePoint",
        OrigenCoordenadas.SurveyPoint => "surveyPoint",
        OrigenCoordenadas.InternalOrigin => "internalOrigin",
        _ => throw new ArgumentOutOfRangeException(nameof(origen)),
    };
}

/// <summary>
/// Pasa de las coordenadas internas de Revit (ya en metros) a las del origen elegido:
/// se resta la posición del origen y se gira <see cref="Giro"/> en sentido horario.
/// </summary>
public sealed class MarcoOrigen
{
    /// <summary>A partir de esta distancia al origen se avisa: Archicad pierde precisión lejos de su origen.</summary>
    public const double DistanciaLejana = 10_000.0;

    public MarcoOrigen(Punto3 origen, double giro)
    {
        Origen = origen;
        Giro = giro;
        (_seno, _coseno) = Math.SinCos(-giro);
    }

    public static MarcoOrigen Identidad { get; } = new(new Punto3(0, 0, 0), 0);

    /// <summary>Posición del origen elegido en coordenadas internas (m).</summary>
    public Punto3 Origen { get; }

    /// <summary>Giro antihorario de los ejes del origen elegido respecto a los internos (rad).</summary>
    public double Giro { get; }

    private readonly double _seno;
    private readonly double _coseno;

    public Punto3 Punto(Punto3 interno)
    {
        var dx = interno.X - Origen.X;
        var dy = interno.Y - Origen.Y;
        return new Punto3(dx * _coseno - dy * _seno, dx * _seno + dy * _coseno, interno.Z - Origen.Z);
    }

    public Punto3 Vector(Punto3 interno) =>
        new(interno.X * _coseno - interno.Y * _seno, interno.X * _seno + interno.Y * _coseno, interno.Z);

    public double Cota(double cotaInterna) => cotaInterna - Origen.Z;

    /// <summary>
    /// Marco para un modelo vinculado: lleva sus coordenadas internas directamente a las del paquete anfitrión.
    /// El vínculo pasa de sus internas a las del anfitrión girando <paramref name="giro"/> (antihorario, rad) y
    /// desplazando <paramref name="traslacion"/> (m); después se aplica este marco.
    /// </summary>
    public MarcoOrigen DeVinculo(Punto3 traslacion, double giro)
    {
        var (s, c) = Math.SinCos(-giro);
        var dx = Origen.X - traslacion.X;
        var dy = Origen.Y - traslacion.Y;
        return new MarcoOrigen(new Punto3(dx * c - dy * s, dx * s + dy * c, Origen.Z - traslacion.Z), Giro - giro);
    }

    public static bool EstaLejos(Punto3 enContrato) =>
        Math.Sqrt(enContrato.X * enContrato.X + enContrato.Y * enContrato.Y) > DistanciaLejana;
}

public static class Angulos
{
    /// <summary>
    /// Giro antihorario del norte real respecto al norte de proyecto (+Y), en (−π, π],
    /// a partir de la dirección del norte real expresada en ejes de proyecto.
    /// </summary>
    public static double NorteReal(double norteX, double norteY)
    {
        if (norteX == 0 && norteY == 0)
        {
            throw new ArgumentException("La dirección del norte no puede ser nula.");
        }
        return Normalizar(Math.Atan2(-norteX, norteY));
    }

    /// <summary>Lleva un ángulo a (−π, π].</summary>
    public static double Normalizar(double angulo)
    {
        var a = Math.IEEERemainder(angulo, 2 * Math.PI);
        return a <= -Math.PI ? a + 2 * Math.PI : a;
    }

    public static double Grados(double radianes) => radianes * 180.0 / Math.PI;
}
