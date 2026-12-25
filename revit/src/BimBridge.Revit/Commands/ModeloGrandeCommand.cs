using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace BimBridge.Revit.Commands;

/// <summary>
/// Hace un modelo de más de 20 000 elementos para medir tiempos: guarda el proyecto abierto con OTRO nombre y repite su
/// edificio en cuadrícula. El archivo original se queda como estaba en el disco.
/// </summary>
[Transaction(TransactionMode.Manual)]
public sealed class ModeloGrandeCommand : IExternalCommand
{
    private const int Meta = 20_000;
    private const string Titulo = "BIM Bridge · Modelo grande";

    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var doc = commandData.Application.ActiveUIDocument?.Document;
        if (doc is null || doc.IsFamilyDocument || doc.PathName.Length == 0)
        {
            message = "Abre un proyecto de Revit guardado en tu equipo (por ejemplo, Caso Patron.rvt).";
            return Result.Failed;
        }
        if (doc.IsWorkshared || doc.IsModified)
        {
            message = doc.IsWorkshared ? "Este proyecto es compartido: usa uno que no lo sea."
                : "Este proyecto tiene cambios sin guardar. Guárdalo o ciérralo sin guardar, y ábrelo de nuevo.";
            return Result.Failed;
        }
        var base_ = Copiables(doc);
        if (base_.Count == 0)
        {
            message = "El proyecto no tiene elementos que repetir.";
            return Result.Failed;
        }

        var destino = Path.Combine(Path.GetDirectoryName(doc.PathName)!, "Modelo grande BIM Bridge.rvt");
        var pregunta = new TaskDialog(Titulo)
        {
            MainInstruction = "¿Hacer un modelo grande de prueba?",
            MainContent = $"Se guarda una copia y en ella se repite el edificio hasta pasar de {Meta:N0} elementos. Puede tardar varios minutos.\n\n"
                + $"Copia: {destino}\nTu archivo «{Path.GetFileName(doc.PathName)}» no se cambia."
                + (File.Exists(destino) ? "\n\nYa existe una copia con ese nombre: se sustituye." : ""),
            CommonButtons = TaskDialogCommonButtons.Yes | TaskDialogCommonButtons.No,
            DefaultButton = TaskDialogResult.No,
        };
        if (pregunta.Show() != TaskDialogResult.Yes) return Result.Cancelled;

        doc.SaveAs(destino, new SaveAsOptions { OverwriteExistingFile = true });
        var reloj = System.Diagnostics.Stopwatch.StartNew();
        var sinCopiar = new List<string>();
        var total = Repetir(doc, base_, sinCopiar);
        doc.Save();

