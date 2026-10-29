using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Anotación de una vista tal como va en views.json (<c>views[].annotations</c>), ya en el plano 2D de la vista:
/// plantas en x, y del modelo; secciones, alzados y detalles en (distancia a lo largo de la derecha de la vista
/// desde el origen del modelo, cota absoluta), que es como dibuja Archicad dentro de una sección (P17); vistas de
/// dibujo y leyendas en sus propias x, y.
/// </summary>
public abstract record AnotacionExportada(string UniqueId)
{
    public abstract string Tipo { get; }
}

public sealed record TextoExportado(string UniqueId, Punto2 Posicion, string Texto, double Altura, double Angulo, string Justificacion)
    : AnotacionExportada(UniqueId)
{
    public override string Tipo => "text";
}

public sealed record EtiquetaExportada(string UniqueId, Punto2 Posicion, string Etiquetado, string Texto, bool ConLinea)
    : AnotacionExportada(UniqueId)
{
    public override string Tipo => "tag";
}

public sealed record CotaExportada(string UniqueId, string TipoCota, IReadOnlyList<Punto2> Puntos, string? Valor)
    : AnotacionExportada(UniqueId)
{
    public override string Tipo => "dimension";
}

public sealed record LineaDetalleExportada(string UniqueId, Curva2 Curva, string? Estilo) : AnotacionExportada(UniqueId)
{
    public override string Tipo => "detailCurve";
}

public sealed record RegionExportada(string UniqueId, IReadOnlyList<BucleExportado> Contorno, string? TipoRegion, string? Trama)
    : AnotacionExportada(UniqueId)
{
    public override string Tipo => "filledRegion";
}

/// <summary>Nube de revisión: su contorno (los tramos rectos o arcos del boceto) y el número de su revisión.
/// <see cref="LongitudArco"/> es la longitud de cada festón en papel (m), la del proyecto de Revit.</summary>
public sealed record NubeExportada(string UniqueId, IReadOnlyList<Curva2> Curvas, string? Revision, double LongitudArco)
    : AnotacionExportada(UniqueId)
{
    public override string Tipo => "revisionCloud";
}

/// <summary>
/// Lleva un punto de Revit (metros, ejes internos) al plano 2D de una vista: primero al marco del modelo y luego a
/// los ejes derecha/arriba de la vista. Un arco conserva su sentido si su normal apunta hacia el observador.
/// </summary>
public sealed class ProyectorVista
{
    private readonly Func<Punto3, Punto3> _aModelo;
    private readonly Func<Punto3, Punto3> _vectorAModelo;

    public ProyectorVista(Func<Punto3, Punto3> aModelo, Func<Punto3, Punto3> vectorAModelo, Punto3 derecha, Punto3 arriba,
        Punto3 haciaObservador)
    {
        _aModelo = aModelo;
        _vectorAModelo = vectorAModelo;
        Derecha = derecha;
        Arriba = arriba;
        HaciaObservador = haciaObservador;
    }

    public Punto3 Derecha { get; }
    public Punto3 Arriba { get; }
    public Punto3 HaciaObservador { get; }

    /// <summary>Planta: x, y del modelo.</summary>
    public static ProyectorVista Planta(MarcoOrigen marco) =>
        new(marco.Punto, marco.Vector, new Punto3(1, 0, 0), new Punto3(0, 1, 0), new Punto3(0, 0, 1));

    /// <summary>Sección, alzado o detalle: derecha de la vista en planta (ya en el marco) y la cota.</summary>
    public static ProyectorVista Corte(MarcoOrigen marco, Punto3 derechaModelo, Punto3 haciaObservadorModelo) =>
        new(marco.Punto, marco.Vector, Normalizar(new Punto3(derechaModelo.X, derechaModelo.Y, 0)), new Punto3(0, 0, 1),
            haciaObservadorModelo);

