using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 14: las vistas del documento para views.json. Plantas (de suelo, de techo, de áreas y de ingeniería) con su
/// nivel; secciones, alzados y detalles con su marco y su caja de recorte; vistas de dibujo y leyendas como hojas 2D;
/// las 3D se anotan para el informe. Las plantillas de vista, las tablas y los planos no son vistas aquí.
/// </summary>
public static class ExportadorVistas
{
    public static IReadOnlyList<VistaExportada> Leer(Document doc, MarcoOrigen marco)
    {
        var salida = new List<VistaExportada>();
        foreach (var v in new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>()
                     .Where(v => !v.IsTemplate).OrderBy(v => v.ViewType.ToString()).ThenBy(v => v.Name, StringComparer.CurrentCulture))
        {
            if (Leer(doc, v, marco) is { } vista)
            {
                salida.Add(Proyector(v, vista, marco) is { } proyector
                    ? vista with { Anotaciones = ExportadorAnotaciones.Leer(doc, v, proyector) }
                    : vista);
            }
        }
        return salida;
    }

    private static VistaExportada? Leer(Document doc, View v, MarcoOrigen marco)
    {
        var plantilla = doc.GetElement(v.ViewTemplateId)?.Name;
        var basica = (string tipo) => new VistaExportada
        {
            UniqueId = v.UniqueId, Nombre = v.Name, Tipo = tipo, Escala = Escala(v), Plantilla = plantilla,
        };
        switch (v)
        {
            case ViewPlan p when p.GenLevel is { } nivel && TipoPlanta(p) is { } tipo:
                return basica(tipo) with { NivelUniqueId = nivel.UniqueId };
            case ViewSection s when s.ViewType is ViewType.Section or ViewType.Elevation or ViewType.Detail:
                return Corte(s, basica(s.ViewType.ToString()), marco);
            case ViewDrafting:
                return basica("DraftingView");
            case View3D:
                return basica("ThreeD");
            default:
                return v.ViewType == ViewType.Legend ? basica("Legend") : null;
        }
    }

    /// <summary>Las llamadas de planta (ViewType.Detail en un ViewPlan) son plantas de su nivel.</summary>
    private static string? TipoPlanta(ViewPlan p) => p.ViewType switch
    {
        ViewType.FloorPlan or ViewType.Detail => "FloorPlan",
        ViewType.CeilingPlan => "CeilingPlan",
        ViewType.AreaPlan => "AreaPlan",
        ViewType.EngineeringPlan => "EngineeringPlan",
        _ => null,
    };

    private static VistaExportada Corte(ViewSection s, VistaExportada vista, MarcoOrigen marco)
    {
        var caja = s.CropBox;
        var origen = marco.Punto(Unidades.Metros(caja.Transform.Origin));
        double? profundidad = null;
        if (s.get_Parameter(BuiltInParameter.VIEWER_BOUND_FAR_CLIPPING) is { } recorta && recorta.AsInteger() != 0
            && s.get_Parameter(BuiltInParameter.VIEWER_BOUND_OFFSET_FAR) is { } lejos)
        {
            profundidad = Unidades.Metros(lejos.AsDouble());
        }
        return vista with
        {
            Origen = origen,
            Direccion = marco.Vector(Vector(s.ViewDirection)),
            Arriba = marco.Vector(Vector(s.UpDirection)),
            CajaMin = Unidades.Metros(caja.Min),
            CajaMax = Unidades.Metros(caja.Max),
            CajaActiva = s.CropBoxActive,
            Profundidad = profundidad,
        };
    }

    private static Punto3 Vector(XYZ v) => new(v.X, v.Y, v.Z);

    /// <summary>El plano 2D de una vista (el de sus anotaciones), para colocarla en una hoja; null si no tiene (3D).</summary>
    internal static ProyectorVista? Proyector(Document doc, View v, MarcoOrigen marco) =>
        Leer(doc, v, marco) is { } vista ? Proyector(v, vista, marco) : null;

    /// <summary>Cómo se llevan las anotaciones de la vista a su plano 2D; null si no se exportan (3D).</summary>
    private static ProyectorVista? Proyector(View v, VistaExportada vista, MarcoOrigen marco)
    {
        if (VistaExportada.EsPlanta(vista.Tipo)) return ProyectorVista.Planta(marco);
        if (VistaExportada.EsCorte(vista.Tipo) && vista.Direccion is { } d && Math.Abs(d.Z) < 0.9)
        {
            return ProyectorVista.Corte(marco, marco.Vector(Vector(v.RightDirection)), d);
        }
        return vista.Ruta == "2D" ? ProyectorVista.Dibujo() : null;
    }

    private static int Escala(View v) => v.Scale > 0 ? v.Scale : 1;
}
