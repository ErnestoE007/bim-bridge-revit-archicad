using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 15: las hojas del documento para sheets.json. Coordenadas de hoja en metros desde la esquina inferior
/// izquierda del cajetín. Cada vista colocada lleva su marco en la hoja y dónde cae el origen de su plano 2D, que es
/// lo que necesita Archicad para colocar el dibujo exacto (P18).
/// </summary>
public static class ExportadorHojas
{
    private static readonly BuiltInParameter[] ParametrosCajetin =
    [
        BuiltInParameter.SHEET_DRAWN_BY, BuiltInParameter.SHEET_CHECKED_BY, BuiltInParameter.SHEET_APPROVED_BY,
        BuiltInParameter.SHEET_DESIGNED_BY, BuiltInParameter.SHEET_ISSUE_DATE,
    ];

    public static IReadOnlyList<HojaExportada> Leer(Document doc, MarcoOrigen marco)
    {
        var organizacion = BrowserOrganization.GetCurrentBrowserOrganizationForSheets(doc);
        return new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>()
            .Where(h => !h.IsPlaceholder && !h.IsTemplate)
            .OrderBy(h => h.SheetNumber, StringComparer.CurrentCulture)
            .Select(h => Leer(doc, h, marco, organizacion))
            .ToList();
    }

    private static HojaExportada Leer(Document doc, ViewSheet h, MarcoOrigen marco, BrowserOrganization? organizacion)
    {
        var cajetin = new FilteredElementCollector(doc, h.Id).OfCategory(BuiltInCategory.OST_TitleBlocks)
            .WhereElementIsNotElementType().OfType<FamilyInstance>().FirstOrDefault();
        var caja = cajetin?.get_BoundingBox(h);
        var origen = caja is null ? XYZ.Zero : new XYZ(caja.Min.X, caja.Min.Y, 0);
        Punto2 EnHoja(XYZ p) => new(Unidades.Metros(p.X - origen.X), Unidades.Metros(p.Y - origen.Y));

        CajetinExportado? datosCajetin = null;
        if (cajetin is not null && caja is not null)
        {
            var ancho = cajetin.get_Parameter(BuiltInParameter.SHEET_WIDTH)?.AsDouble() ?? 0;
            var alto = cajetin.get_Parameter(BuiltInParameter.SHEET_HEIGHT)?.AsDouble() ?? 0;
            if (ancho <= 0 || alto <= 0) (ancho, alto) = (caja.Max.X - caja.Min.X, caja.Max.Y - caja.Min.Y);
            datosCajetin = new CajetinExportado(cajetin.Symbol.FamilyName, cajetin.Symbol.Name, Unidades.Metros(ancho), Unidades.Metros(alto));
        }

        var parametros = new Dictionary<string, object?>();
        foreach (var bip in ParametrosCajetin)
        {
            if (h.get_Parameter(bip) is { } p && p.AsString() is { Length: > 0 } valor) parametros[p.Definition.Name] = valor;
        }

        var vistas = new List<VistaColocada>();
        foreach (var id in h.GetAllViewports())
        {
            if (doc.GetElement(id) is not Viewport vp || doc.GetElement(vp.ViewId) is not View vista) continue;
            var marcoHoja = vp.GetBoxOutline();
            var (origenVista, angulo) = OrigenEnHoja(doc, vp, vista, marco, origen);
            vistas.Add(new VistaColocada(vp.UniqueId, vista.UniqueId, EnHoja(vp.GetBoxCenter()), EnHoja(marcoHoja.MinimumPoint),
                EnHoja(marcoHoja.MaximumPoint), vp.Rotation.ToString(),
                vp.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)?.AsString(),
                vista.get_Parameter(BuiltInParameter.VIEW_DESCRIPTION)?.AsString() is { Length: > 0 } titulo ? titulo : vista.Name,
                origenVista, angulo));
        }

        var tablas = new FilteredElementCollector(doc, h.Id).OfClass(typeof(ScheduleSheetInstance)).Cast<ScheduleSheetInstance>()
            .Where(t => !t.IsTitleblockRevisionSchedule && doc.GetElement(t.ScheduleId) is { } tabla)
            .Select(t => t.get_BoundingBox(h) is { } c
                ? new TablaColocada(t.UniqueId, doc.GetElement(t.ScheduleId).UniqueId, EnHoja(t.Point), EnHoja(c.Min), EnHoja(c.Max))
                : new TablaColocada(t.UniqueId, doc.GetElement(t.ScheduleId).UniqueId, EnHoja(t.Point)))
            .ToList();

        var tablaRevisiones = new FilteredElementCollector(doc, h.Id).OfClass(typeof(ScheduleSheetInstance)).Cast<ScheduleSheetInstance>()
            .Where(t => t.IsTitleblockRevisionSchedule)
            .Select(t => t.get_BoundingBox(h) is { } c
                ? new TablaColocada(t.UniqueId, "", EnHoja(t.Point), EnHoja(c.Min), EnHoja(c.Max))
                : new TablaColocada(t.UniqueId, "", EnHoja(t.Point)))
            .FirstOrDefault();

        var revisiones = h.GetAllRevisionIds().Select(doc.GetElement).OfType<Revision>()
            .Select(r => new RevisionExportada(r.SequenceNumber, h.GetRevisionNumberOnSheet(r.Id) ?? r.RevisionNumber ?? "",
                r.RevisionDate ?? "", r.Description ?? "", r.IssuedBy, r.IssuedTo))
            .ToList();

        return new HojaExportada
        {
            UniqueId = h.UniqueId,
            Numero = h.SheetNumber,
            Nombre = h.Name,
            Carpetas = organizacion?.GetFolderItems(h.Id).Select(f => f.Name).Where(n => !string.IsNullOrWhiteSpace(n)).ToList() ?? [],
            Cajetin = datosCajetin,
            Parametros = parametros,
            Vistas = vistas,
            Tablas = tablas,
            Revisiones = revisiones,
            TablaRevisiones = tablaRevisiones,
        };
    }

    /// <summary>
    /// Dónde cae en la hoja el origen del plano 2D de la vista y con qué giro: tres puntos de la vista pasados por la
    /// proyección de Revit (modelo → vista → hoja) y por el plano 2D de BIM Bridge. null si la vista no tiene plano 2D.
    /// </summary>
    private static (Punto2?, double?) OrigenEnHoja(Document doc, Viewport vp, View vista, MarcoOrigen marco, XYZ origenHoja)
    {
        try
        {
            if (ExportadorVistas.Proyector(doc, vista, marco) is not { } proyector) return (null, null);
            var aProyeccion = vista.GetModelToProjectionTransforms().FirstOrDefault()?.GetModelToProjectionTransform();
            if (aProyeccion is null) return (null, null);
            var aHoja = vp.GetProjectionToSheetTransform();
            var o = vista.Origin;
            (Punto2, Punto2) Par(XYZ interno)
            {
                var hoja = aHoja.OfPoint(aProyeccion.OfPoint(interno)) - origenHoja;
                return (proyector.Punto(Unidades.Metros(interno)), new Punto2(Unidades.Metros(hoja.X), Unidades.Metros(hoja.Y)));
            }
            var paso = UnitUtils.ConvertToInternalUnits(1.0, UnitTypeId.Meters);
            var (origenVista, giro, _) = AjusteHoja.Resolver(Par(o), Par(o + vista.RightDirection * paso), Par(o + vista.UpDirection * paso));
            return (origenVista, giro);
        }
        catch (Exception ex) when (ex is ArgumentException or Autodesk.Revit.Exceptions.ApplicationException)
        {
            return (null, null);
        }
    }
}
