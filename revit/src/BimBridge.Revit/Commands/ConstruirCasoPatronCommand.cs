using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Revit.CasoPatron;

namespace BimBridge.Revit.Commands;

/// <summary>
/// Construye el Caso Patrón en el proyecto abierto. Pensado para un proyecto nuevo
/// con la plantilla arquitectónica métrica; se puede volver a pulsar y solo crea lo que falte.
/// </summary>
[Transaction(TransactionMode.Manual)]
public sealed class ConstruirCasoPatronCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var doc = commandData.Application.ActiveUIDocument?.Document;
        if (doc is null || doc.IsFamilyDocument)
        {
            message = "Abre un proyecto nuevo (plantilla arquitectónica métrica) antes de construir el Caso Patrón.";
            return Result.Failed;
        }

        var confirmar = new TaskDialog("BIM Bridge · Caso Patrón")
        {
            MainInstruction = "¿Construir el Caso Patrón en este proyecto?",
            MainContent = $"Se crearán niveles, muros, losas, vistas, tablas y hojas en \"{doc.Title}\". "
                + "Úsalo en un proyecto nuevo. Si ya lo construiste antes, solo se añade lo que falte.",
            CommonButtons = TaskDialogCommonButtons.Yes | TaskDialogCommonButtons.No,
            DefaultButton = TaskDialogResult.No,
        };
        if (confirmar.Show() != TaskDialogResult.Yes)
        {
            return Result.Cancelled;
        }

        var cx = Constructor.Construir(doc);

        var texto = new System.Text.StringBuilder();
        texto.AppendLine($"Hecho ({cx.Hecho.Count}): {string.Join(", ", cx.Hecho)}.");
        if (cx.Errores.Count > 0)
        {
            texto.AppendLine().AppendLine($"No se pudo ({cx.Errores.Count}):");
            cx.Errores.ForEach(e => texto.AppendLine("• " + e));
        }
        texto.AppendLine().AppendLine("Falta hacer a mano:");
        foreach (var pendiente in Constructor.AMano)
        {
            texto.AppendLine("• " + pendiente);
        }

        var resumen = new TaskDialog("BIM Bridge · Caso Patrón")
        {
            MainInstruction = cx.Errores.Count == 0 ? "Caso Patrón construido" : "Caso Patrón construido en parte",
            MainContent = texto.ToString(),
            ExpandedContent = cx.Avisos.Count == 0 ? "Sin avisos de Revit." : string.Join("\n", cx.Avisos),
        };
        resumen.Show();
        return Result.Succeeded;
    }
}