    /// <summary>Vista de dibujo o leyenda: sus propias x, y, sin marco.</summary>
    public static ProyectorVista Dibujo() =>
        new(p => p, v => v, new Punto3(1, 0, 0), new Punto3(0, 1, 0), new Punto3(0, 0, 1));

    public Punto2 Punto(Punto3 interno)
    {
        var q = _aModelo(interno);
        return new Punto2(Producto(q, Derecha), Producto(q, Arriba));
    }

    /// <summary>Ángulo en el plano de la vista de una dirección de Revit (ejes internos).</summary>
    public double Angulo(Punto3 direccion)
    {
        var d = _vectorAModelo(direccion);
        return Angulos.Normalizar(Math.Atan2(Producto(d, Arriba), Producto(d, Derecha)));
    }

    /// <summary>Arco de Revit (puntos y normal en ejes internos) en el plano de la vista.</summary>
    public Curva2 Arco(Punto3 centro, double radio, Punto3 inicio, Punto3 fin, double barrido, Punto3 normal) =>
        GeometriaMuros.Arco(Punto(centro), radio, Punto(inicio), Punto(fin), barrido, Producto(_vectorAModelo(normal), HaciaObservador));

    private static double Producto(Punto3 a, Punto3 b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;

    private static Punto3 Normalizar(Punto3 v)
    {
        var n = Math.Sqrt(v.X * v.X + v.Y * v.Y + v.Z * v.Z);
        if (n < 1e-9) throw new ArgumentException("La vista mira en vertical: no tiene derecha en planta.");
        return new Punto3(v.X / n, v.Y / n, v.Z / n);
    }
}

public static class PaqueteAnotaciones
{
    public static JsonObject Anotacion(AnotacionExportada a)
    {
        var e = new JsonObject { ["uniqueId"] = a.UniqueId, ["kind"] = a.Tipo };
        switch (a)
        {
            case TextoExportado t:
                e["position"] = Punto(t.Posicion);
                e["text"] = t.Texto;
                if (t.Altura > 0) e["height"] = Math.Round(t.Altura, 6) + 0.0;
                e["angle"] = Math.Round(t.Angulo, 9) + 0.0;
                e["justification"] = t.Justificacion;
                break;
            case EtiquetaExportada g:
                e["position"] = Punto(g.Posicion);
                e["taggedUniqueId"] = g.Etiquetado;
                e["text"] = g.Texto;
                e["hasLeader"] = g.ConLinea;
                break;
            case CotaExportada c:
                e["dimensionType"] = c.TipoCota;
                e["points"] = new JsonArray(c.Puntos.Select(p => (JsonNode)Punto(p)).ToArray());
                if (!string.IsNullOrWhiteSpace(c.Valor)) e["valueText"] = c.Valor;
                break;
            case LineaDetalleExportada l:
                e["curve"] = PaqueteProyecto.Curva(l.Curva);
                if (!string.IsNullOrWhiteSpace(l.Estilo)) e["lineStyle"] = l.Estilo;
                break;
            case NubeExportada n:
                e["curves"] = new JsonArray(n.Curvas.Select(c => (JsonNode)PaqueteProyecto.Curva(c)).ToArray());
                if (!string.IsNullOrWhiteSpace(n.Revision)) e["revisionNumber"] = n.Revision;
                e["arcLength"] = Math.Round(n.LongitudArco, 6) + 0.0;
                break;
            case RegionExportada r:
                e["outline"] = new JsonArray(r.Contorno.Select(b => (JsonNode)PaqueteProyecto.Bucle(b)).ToArray());
                if (!string.IsNullOrWhiteSpace(r.TipoRegion)) e["regionType"] = r.TipoRegion;
                if (r.Trama is not null) e["foregroundPattern"] = r.Trama;
                break;
        }
        return e;
    }

    private static JsonObject Punto(Punto2 p) => new() { ["x"] = Math.Round(p.X, 6) + 0.0, ["y"] = Math.Round(p.Y, 6) + 0.0 };
}
