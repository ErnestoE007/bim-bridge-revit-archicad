using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 17 · vía IFC: muros cortina y barandillas en un IFC propio (ifc/elementos.ifc) con el exportador IFC de
/// Revit, en lugar de como Forma. Para exportar solo esos elementos se aíslan en una vista 3D temporal dentro de una
/// transacción que se deshace al acabar: el modelo queda igual.
/// </summary>
public static class ExportadorIfc
{
    /// <summary>Los elementos que irán por IFC, con su GlobalId (el que pone el exportador IFC de Revit).</summary>
    public static IReadOnlyList<ElementoIfc> Elementos(Document doc, IEnumerable<string> uniqueIds) =>
        uniqueIds.Select(uid => doc.GetElement(uid)).OfType<Element>()
            .Select(e => new ElementoIfc(e.UniqueId, Categoria(e), e.Name, Ifc.GlobalId(ExportUtils.GetExportId(doc, e.Id))))
            .ToList();

    private static string Categoria(Element e) =>
        e.Category is { } c ? "OST_" + ((BuiltInCategory)c.Id.Value).ToString().Replace("OST_", "") : "OST_GenericModel";

    /// <summary>
    /// Base de coordenadas del exportador IFC de Revit (opción «SitePlacement») que coincide con el origen elegido:
    /// así el IFC cae en Archicad donde el resto del modelo (P23: con la base por defecto llegaba girado y desplazado).
    /// </summary>
    public static string BaseIfc(OrigenCoordenadas origen) => origen switch
    {
        OrigenCoordenadas.ProjectBasePoint => "Project",
        OrigenCoordenadas.SurveyPoint => "Shared",
        _ => "Internal",
    };

    /// <summary>Escribe &lt;carpeta&gt;/ifc/elementos.ifc. Devuelve null si salió bien o el motivo si no.</summary>
    public static string? Exportar(Document doc, IReadOnlyList<ElementoIfc> elementos, string carpeta, OrigenCoordenadas origen)
    {
        var ids = elementos.Select(e => doc.GetElement(e.UniqueId)?.Id).OfType<ElementId>().ToList();
        if (ids.Count == 0) return null;
        var destino = Path.Combine(carpeta, Path.GetDirectoryName(Ifc.Archivo)!);
        Directory.CreateDirectory(destino);
        using var t = new Transaction(doc, "BIM Bridge · exportar IFC");
        t.Start();
        try
        {
            var tipo = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>()
                .First(v => v.ViewFamily == ViewFamily.ThreeDimensional);
            var vista = View3D.CreateIsometric(doc, tipo.Id);
            vista.IsolateElementsTemporary(ids);
            vista.ConvertTemporaryHideIsolateToPermanent();
            doc.Regenerate();
            var opciones = new IFCExportOptions { FileVersion = IFCVersion.IFC2x3CV2, FilterViewId = vista.Id, ExportBaseQuantities = false };
            opciones.AddOption("SitePlacement", BaseIfc(origen));
            var ok = doc.Export(destino, Path.GetFileNameWithoutExtension(Ifc.Archivo), opciones);
            return ok && File.Exists(Path.Combine(carpeta, Ifc.Archivo)) ? null : "el exportador IFC de Revit no escribió el archivo";
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException ex)
        {
            return ex.Message;
        }
        finally
        {
            t.RollBack();
        }
    }
}
