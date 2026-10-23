using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Revit.CasoPatron;

namespace BimBridge.Revit.Commands;

/// <summary>Añade al Caso Patrón ya construido solo las tuberías y conductos de prueba. Se puede repetir: no duplica.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class AnadirInstalacionesCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var doc = commandData.Application.ActiveUIDocument?.Document;
        if (doc is null || doc.IsFamilyDocument)
        {
            message = "Abre el proyecto del Caso Patrón antes de añadir las tuberías.";
            return Result.Failed;
        }

        var cx = Constructor.ConstruirInstalaciones(doc);
        var texto = cx.Errores.Count == 0
            ? "Tuberías y conductos de prueba añadidos en Planta baja (o ya estaban)."
            : "No se pudo:\n" + string.Join("\n", cx.Errores.Select(e => "• " + e));
        new TaskDialog("BIM Bridge · Caso Patrón")
        {
            MainInstruction = cx.Errores.Count == 0 ? "Tuberías y conductos listos" : "Tuberías y conductos sin crear",
            MainContent = texto,
            ExpandedContent = cx.Avisos.Count == 0 ? "Sin avisos de Revit." : string.Join("\n", cx.Avisos),
        }.Show();
        return cx.Errores.Count == 0 ? Result.Succeeded : Result.Failed;
    }
}