        new TaskDialog(Titulo)
        {
            MainInstruction = $"Modelo grande listo: {total:N0} elementos",
            MainContent = $"Guardado en {destino} en {reloj.Elapsed.TotalMinutes:0.0} min."
                + (total < Meta ? $"\n\nNo llegó a {Meta:N0}: mira los detalles." : ""),
            ExpandedContent = sinCopiar.Count == 0 ? "Se copió todo." : string.Join("\n", sinCopiar.Distinct().Take(40)),
        }.Show();
        return Result.Succeeded;
    }

    /// <summary>Lo que se puede copiar entero. Lo que va dentro de otro (hojas de muro cortina, tramos de escalera, piezas de
    /// un muro apilado) se copia con él.</summary>
    private static List<ElementId> Copiables(Document doc) => new FilteredElementCollector(doc)
        .WhereElementIsNotElementType()
        .Where(e => e.Category is { CategoryType: CategoryType.Model } && !e.ViewSpecific
            && (e.GetTypeId() != ElementId.InvalidElementId || e is Opening or Autodesk.Revit.DB.Architecture.Room)
            && e is not (RevitLinkInstance or ImportInstance or Panel or Mullion or Group or HostedSweep
                or Autodesk.Revit.DB.Architecture.StairsRun or Autodesk.Revit.DB.Architecture.StairsLanding
                or Autodesk.Revit.DB.Architecture.TopographySurface)
            && !(e is Wall { IsStackedWallMember: true })
            && !(e is FamilyInstance { SuperComponent: not null })
            && e.get_BoundingBox(null) is not null)
        .Select(e => e.Id).ToList();

    private static int Repetir(Document doc, List<ElementId> originales, List<string> sinCopiar)
    {
        var (ancho, fondo) = Tamano(doc, originales);
        var copias = (int)Math.Ceiling((double)Meta / originales.Count);
        var porFila = (int)Math.Ceiling(Math.Sqrt(copias));
        var grupos = new List<List<ElementId>> { originales };
        for (var i = 1; i < copias; i++)
        {
            var paso = new XYZ(i % porFila * ancho, i / porFila * fondo, 0);
            var siguientes = new List<List<ElementId>>();
            foreach (var g in grupos)
            {
                if (Copiar(doc, g, paso, out var fallo))
                {
                    siguientes.Add(g);
                }
                else if (g.Count > 1)
                {
                    // Algo del grupo no se deja copiar: se prueba categoría por categoría y, si sigue fallando, se deja fuera.
                    foreach (var parte in g.GroupBy(id => doc.GetElement(id).Category.Name).Select(x => (x.Key, Ids: x.ToList())))
                    {
                        if (Copiar(doc, parte.Ids, paso, out fallo)) siguientes.Add(parte.Ids);
                        else sinCopiar.Add($"{parte.Key} ({parte.Ids.Count}): {fallo}");
                    }
                }
                else
                {
                    sinCopiar.Add($"{doc.GetElement(g[0]).Category.Name}: {fallo}");
                }
            }
            grupos = siguientes;
            if (grupos.Count == 0) break;
        }
        return Copiables(doc).Count;
    }

    private static bool Copiar(Document doc, ICollection<ElementId> ids, XYZ paso, out string fallo)
    {
        using var t = new Transaction(doc, "BIM Bridge: repetir edificio");
        t.Start();
        var opciones = t.GetFailureHandlingOptions();
        opciones.SetFailuresPreprocessor(new SinAvisos());
        opciones.SetClearAfterRollback(true);
        t.SetFailureHandlingOptions(opciones);
        try
        {
            ElementTransformUtils.CopyElements(doc, ids, paso);
            fallo = "Revit deshizo la copia.";
            return t.Commit() == TransactionStatus.Committed;
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException ex)
        {
            fallo = ex.Message;
            if (t.HasStarted() && !t.HasEnded()) t.RollBack();
            return false;
        }
    }

    /// <summary>Lo que ocupa el edificio en planta más un pasillo de 5 m, en pies.</summary>
    private static (double Ancho, double Fondo) Tamano(Document doc, IEnumerable<ElementId> ids)
    {
        double x0 = double.MaxValue, y0 = double.MaxValue, x1 = double.MinValue, y1 = double.MinValue;
        foreach (var caja in ids.Select(id => doc.GetElement(id).get_BoundingBox(null)).Where(c => c is not null))
        {
            x0 = Math.Min(x0, caja.Min.X); y0 = Math.Min(y0, caja.Min.Y);
            x1 = Math.Max(x1, caja.Max.X); y1 = Math.Max(y1, caja.Max.Y);
        }
        const double pasillo = 5 / 0.3048;
        return (x1 - x0 + pasillo, y1 - y0 + pasillo);
    }

    /// <summary>Los avisos (nombres repetidos, elementos superpuestos del propio modelo) no paran la copia; los errores la deshacen.</summary>
    private sealed class SinAvisos : IFailuresPreprocessor
    {
        public FailureProcessingResult PreprocessFailures(FailuresAccessor a)
        {
            a.DeleteAllWarnings();
            return a.GetFailureMessages().Any(f => f.GetSeverity() >= FailureSeverity.Error)
                ? FailureProcessingResult.ProceedWithRollBack : FailureProcessingResult.Continue;
        }
    }
}
