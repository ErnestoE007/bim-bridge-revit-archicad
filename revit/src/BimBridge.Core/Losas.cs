namespace BimBridge.Core;

/// <summary>Arco de un bucle: entre los puntos <c>Inicio</c> y <c>Fin</c>; ángulo positivo = antihorario.</summary>
public sealed record ArcoBucle(int Inicio, int Fin, double Angulo);

/// <summary>Contorno cerrado del contrato (<c>bucle</c>): puntos sin repetir el primero y sus arcos.</summary>
public sealed record BucleExportado(IReadOnlyList<Punto2> Puntos, IReadOnlyList<ArcoBucle> Arcos);

/// <summary>Caja 3D del cuerpo en coordenadas del modelo, para comprobar lo creado en Archicad.</summary>
public sealed record CajaExportada(Punto3 Min, Punto3 Max);

/// <summary>Suelo (OST_Floors) o cielo raso (OST_Ceilings) de Revit (contrato: <c>elements.floors/ceilings</c>).</summary>
public sealed record LosaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string Categoria { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    /// <summary>Primer bucle = exterior; los demás, huecos.</summary>
    public required IReadOnlyList<BucleExportado> Contorno { get; init; }
    /// <summary>Cara de referencia respecto al nivel: la superior en suelos, la inferior en cielos rasos.</summary>
    public required double Desfase { get; init; }
    /// <summary>top o bottom.</summary>
    public required string CaraReferencia { get; init; }
    public required double Espesor { get; init; }
    /// <summary>Con pendiente o con puntos editados: viaja como Forma (ruta G).</summary>
    public required bool FormaEditada { get; init; }
    public double? Pendiente { get; init; }
    public bool Estructural { get; init; }
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    /// <summary>HOST_AREA_COMPUTED de Revit.</summary>
    public double? Area { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Borde de una cubierta por perímetro (FootPrintRoof).</summary>
public sealed record BordeCubierta(Curva2 Curva, bool DefinePendiente, double? Pendiente, double Alero, double Desfase);

/// <summary>Cubierta de Revit (contrato: <c>elements.roofs</c>).</summary>
public sealed record CubiertaExportada
{
    public required string UniqueId { get; init; }
    public long? ElementId { get; init; }
    public required string TipoUniqueId { get; init; }
    public string? Familia { get; init; }
    public string? NombreTipo { get; init; }
    public required string NivelUniqueId { get; init; }
    /// <summary>footprint o extrusion.</summary>
    public required string Clase { get; init; }
    public required double DesfaseBase { get; init; }
    public required double Espesor { get; init; }
    public IReadOnlyList<BordeCubierta> Bordes { get; init; } = [];
    public IReadOnlyList<BucleExportado> Huecos { get; init; } = [];
    public string Ruta { get; init; } = "N";
    public string? ClaveGeometria { get; init; }
    public CajaExportada? Caja { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }
}

/// <summary>Reglas de losas y cubiertas que no dependen de la API de Revit.</summary>
public static class GeometriaLosas
{
    private const double Tolerancia = 1e-4;
    /// <summary>0,1°: dos pendientes más parecidas se consideran la misma.</summary>
    private const double ToleranciaAngulo = Math.PI / 1800;

    /// <summary>
    /// Curvas encadenadas (en cualquier orden y sentido, como las da un boceto de Revit) → bucle del contrato.
    /// Lanza ArgumentException si no cierran.
    /// </summary>
    public static BucleExportado Bucle(IReadOnlyList<Curva2> curvas)
    {
        if (curvas.Count < 2) throw new ArgumentException("Un contorno necesita al menos dos curvas.");
        var pendientes = curvas.ToList();
        var orden = new List<Curva2> { pendientes[0] };
        pendientes.RemoveAt(0);
        while (pendientes.Count > 0)
        {
            var fin = orden[^1].Fin;
            var i = pendientes.FindIndex(c => Cerca(c.Inicio, fin));
            if (i >= 0)
            {
                orden.Add(pendientes[i]);
            }
            else
            {
                i = pendientes.FindIndex(c => Cerca(c.Fin, fin));
                if (i < 0) throw new ArgumentException("El contorno no cierra: hay curvas sueltas.");
                orden.Add(Invertir(pendientes[i]));
            }
            pendientes.RemoveAt(i);
        }
        if (!Cerca(orden[^1].Fin, orden[0].Inicio)) throw new ArgumentException("El contorno no cierra.");

        var puntos = orden.Select(c => c.Inicio).ToList();
        var arcos = new List<ArcoBucle>();
        for (var i = 0; i < orden.Count; i++)
        {
            if (orden[i].Angulo is { } angulo)
            {
                arcos.Add(new ArcoBucle(i, (i + 1) % orden.Count, angulo));
            }
        }
        return new BucleExportado(puntos, arcos);
    }

    public static Curva2 Invertir(Curva2 c) => c with { Inicio = c.Fin, Fin = c.Inicio, Angulo = -c.Angulo };

    /// <summary>Área con signo (positiva si el bucle va en sentido antihorario), arcos incluidos.</summary>
    public static double AreaFirmada(BucleExportado b)
    {
        var n = b.Puntos.Count;
        var area = 0.0;
        for (var i = 0; i < n; i++)
        {
            var p = b.Puntos[i];
            var q = b.Puntos[(i + 1) % n];
            area += p.X * q.Y - q.X * p.Y;
        }
        area /= 2;
        foreach (var arco in b.Arcos)
        {
            var p = b.Puntos[arco.Inicio];
            var q = b.Puntos[arco.Fin];
            var cuerda = Math.Sqrt((q.X - p.X) * (q.X - p.X) + (q.Y - p.Y) * (q.Y - p.Y));
            var barrido = Math.Abs(arco.Angulo);
            var radio = cuerda / (2 * Math.Sin(barrido / 2));
            // Un arco antihorario añade su segmento circular al área con signo; uno horario lo quita.
            area += Math.Sign(arco.Angulo) * radio * radio / 2 * (barrido - Math.Sin(barrido));
        }
        return area;
    }

    /// <summary>Ordena los bucles: el de mayor área primero (el exterior), el resto son huecos.</summary>
    public static IReadOnlyList<BucleExportado> Contorno(IEnumerable<BucleExportado> bucles) =>
        bucles.OrderByDescending(b => Math.Abs(AreaFirmada(b))).ToList();

    /// <summary>
    /// N si Archicad la hace nativa: todos los bordes con la misma pendiente, el mismo alero y sin desfase
    /// (cubierta multiplano), o un solo borde recto con pendiente (cubierta de un agua). Si no, G: Forma con su cuerpo.
    /// </summary>
    public static string RutaCubierta(IReadOnlyList<BordeCubierta> bordes)
    {
        if (bordes.Count < 3 || bordes.Any(b => Math.Abs(b.Desfase) > Tolerancia)) return "G";
        var conPendiente = bordes.Where(b => b.DefinePendiente && b.Pendiente is > 0).ToList();
        if (conPendiente.Count == 1 && !conPendiente[0].Curva.EsArco && bordes.Count(b => b.DefinePendiente) == 1) return "N";
        if (conPendiente.Count != bordes.Count) return "G";
        var p = conPendiente[0].Pendiente!.Value;
        var alero = bordes[0].Alero;
        return bordes.All(b => Math.Abs(b.Pendiente!.Value - p) < ToleranciaAngulo && Math.Abs(b.Alero - alero) < Tolerancia)
            ? "N" : "G";
    }

    /// <summary>Caja de una malla.</summary>
    public static CajaExportada? Caja(MallaExportada? malla)
    {
        if (malla is null || malla.Vertices.Count == 0) return null;
        var v = malla.Vertices;
        return new CajaExportada(new Punto3(v.Min(p => p.X), v.Min(p => p.Y), v.Min(p => p.Z)),
            new Punto3(v.Max(p => p.X), v.Max(p => p.Y), v.Max(p => p.Z)));
    }

    private static bool Cerca(Punto2 a, Punto2 b) => Math.Abs(a.X - b.X) < Tolerancia && Math.Abs(a.Y - b.Y) < Tolerancia;
}
