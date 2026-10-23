using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 6: puertas y ventanas alojadas en muros, y huecos. De cada puerta o ventana sale su centro, la distancia
/// sobre el muro, ancho y alto (parámetro de ejemplar, de tipo o geometría, nunca un valor inventado), el alféizar
/// y hacia dónde abre (FacingOrientation) y dónde queda la bisagra (HandOrientation).
/// </summary>
public static class ExportadorAberturas
{
    public sealed record Resultado(
        IReadOnlyList<AberturaExportada> Puertas, IReadOnlyList<AberturaExportada> Ventanas,
        IReadOnlyList<HuecoExportado> Huecos, IReadOnlyList<TipoExportado> Tipos, IReadOnlyList<OmitidoExportado> Omitidos);

    private static readonly BuiltInParameter[] AnchoPuerta = [BuiltInParameter.DOOR_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM, BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM];
    private static readonly BuiltInParameter[] AltoPuerta = [BuiltInParameter.DOOR_HEIGHT, BuiltInParameter.FAMILY_HEIGHT_PARAM, BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM];
    private static readonly BuiltInParameter[] AnchoVentana = [BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM, BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM];
    private static readonly BuiltInParameter[] AltoVentana = [BuiltInParameter.WINDOW_HEIGHT, BuiltInParameter.FAMILY_HEIGHT_PARAM, BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM];

