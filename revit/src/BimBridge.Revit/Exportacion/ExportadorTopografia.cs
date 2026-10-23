using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 12: sólidos topográficos (y superficies topográficas antiguas). Del sólido se toma su cara superior tal como la
/// dibuja Revit: el contorno son las aristas que no comparte con otra cara de arriba, y los puntos de la forma son los
/// demás vértices. Así no depende de cómo guarde Revit los puntos del editor de forma.
/// </summary>
public static class ExportadorTopografia
{
    public static readonly string[] CategoriasExportables = ["OST_Toposolid", "OST_Topography"];

    public sealed record Resultado(IReadOnlyList<TopografiaExportada> Topografia, IReadOnlyList<OmitidoExportado> Omitidos);

    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias)
    {
        var lista = new List<TopografiaExportada>();
        var omitidos = new List<OmitidoExportado>();
        if (categorias.Contains("OST_Toposolid"))
        {
            foreach (var t in new FilteredElementCollector(doc).OfClass(typeof(Toposolid)).Cast<Toposolid>())
            {
                try
                {
                    lista.Add(Solido(doc, t, marco));
                }
                catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
                {
                    omitidos.Add(new OmitidoExportado(t.UniqueId, "OST_Toposolid", ex.Message));
                }
            }
        }
        if (categorias.Contains("OST_Topography"))
        {
            foreach (var s in new FilteredElementCollector(doc).OfClass(typeof(TopographySurface)).Cast<TopographySurface>())
            {
                try
                {
                    lista.Add(Superficie(s, marco));
                }
                catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
                {
                    omitidos.Add(new OmitidoExportado(s.UniqueId, "OST_Topography", ex.Message));
                }
            }
        }
        // Una subdivisión solo puede apuntar a un sólido que también viaja.
        var ids = lista.Select(t => t.UniqueId).ToHashSet();
        lista = lista.Select(t => t.SubdivisionDe is { } h && !ids.Contains(h) ? t with { SubdivisionDe = null } : t).ToList();
        return new Resultado(lista, omitidos);
    }

    private static TopografiaExportada Solido(Document doc, Toposolid t, MarcoOrigen marco)
    {
        var (contorno, puntos) = CaraSuperior(t, marco);
        var tipo = doc.GetElement(t.GetTypeId()) as HostObjAttributes;
        var espesor = tipo?.GetCompoundStructure()?.GetWidth() is { } ancho and > 0 ? Unidades.Metros(ancho) : (double?)null;
        string? host = null;
        if (t.HostTopoId is { } hostId && hostId != ElementId.InvalidElementId && doc.GetElement(hostId) is { } anfitrion)
        {
            host = anfitrion.UniqueId;
        }
        return new TopografiaExportada
        {
            UniqueId = t.UniqueId,
            ElementId = t.Id.Value,
            Categoria = "OST_Toposolid",
            NombreTipo = tipo?.Name,
            NivelUniqueId = (doc.GetElement(t.LevelId) as Level)?.UniqueId,
            Contorno = contorno,
            Puntos = puntos,
            Espesor = espesor,
            SubdivisionDe = host,
            Comentarios = t.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static TopografiaExportada Superficie(TopographySurface s, MarcoOrigen marco)
    {
        Punto3 P(XYZ p) => marco.Punto(Unidades.Metros(p));
        var borde = s.GetBoundaryPoints().Select(P).ToList();
        if (borde.Count < 3) throw new ExportadorLosas.NoTrasladable("La superficie topográfica no tiene contorno.");
        var enBorde = borde.Select(Clave).ToHashSet();
        var interiores = s.GetPoints().Select(P).Where(p => !enBorde.Contains(Clave(p))).ToList();
        return new TopografiaExportada
        {
            UniqueId = s.UniqueId,
            ElementId = s.Id.Value,
            Categoria = "OST_Topography",
            Contorno = Ordenar(borde),
            Puntos = interiores,
            Comentarios = s.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    /// <summary>Contorno (en orden) y puntos interiores de las caras que miran hacia arriba.</summary>
    private static (IReadOnlyList<Punto3> Contorno, IReadOnlyList<Punto3> Puntos) CaraSuperior(Element e, MarcoOrigen marco)
    {
        Punto3 P(XYZ p) => marco.Punto(Unidades.Metros(p));
        var aristas = new Dictionary<(string, string), (Punto3 A, Punto3 B, int Veces)>();
        var vertices = new Dictionary<string, Punto3>();
        var geometria = e.get_Geometry(new Options { DetailLevel = ViewDetailLevel.Fine })
            ?? throw new ExportadorLosas.NoTrasladable("No tiene geometría.");
        foreach (var solido in Solidos(geometria))
        {
            foreach (Face cara in solido.Faces)
            {
                var caja = cara.GetBoundingBox();
                var normal = cara.ComputeNormal((caja.Min + caja.Max) / 2);
                if (normal.Z < 0.3) continue;
                foreach (EdgeArray bucle in cara.EdgeLoops)
                {
                    foreach (Edge arista in bucle)
                    {
                        var pts = arista.Tessellate().Select(P).ToList();
                        for (var i = 0; i + 1 < pts.Count; i++)
                        {
                            var (a, b) = (pts[i], pts[i + 1]);
                            var (ka, kb) = (Clave(a), Clave(b));
                            vertices[ka] = a;
                            vertices[kb] = b;
                            var k = string.CompareOrdinal(ka, kb) < 0 ? (ka, kb) : (kb, ka);
                            aristas[k] = aristas.TryGetValue(k, out var v) ? v with { Veces = v.Veces + 1 } : (a, b, 1);
                        }
                    }
                }
            }
        }
        var borde = aristas.Values.Where(a => a.Veces == 1).ToList();
        if (borde.Count < 3) throw new ExportadorLosas.NoTrasladable("No se encontró la cara superior del terreno.");
        var contorno = Encadenar(borde);
        // Los vértices de las aristas sueltas que no son el contorno son recortes (huecos o rebajes que hacen otros
        // elementos en el terreno): no son puntos de cota de la superficie.
        var deBordes = borde.SelectMany(a => new[] { Clave(a.A), Clave(a.B) }).ToHashSet();
        var puntos = vertices.Where(v => !deBordes.Contains(v.Key)).Select(v => v.Value)
            .GroupBy(p => (Math.Round(p.X, 3), Math.Round(p.Y, 3))).Select(g => g.MaxBy(p => p.Z)!).ToList();
        return (contorno, puntos);
    }

    private static IEnumerable<Solid> Solidos(GeometryElement g)
    {
        foreach (var o in g)
        {
            if (o is Solid { Volume: > 0 } s) yield return s;
            else if (o is GeometryInstance gi)
                foreach (var t in Solidos(gi.GetInstanceGeometry())) yield return t;
        }
    }

    /// <summary>Une las aristas del borde en un único bucle; si hay varios (huecos), se queda con el más largo.</summary>
    private static IReadOnlyList<Punto3> Encadenar(List<(Punto3 A, Punto3 B, int Veces)> borde)
    {
        var vecinos = new Dictionary<string, List<Punto3>>();
        void Unir(Punto3 p, Punto3 q)
        {
            if (!vecinos.TryGetValue(Clave(p), out var lista)) vecinos[Clave(p)] = lista = [];
            lista.Add(q);
        }
        foreach (var (a, b, _) in borde)
        {
            Unir(a, b);
            Unir(b, a);
        }
        var usados = new HashSet<string>();
        var mejor = new List<Punto3>();
        foreach (var (inicio, _, _) in borde)
        {
            if (!usados.Add(Clave(inicio))) continue;
            var bucle = new List<Punto3> { inicio };
            var actual = inicio;
            while (true)
            {
                var libres = vecinos[Clave(actual)].Where(n => !usados.Contains(Clave(n))).ToList();
                if (libres.Count == 0) break;
                actual = libres[0];
                usados.Add(Clave(actual));
                bucle.Add(actual);
            }
            if (bucle.Count > mejor.Count) mejor = bucle;
        }
        while (mejor.Count > 3 && Math.Abs(mejor[0].X - mejor[^1].X) < 1e-3 && Math.Abs(mejor[0].Y - mejor[^1].Y) < 1e-3)
            mejor.RemoveAt(mejor.Count - 1);
        return Simplificar(mejor);
    }

    /// <summary>Quita los vértices alineados con sus vecinos (la teselación parte las aristas rectas).</summary>
    private static IReadOnlyList<Punto3> Simplificar(List<Punto3> bucle)
    {
        if (bucle.Count <= 3) return bucle;
        var salida = new List<Punto3>();
        for (var i = 0; i < bucle.Count; i++)
        {
            var (a, b, c) = (bucle[(i + bucle.Count - 1) % bucle.Count], bucle[i], bucle[(i + 1) % bucle.Count]);
            var (ux, uy, uz) = (b.X - a.X, b.Y - a.Y, b.Z - a.Z);
            var (vx, vy, vz) = (c.X - b.X, c.Y - b.Y, c.Z - b.Z);
            var cruz = Math.Sqrt(Math.Pow(uy * vz - uz * vy, 2) + Math.Pow(uz * vx - ux * vz, 2) + Math.Pow(ux * vy - uy * vx, 2));
            var largo = Math.Sqrt(ux * ux + uy * uy + uz * uz) * Math.Sqrt(vx * vx + vy * vy + vz * vz);
            if (largo < 1e-12 || cruz / largo > 1e-6) salida.Add(b);
        }
        return salida.Count >= 3 ? salida : bucle;
    }

    /// <summary>Contorno de la superficie antigua: sus puntos de borde vienen sueltos; se ordenan por ángulo.</summary>
    private static IReadOnlyList<Punto3> Ordenar(List<Punto3> puntos)
    {
        var cx = puntos.Average(p => p.X);
        var cy = puntos.Average(p => p.Y);
        return puntos.OrderBy(p => Math.Atan2(p.Y - cy, p.X - cx)).ToList();
    }

    private static string Clave(Punto3 p) => $"{Math.Round(p.X, 4)};{Math.Round(p.Y, 4)};{Math.Round(p.Z, 4)}";
}
