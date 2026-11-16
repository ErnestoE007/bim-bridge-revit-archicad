using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Electrical;
using Autodesk.Revit.DB.Mechanical;
using Autodesk.Revit.DB.Plumbing;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Tuberías, conductos, bandejas, sus uniones y accesorios, terminales y equipos. Todo viaja con su cuerpo exacto
/// (P13: Archicad solo crea elementos MEP nativos con la licencia que los incluye, así que en Archicad van como Forma).
/// Los tramos rectos llevan además su eje, su sección y el nombre de su sistema.
/// </summary>
public static class ExportadorInstalaciones
{
    public static readonly string[] CategoriasExportables =
    [
        "OST_PipeCurves", "OST_FlexPipeCurves", "OST_PipeFitting", "OST_PipeAccessory",
        "OST_DuctCurves", "OST_FlexDuctCurves", "OST_DuctFitting", "OST_DuctAccessory", "OST_DuctTerminal",
        "OST_MechanicalEquipment", "OST_CableTray", "OST_Conduit", "OST_CableTrayFitting", "OST_ConduitFitting",
    ];

    public sealed record Resultado(IReadOnlyList<InstalacionExportada> Instalaciones,
        IReadOnlyDictionary<string, MallaExportada> Geometrias, IReadOnlyList<OmitidoExportado> Omitidos);

    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias, Action<int, int>? avance = null)
    {
        var instalaciones = new List<InstalacionExportada>();
        var geometrias = new Dictionary<string, MallaExportada>();
        var omitidos = new List<OmitidoExportado>();
        var niveles = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().OrderBy(n => n.Elevation).ToList();
        var elementos = CategoriasExportables.Where(categorias.Contains)
            .SelectMany(c => new FilteredElementCollector(doc).OfCategory(Enum.Parse<BuiltInCategory>(c)).WhereElementIsNotElementType()
                .Select(e => (Categoria: c, Elemento: e)))
            .Where(x => x.Elemento is not FamilyInstance { SuperComponent: not null })
            .ToList();
        var hechos = 0;
        foreach (var (categoria, e) in elementos)
        {
            try
            {
                instalaciones.Add(Instalacion(doc, e, categoria, marco, niveles, geometrias));
            }
            catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(e.UniqueId, categoria, ex.Message));
            }
            avance?.Invoke(++hechos, elementos.Count);
        }
        return new Resultado(instalaciones, geometrias, omitidos);
    }

    /// <summary>Clase del contrato: pipe, duct, cableTray, fitting, terminal o equipment.</summary>
    public static string Sistema(string categoria) => categoria switch
    {
        "OST_PipeCurves" or "OST_FlexPipeCurves" or "OST_Conduit" => "pipe",
        "OST_DuctCurves" or "OST_FlexDuctCurves" => "duct",
        "OST_CableTray" => "cableTray",
        "OST_DuctTerminal" => "terminal",
        "OST_MechanicalEquipment" => "equipment",
        _ => "fitting",
    };

    private static InstalacionExportada Instalacion(Document doc, Element e, string categoria, MarcoOrigen marco,
        IReadOnlyList<Level> niveles, Dictionary<string, MallaExportada> geometrias)
    {
        var malla = Mallas.De([e], marco) ?? throw new ExportadorLosas.NoTrasladable("No tiene cuerpo 3D que exportar.");
        var clave = "mep-" + e.UniqueId;
        geometrias[clave] = malla;
        var caja = e.get_BoundingBox(null);
        var tipo = doc.GetElement(e.GetTypeId()) as ElementType;
        Curva3? eje = null;
        if (e is MEPCurve && e.Location is LocationCurve { Curve: Line linea })
        {
            Punto3 P(XYZ p) => marco.Punto(Unidades.Metros(p));
            eje = new Curva3(P(linea.GetEndPoint(0)), P(linea.GetEndPoint(1)));
        }
        return new InstalacionExportada
        {
            UniqueId = e.UniqueId,
            ElementId = e.Id.Value,
            Categoria = categoria,
            Sistema = Sistema(categoria),
            Familia = tipo?.FamilyName,
            NombreTipo = tipo?.Name,
            NivelUniqueId = Nivel(doc, e, caja?.Min.Z ?? 0, niveles)?.UniqueId,
            Eje = eje,
            Seccion = Seccion(e),
            NombreSistema = NombreSistema(e),
            ClaveGeometria = clave,
            Marca = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    /// <summary>Sección del tramo: circular (tuberías, conductos redondos, tubos) o rectangular (conductos, bandejas).</summary>
    private static SeccionExportada? Seccion(Element e)
    {
        double Medida(BuiltInParameter bip) => e.get_Parameter(bip) is { HasValue: true } p ? Unidades.Metros(p.AsDouble()) : 0;
        SeccionExportada? Circular(double d) => d > 0 ? new SeccionExportada("circular", d, d) : null;
        SeccionExportada? Rectangular(double a, double h) => a > 0 && h > 0 ? new SeccionExportada("rectangular", a, h) : null;
        return e switch
        {
            Pipe => Circular(Medida(BuiltInParameter.RBS_PIPE_OUTER_DIAMETER)) ?? Circular(Medida(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)),
            Conduit => Circular(Medida(BuiltInParameter.RBS_CONDUIT_OUTER_DIAM_PARAM)) ?? Circular(Medida(BuiltInParameter.RBS_CONDUIT_DIAMETER_PARAM)),
            Duct or FlexDuct => Circular(Medida(BuiltInParameter.RBS_CURVE_DIAMETER_PARAM))
                ?? Rectangular(Medida(BuiltInParameter.RBS_CURVE_WIDTH_PARAM), Medida(BuiltInParameter.RBS_CURVE_HEIGHT_PARAM)),
            FlexPipe => Circular(Medida(BuiltInParameter.RBS_PIPE_OUTER_DIAMETER)) ?? Circular(Medida(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)),
            CableTray => Rectangular(Medida(BuiltInParameter.RBS_CABLETRAY_WIDTH_PARAM), Medida(BuiltInParameter.RBS_CABLETRAY_HEIGHT_PARAM)),
            _ => null,
        };
    }

    private static string? NombreSistema(Element e)
    {
        var nombre = (e as MEPCurve)?.MEPSystem?.Name;
        if (!string.IsNullOrWhiteSpace(nombre)) return nombre;
        nombre = e.get_Parameter(BuiltInParameter.RBS_SYSTEM_NAME_PARAM)?.AsString();
        if (!string.IsNullOrWhiteSpace(nombre)) return nombre;
        return e.get_Parameter(BuiltInParameter.RBS_SYSTEM_CLASSIFICATION_PARAM)?.AsString();
    }

    /// <summary>Su nivel de referencia; si no tiene, el último por debajo de su cuerpo.</summary>
    private static Level? Nivel(Document doc, Element e, double cota, IReadOnlyList<Level> niveles)
    {
        if (e is MEPCurve { ReferenceLevel: { } referencia }) return referencia;
        if (doc.GetElement(e.LevelId) is Level propio) return propio;
        if (e.get_Parameter(BuiltInParameter.FAMILY_LEVEL_PARAM)?.AsElementId() is { } id && doc.GetElement(id) is Level param) return param;
        if (niveles.Count == 0) return null;
        return niveles.LastOrDefault(n => n.Elevation <= cota + 1e-6) ?? niveles[0];
    }
}