    /// <param name="categorias">OST_Doors, OST_Windows y las de huecos que el usuario marcó.</param>
    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias, Action<int, int>? avance = null)
    {
        var puertas = new List<AberturaExportada>();
        var ventanas = new List<AberturaExportada>();
        var huecos = new List<HuecoExportado>();
        var tipos = new Dictionary<string, TipoExportado>();
        var omitidos = new List<OmitidoExportado>();

        var ejemplares = new List<FamilyInstance>();
        foreach (var (bic, clave) in new[] { (BuiltInCategory.OST_Doors, "OST_Doors"), (BuiltInCategory.OST_Windows, "OST_Windows") })
        {
            if (!categorias.Contains(clave)) continue;
            ejemplares.AddRange(new FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType()
                .OfType<FamilyInstance>());
        }
        var aberturasHueco = new FilteredElementCollector(doc).OfClass(typeof(Opening)).Cast<Opening>()
            .Where(h => categorias.Contains(CategoriaHueco(h)))
            .ToList();
        var total = ejemplares.Count + aberturasHueco.Count;
        var hechos = 0;

        foreach (var fi in ejemplares)
        {
            var categoria = fi.Category.BuiltInCategory == BuiltInCategory.OST_Doors ? "OST_Doors" : "OST_Windows";
            try
            {
                var abertura = Abertura(doc, fi, categoria, marco);
                (categoria == "OST_Doors" ? puertas : ventanas).Add(abertura);
                tipos.TryAdd(fi.Symbol.UniqueId, new TipoExportado(fi.Symbol.UniqueId, categoria, fi.Symbol.FamilyName,
                    fi.Symbol.Name, "Family", null, []));
            }
            catch (NoTrasladable ex)
            {
                omitidos.Add(new OmitidoExportado(fi.UniqueId, categoria, ex.Message));
            }
            avance?.Invoke(++hechos, total);
        }

        foreach (var h in aberturasHueco)
        {
            try
            {
                huecos.Add(Hueco(doc, h, marco));
            }
            catch (NoTrasladable ex)
            {
                omitidos.Add(new OmitidoExportado(h.UniqueId, CategoriaHueco(h), ex.Message));
            }
            avance?.Invoke(++hechos, total);
        }
        return new Resultado(puertas, ventanas, huecos, tipos.Values.ToList(), omitidos);
    }

    private sealed class NoTrasladable(string motivo) : Exception(motivo);

    private static AberturaExportada Abertura(Document doc, FamilyInstance fi, string categoria, MarcoOrigen marco)
    {
        if (fi.Host is not Wall muro)
        {
            throw new NoTrasladable(fi.Host is null ? "No está alojada en un muro." : $"Está alojada en {fi.Host.Category?.Name}, no en un muro.");
        }
        if (muro.WallType.Kind == WallKind.Curtain)
        {
            throw new NoTrasladable("Es un panel de muro cortina: llega dentro de la Forma del muro cortina.");
        }
        if (fi.Location is not LocationPoint lp)
        {
            throw new NoTrasladable("No tiene punto de inserción.");
        }
        if (muro.Location is not LocationCurve lc)
        {
            throw new NoTrasladable("Su muro no tiene línea de ubicación.");
        }

        var puerta = categoria == "OST_Doors";
        var ancho = MedidasAbertura.Elegir(Parametro(fi, puerta ? AnchoPuerta : AnchoVentana),
                        Parametro(fi.Symbol, puerta ? AnchoPuerta : AnchoVentana), Extension(fi, fi.HandOrientation))
                    ?? throw new NoTrasladable("No tiene ancho: ni parámetro de ejemplar, ni de tipo, ni geometría.");
        var alto = MedidasAbertura.Elegir(Parametro(fi, puerta ? AltoPuerta : AltoVentana),
                       Parametro(fi.Symbol, puerta ? AltoPuerta : AltoVentana), Extension(fi, XYZ.BasisZ))
                   ?? throw new NoTrasladable("No tiene alto: ni parámetro de ejemplar, ni de tipo, ni geometría.");

        var nivel = doc.GetElement(fi.LevelId) as Level ?? doc.GetElement(muro.LevelId) as Level;
        Punto2 Plano(XYZ v)
        {
            var p = marco.Vector(new Punto3(v.X, v.Y, v.Z));
            return new Punto2(p.X, p.Y);
        }
        return new AberturaExportada
        {
            UniqueId = fi.UniqueId,
            ElementId = fi.Id.Value,
            Categoria = categoria,
            TipoUniqueId = fi.Symbol.UniqueId,
            Familia = fi.Symbol.FamilyName,
            NombreTipo = fi.Symbol.Name,
            NivelUniqueId = nivel?.UniqueId,
            AnfitrionUniqueId = muro.UniqueId,
            Ubicacion = marco.Punto(Unidades.Metros(lp.Point)),
            DistanciaAnfitrion = Distancia(lc.Curve, lp.Point),
            Ancho = ancho.Valor,
            Alto = alto.Valor,
            FuenteAncho = ancho.Fuente,
            FuenteAlto = alto.Fuente,
            Alfeizar = Unidades.Metros(fi.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)?.AsDouble() ?? 0.0),
            CaraVolteada = fi.FacingFlipped,
            ManoVolteada = fi.HandFlipped,
            Espejada = fi.Mirrored,
            Cara = GeometriaMuros.Unitario(Plano(fi.FacingOrientation)),
            Mano = GeometriaMuros.Unitario(Plano(fi.HandOrientation)),
            Marca = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = fi.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static HuecoExportado Hueco(Document doc, Opening h, MarcoOrigen marco)
    {
        var categoria = CategoriaHueco(h);
        if (h.Host is Wall muro)
        {
            if (muro.Location is not LocationCurve lc)
            {
                throw new NoTrasladable("Su muro no tiene línea de ubicación.");
            }
            // En muro, el contorno va en el alzado del muro: x = distancia sobre la línea del muro, y = cota.
            var puntos = h.IsRectBoundary
                ? h.BoundaryRect.ToList()
                : h.BoundaryCurves.Cast<Curve>().Select(c => c.GetEndPoint(0)).ToList();
            if (puntos.Count < 2)
            {
                throw new NoTrasladable("Hueco en muro sin contorno.");
            }
            var alzado = puntos.Select(p => new Punto2(Distancia(lc.Curve, p), marco.Cota(Unidades.Metros(p.Z)))).ToList();
            if (h.IsRectBoundary)
            {
                var (d0, d1) = (alzado.Min(p => p.X), alzado.Max(p => p.X));
                var (z0, z1) = (alzado.Min(p => p.Y), alzado.Max(p => p.Y));
                alzado = [new(d0, z0), new(d1, z0), new(d1, z1), new(d0, z1)];
            }
            if (alzado.Count < 3)
            {
                throw new NoTrasladable("Hueco en muro con menos de tres puntos.");
            }
            return new HuecoExportado
            {
                UniqueId = h.UniqueId,
                ElementId = h.Id.Value,
                Categoria = categoria,
                AnfitrionUniqueId = muro.UniqueId,
                NivelUniqueId = (doc.GetElement(muro.LevelId) as Level)?.UniqueId,
                Contorno = alzado,
                EsRectangular = h.IsRectBoundary,
                CotaInferior = alzado.Min(p => p.Y),
                CotaSuperior = alzado.Max(p => p.Y),
            };
        }

        // Patinillo y huecos en suelo o cubierta: contorno en planta.
        var curvas = h.BoundaryCurves?.Cast<Curve>().ToList() ?? [];
        if (curvas.Count < 3)
        {
            throw new NoTrasladable("Hueco sin contorno cerrado.");
        }
        var planta = curvas.Select(c => marco.Punto(Unidades.Metros(c.GetEndPoint(0)))).Select(p => new Punto2(p.X, p.Y)).ToList();
        var abajo = doc.GetElement(h.get_Parameter(BuiltInParameter.WALL_BASE_CONSTRAINT)?.AsElementId() ?? ElementId.InvalidElementId) as Level;
        var arriba = doc.GetElement(h.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE)?.AsElementId() ?? ElementId.InvalidElementId) as Level;
        double? Cota(Level? nivel, BuiltInParameter desfase) => nivel is null
            ? null
            : marco.Cota(Unidades.Metros(nivel.ProjectElevation + (h.get_Parameter(desfase)?.AsDouble() ?? 0.0)));
        return new HuecoExportado
        {
            UniqueId = h.UniqueId,
            ElementId = h.Id.Value,
            Categoria = categoria,
            AnfitrionUniqueId = h.Host?.UniqueId,
            NivelUniqueId = abajo?.UniqueId,
            Contorno = planta,
            EsRectangular = curvas.Count == 4 && curvas.All(c => c is Line),
            CotaInferior = Cota(abajo, BuiltInParameter.WALL_BASE_OFFSET),
            CotaSuperior = Cota(arriba, BuiltInParameter.WALL_TOP_OFFSET),
        };
    }

    private static string CategoriaHueco(Opening h) => h.Category?.BuiltInCategory switch
    {
        BuiltInCategory.OST_SWallRectOpening => "OST_SWallRectOpening",
        BuiltInCategory.OST_ShaftOpening => "OST_ShaftOpening",
        BuiltInCategory.OST_FloorOpening => "OST_FloorOpening",
        BuiltInCategory.OST_RoofOpening => "OST_RoofOpening",
        BuiltInCategory.OST_StructuralFramingOpening => "OST_StructuralFramingOpening",
        BuiltInCategory.OST_ColumnOpening => "OST_ColumnOpening",
        _ => h.Host is Wall ? "OST_SWallRectOpening" : "OST_FloorOpening",
    };

    /// <summary>Distancia desde el inicio de la curva hasta la proyección del punto, en metros (arco en curvos).</summary>
    private static double Distancia(Curve curva, XYZ punto)
    {
        var plana = curva.CreateTransformed(Transform.CreateTranslation(new XYZ(0, 0, punto.Z - curva.GetEndPoint(0).Z)));
        var proyeccion = plana.Project(punto) ?? throw new NoTrasladable("No se puede proyectar sobre su muro.");
        var normalizado = plana.ComputeNormalizedParameter(proyeccion.Parameter);
        return Math.Max(Unidades.Metros(normalizado * plana.Length), 0.0);
    }

    /// <summary>Primer parámetro con valor positivo, en metros.</summary>
    private static double? Parametro(Element e, BuiltInParameter[] candidatos)
    {
        foreach (var bip in candidatos)
        {
            if (e.get_Parameter(bip) is { HasValue: true, StorageType: StorageType.Double } p && p.AsDouble() > 0)
            {
                return Unidades.Metros(p.AsDouble());
            }
        }
        return null;
    }

    /// <summary>Extensión de la geometría del ejemplar a lo largo de una dirección, en metros.</summary>
    private static double? Extension(FamilyInstance fi, XYZ direccion)
    {
        var opciones = new Options { DetailLevel = ViewDetailLevel.Fine };
        double? min = null, max = null;
        foreach (var solido in Solidos(fi.get_Geometry(opciones)))
        {
            foreach (Edge borde in solido.Edges)
            {
                foreach (var p in borde.Tessellate())
                {
                    var t = p.DotProduct(direccion);
                    min = min is null ? t : Math.Min(min.Value, t);
                    max = max is null ? t : Math.Max(max.Value, t);
                }
            }
        }
        return min is null || max is null ? null : Unidades.Metros(max.Value - min.Value);
    }

    private static IEnumerable<Solid> Solidos(GeometryElement? geometria)
    {
        if (geometria is null) yield break;
        foreach (var objeto in geometria)
        {
            if (objeto is Solid s && s.Faces.Size > 0 && s.Volume > 0)
            {
                yield return s;
            }
            else if (objeto is GeometryInstance instancia)
            {
                foreach (var interior in Solidos(instancia.GetInstanceGeometry()))
                {
                    yield return interior;
                }
            }
        }
    }
}
