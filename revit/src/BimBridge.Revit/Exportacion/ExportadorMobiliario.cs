using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 11: mobiliario, aparatos sanitarios y modelos genéricos. Cada ejemplar de una familia cargable viaja con su
/// punto de inserción, giro, simetría, la caja de la familia y su cuerpo exacto (para la Forma, o para comprobar el
/// objeto GDL). Las familias in situ y las formas directas viajan solo como cuerpo. Las familias anidadas van dentro
/// del cuerpo de la que las contiene. El grupo y la opción de diseño todavía no viajan en el paquete, así que no se
/// referencian.
/// </summary>
public static class ExportadorMobiliario
{
    public static readonly string[] CategoriasExportables = ["OST_Furniture", "OST_PlumbingFixtures", "OST_GenericModel"];

    public sealed record Resultado(IReadOnlyList<EjemplarFamiliaExportado> Familias, IReadOnlyList<FormaGenericaExportada> Formas,
        IReadOnlyList<TipoExportado> Tipos, IReadOnlyDictionary<string, MallaExportada> Geometrias,
        IReadOnlyList<OmitidoExportado> Omitidos);

    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias, Action<int, int>? avance = null)
    {
        var familias = new List<EjemplarFamiliaExportado>();
        var formas = new List<FormaGenericaExportada>();
        var geometrias = new Dictionary<string, MallaExportada>();
        var omitidos = new List<OmitidoExportado>();
        var tipos = new Dictionary<string, TipoExportado>();
        var niveles = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().OrderBy(n => n.Elevation).ToList();
        var elementos = CategoriasExportables.Where(categorias.Contains)
            .SelectMany(c => new FilteredElementCollector(doc).OfCategory(Enum.Parse<BuiltInCategory>(c)).WhereElementIsNotElementType()
                .Select(e => (Categoria: c, Elemento: e)))
            // Una familia anidada compartida ya está dentro del cuerpo de la que la contiene.
            .Where(x => x.Elemento is not FamilyInstance { SuperComponent: not null })
            .ToList();
        var hechos = 0;
        foreach (var (categoria, e) in elementos)
        {
            try
            {
                if (e is FamilyInstance fi && !fi.Symbol.Family.IsInPlace)
                {
                    familias.Add(Ejemplar(doc, fi, categoria, marco, niveles, geometrias));
                    tipos.TryAdd(fi.Symbol.UniqueId, new TipoExportado(fi.Symbol.UniqueId, categoria, fi.Symbol.FamilyName,
                        fi.Symbol.Name, "Family", null, []));
                }
                else
                {
                    formas.Add(Forma(doc, e, categoria, marco, niveles, geometrias));
                }
            }
            catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(e.UniqueId, categoria, ex.Message));
            }
            avance?.Invoke(++hechos, elementos.Count);
        }
        return new Resultado(familias, formas, tipos.Values.ToList(), geometrias, omitidos);
    }

    private static EjemplarFamiliaExportado Ejemplar(Document doc, FamilyInstance fi, string categoria, MarcoOrigen marco,
        IReadOnlyList<Level> niveles, Dictionary<string, MallaExportada> geometrias)
    {
        if (fi.Location is not LocationPoint punto) throw new ExportadorLosas.NoTrasladable("No tiene punto de inserción.");
        var malla = Mallas.De([fi], marco) ?? throw new ExportadorLosas.NoTrasladable("No tiene cuerpo 3D que exportar.");
        var clave = "familia-" + fi.UniqueId;
        geometrias[clave] = malla;
        var t = fi.GetTransform();
        var u = marco.Vector(Unidades.Metros(t.BasisX));
        var opciones = new Options { DetailLevel = ViewDetailLevel.Fine };
        // Geometría sin el giro ni la posición del ejemplar: la caja sale en los ejes de la familia.
        var caja = fi.GetOriginalGeometry(opciones)?.GetBoundingBox();
        var tamano = caja is null ? new Punto3(0, 0, 0) : Unidades.Metros(caja.Max - caja.Min);
        var tipo = fi.Symbol;
        return new EjemplarFamiliaExportado
        {
            UniqueId = fi.UniqueId,
            ElementId = fi.Id.Value,
            Categoria = categoria,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            TipoUniqueId = tipo.UniqueId,
            NivelUniqueId = Nivel(doc, fi, punto.Point.Z, niveles).UniqueId,
            Ubicacion = marco.Punto(Unidades.Metros(punto.Point)),
            Giro = Angulos.Normalizar(Math.Atan2(u.Y, u.X)),
            Espejado = fi.Mirrored,
            CaraInvertida = fi.FacingFlipped,
            ManoInvertida = fi.HandFlipped,
            Tamano = tamano,
            AnfitrionUniqueId = fi.Host?.UniqueId,
            ClaveGeometria = clave,
            Marca = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = fi.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static FormaGenericaExportada Forma(Document doc, Element e, string categoria, MarcoOrigen marco,
        IReadOnlyList<Level> niveles, Dictionary<string, MallaExportada> geometrias)
    {
        var malla = Mallas.De([e], marco) ?? throw new ExportadorLosas.NoTrasladable("No tiene cuerpo 3D que exportar.");
        var clave = "forma-" + e.UniqueId;
        geometrias[clave] = malla;
        var caja = e.get_BoundingBox(null);
        return new FormaGenericaExportada
        {
            UniqueId = e.UniqueId,
            ElementId = e.Id.Value,
            Categoria = categoria,
            Familia = (e as FamilyInstance)?.Symbol.FamilyName,
            NivelUniqueId = Nivel(doc, e, caja?.Min.Z ?? 0, niveles).UniqueId,
            ClaveGeometria = clave,
            Comentarios = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    /// <summary>Su nivel; si no tiene (alojado en un muro o una cara), el del anfitrión o el último por debajo.</summary>
    private static Level Nivel(Document doc, Element e, double cota, IReadOnlyList<Level> niveles)
    {
        if (doc.GetElement(e.LevelId) is Level propio) return propio;
        if (e.get_Parameter(BuiltInParameter.FAMILY_LEVEL_PARAM)?.AsElementId() is { } id && doc.GetElement(id) is Level param) return param;
        if (e is FamilyInstance { Host: { } anfitrion } && doc.GetElement(anfitrion.LevelId) is Level delAnfitrion) return delAnfitrion;
        if (niveles.Count == 0) throw new ExportadorLosas.NoTrasladable("El proyecto no tiene niveles.");
        return niveles.LastOrDefault(n => n.Elevation <= cota + 1e-6) ?? niveles[0];
    }
}
