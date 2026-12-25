using System.IO;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;

namespace BimBridge.Banco;

/// <summary>Qué hay en un modelo de ingeniería: elementos de hormigón, armaduras, planos, detalles y textos.</summary>
internal static class Analisis
{
    private static double Mm(double x) => Math.Round(UnitUtils.ConvertFromInternalUnits(x, UnitTypeId.Millimeters), 1);

    public static object Leer(Document doc, string salida)
    {
        string Tipo(Element e) => doc.GetElement(e.GetTypeId()) is ElementType t ? $"{t.FamilyName}: {t.Name}" : e.GetType().Name;
        IEnumerable<Element> De(BuiltInCategory c) => new FilteredElementCollector(doc).OfCategory(c).WhereElementIsNotElementType();

        var estructura = new[] { BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralFraming,
                BuiltInCategory.OST_StructuralFoundation, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Walls, BuiltInCategory.OST_Stairs,
                BuiltInCategory.OST_GenericModel, BuiltInCategory.OST_StructConnections, BuiltInCategory.OST_StructuralTruss }
            .ToDictionary(c => c.ToString(), c => De(c).GroupBy(e => (T: Tipo(e), M: Material(doc, e)))
                .Select(g => new { tipo = g.Key.T, material = g.Key.M, cantidad = g.Count(),
                    ejemplo = g.First().Id.Value, largos = g.Select(Largo).Where(l => l > 0).Order().ToList() is { Count: > 0 } l ? $"{l[0]}–{l[^1]} mm" : null,
                    anfitrion = Valido(g.First()) }).OrderByDescending(x => x.cantidad).ToList());

        var barras = new FilteredElementCollector(doc).OfClass(typeof(Rebar)).Cast<Rebar>().Select(r =>
        {
            var tipo = (RebarBarType)doc.GetElement(r.GetTypeId());
            var forma = r.IsRebarShapeDriven() ? (doc.GetElement(r.GetShapeId()) as RebarShape)?.Name : "libre";
            var h = doc.GetElement(r.GetHostId());
            return new { host = h?.Category?.Name ?? "?", tipoHost = h is null ? "?" : Tipo(h), diametro = Mm(tipo.BarNominalDiameter), forma,
                estilo = r.get_Parameter(BuiltInParameter.REBAR_ELEM_HOOK_STYLE)?.AsValueString(), regla = r.LayoutRule.ToString(),
                n = r.NumberOfBarPositions, sep = r.IsRebarShapeDriven() && r.NumberOfBarPositions > 1 ? Mm(r.MaxSpacing) : 0,
                g0 = Nombre(doc, r.GetHookTypeId(0)), g1 = Nombre(doc, r.GetHookTypeId(1)) };
        }).ToList();
        var armadura = barras.GroupBy(b => (b.host, b.tipoHost, b.diametro, b.forma, b.estilo, b.regla, b.g0, b.g1)).Select(g => new
        {
            g.Key.host, g.Key.tipoHost, g.Key.diametro, g.Key.forma, g.Key.estilo, g.Key.regla, gancho0 = g.Key.g0, gancho1 = g.Key.g1,
            conjuntos = g.Count(), barras = g.Sum(b => b.n), separaciones = string.Join(" / ", g.Select(b => b.sep).Distinct().Order().Take(12)),
        }).OrderByDescending(x => x.barras).ToList();

        var otras = new Dictionary<string, int>
        {
            ["AreaReinforcement"] = Cuenta<AreaReinforcement>(doc), ["PathReinforcement"] = Cuenta<PathReinforcement>(doc),
            ["RebarInSystem"] = Cuenta<RebarInSystem>(doc), ["RebarContainer"] = Cuenta<RebarContainer>(doc),
            ["FabricArea"] = Cuenta<FabricArea>(doc), ["FabricSheet"] = Cuenta<FabricSheet>(doc), ["RebarCoupler"] = Cuenta<RebarCoupler>(doc),
        };
        var textos = new FilteredElementCollector(doc).OfClass(typeof(TextNote)).Cast<TextNote>()
            .GroupBy(t => doc.GetElement(t.OwnerViewId)?.Name ?? "?")
            .ToDictionary(g => g.Key, g => g.Select(t => t.Text.Trim().Replace("\r", " / ")).Distinct().ToList());
        var importados = new FilteredElementCollector(doc).OfClass(typeof(ImportInstance)).Cast<ImportInstance>()
            .Select(i => $"{i.Category?.Name} en {doc.GetElement(i.OwnerViewId)?.Name ?? "modelo"}").Distinct().ToList();
        var vistas = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Where(v => !v.IsTemplate).ToList();
        var detalles = De(BuiltInCategory.OST_DetailComponents).GroupBy(e => $"{doc.GetElement(e.OwnerViewId)?.Name} · {Tipo(e)}")
            .ToDictionary(g => g.Key, g => g.Count());
        var hojas = vistas.OfType<ViewSheet>().Where(h => !h.IsPlaceholder).ToList();
        if (hojas.Count > 0)
        {
            using var op = new ImageExportOptions
            {
                ExportRange = ExportRange.SetOfViews, FilePath = Path.Combine(salida, "hoja"), HLRandWFViewsFileType = ImageFileType.PNG,
                ShadowViewsFileType = ImageFileType.PNG, ZoomType = ZoomFitType.FitToPage, PixelSize = 3000, ImageResolution = ImageResolution.DPI_150,
            };
            op.SetViewsAndSheets([.. hojas.Take(40).Select(h => h.Id)]);
            doc.ExportImage(op);
        }
        return new
        {
            niveles = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().OrderBy(n => n.ProjectElevation).Select(n => $"{n.Name}: {Mm(n.ProjectElevation) / 1000:0.00}"),
            estructura, totalBarras = barras.Count, armadura, otras,
            tiposVarilla = new FilteredElementCollector(doc).OfClass(typeof(RebarBarType)).Cast<RebarBarType>().Select(t => $"{t.Name} = {Mm(t.BarNominalDiameter)}"),
            ganchos = new FilteredElementCollector(doc).OfClass(typeof(RebarHookType)).Select(t => t.Name),
            formas = new FilteredElementCollector(doc).OfClass(typeof(RebarShape)).GetElementCount(),
            hojas = hojas.Select(h => $"{h.SheetNumber} · {h.Name}: {string.Join(", ", h.GetAllPlacedViews().Select(v => doc.GetElement(v).Name))}"),
            vistas = vistas.Where(v => v is not ViewSheet).Select(v => $"{v.ViewType}: {v.Name}"), importados, detalles, textos,
        };
    }

    private static int Cuenta<T>(Document doc) => new FilteredElementCollector(doc).OfClass(typeof(T)).GetElementCount();
    private static string? Nombre(Document doc, ElementId id) => id == ElementId.InvalidElementId ? null : doc.GetElement(id)?.Name;
    private static bool Valido(Element e) => RebarHostData.GetRebarHostData(e)?.IsValidHost() == true;

    private static double Largo(Element e) => e.Location is LocationCurve lc ? Mm(lc.Curve.Length)
        : Mm(e.get_Parameter(BuiltInParameter.INSTANCE_LENGTH_PARAM)?.AsDouble() ?? 0);

    private static string? Material(Document doc, Element e)
    {
        var id = e.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)?.AsElementId();
        if (id is null || id == ElementId.InvalidElementId) id = e.GetMaterialIds(false).FirstOrDefault();
        return id is null ? null : doc.GetElement(id)?.Name;
    }
}
