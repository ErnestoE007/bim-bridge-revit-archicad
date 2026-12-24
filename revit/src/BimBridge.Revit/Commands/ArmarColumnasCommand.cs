using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Armado;
using BimBridge.Revit.Interfaz;

namespace BimBridge.Revit.Commands;

/// <summary>Propone el armado de las columnas rectangulares, deja cambiarlo y lo dibuja. Si hay columnas seleccionadas, solo esas.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class ArmarColumnasCommand : IExternalCommand
{
    private const string Titulo = "BIM Bridge · Armar columnas";

    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var ui = commandData.Application.ActiveUIDocument;
        var doc = ui?.Document;
        if (ui is null || doc is null || doc.IsFamilyDocument)
        {
            message = "Abre un proyecto con columnas antes de armarlas.";
            return Result.Failed;
        }
        var (columnas, omitidas) = LectorColumnas.Leer(doc, ui.Selection.GetElementIds());
        if (columnas.Count == 0)
        {
            TaskDialog.Show(Titulo, "No hay pilares estructurales que se puedan armar.\n" + string.Join("\n", omitidas));
            return Result.Cancelled;
        }

        var modelo = new ArmadoModelo(columnas.Select(c => c.Datos), LectorColumnas.Diametros(doc), omitidas);
        var ventana = new VentanaArmado(modelo, doc.Title);
        new WindowInteropHelper(ventana).Owner = commandData.Application.MainWindowHandle;
        if (ventana.ShowDialog() != true) return Result.Cancelled;

        var porId = columnas.ToDictionary(c => c.Datos.Id);
        var errores = new List<string>();
        var avisos = new AvisosArmado();
        var hechas = 0;
        using var t = new Transaction(doc, "Armar columnas (BIM Bridge)");
        t.Start();
        t.SetFailureHandlingOptions(t.GetFailureHandlingOptions().SetFailuresPreprocessor(avisos).SetClearAfterRollback(true));
        var constructor = new ConstructorArmado(doc, modelo.Reglas);
        foreach (var fila in modelo.Elegidas)
        foreach (var id in fila.Columnas)
        {
            using var parte = new SubTransaction(doc);
            parte.Start();
            try
            {
                constructor.Armar(porId[id], fila.Armado);
                parte.Commit();
                hechas++;
            }
            catch (Exception ex) when (ex is Autodesk.Revit.Exceptions.ApplicationException or InvalidOperationException)
            {
                parte.RollBack();
                // Lo creado en la parte deshecha (tipos de varilla, gancho) ya no existe.
                constructor = new ConstructorArmado(doc, modelo.Reglas);
                errores.Add($"Columna {id} ({fila.Tipo}): {ex.Message}");
            }
        }
        if (hechas == 0) t.RollBack();
        else if (t.Commit() != TransactionStatus.Committed)
        {
            errores.Add("Revit deshizo todo el armado al terminar.");
            hechas = 0;
        }

        var notas = errores.Concat(avisos.Textos).ToList();
        new TaskDialog(Titulo)
        {
            MainInstruction = hechas > 0 ? $"{hechas} columnas armadas" : "No se armó ninguna columna",
            MainContent = (hechas > 0 ? modelo.Total + ".\n\nPara cambiar algo, vuelve a pulsar «Armar columnas»: salen los valores de cada columna.\n\nNo se comprueban las cargas: el armado definitivo lo tiene que calcular y firmar el ingeniero estructural." : "")
                + (errores.Count > 0 ? $"\n\n{errores.Count} columnas dieron error (ver detalles)." : ""),
            ExpandedContent = notas.Count == 0 ? "" : string.Join("\n", notas.Take(40)),
        }.Show();
        return hechas > 0 ? Result.Succeeded : Result.Failed;
    }

    /// <summary>Anota los avisos de Revit y los quita de en medio para que no salga una ventana por columna.</summary>
    private sealed class AvisosArmado : IFailuresPreprocessor
    {
        public SortedSet<string> Textos { get; } = [];

        public FailureProcessingResult PreprocessFailures(FailuresAccessor accesor)
        {
            foreach (var f in accesor.GetFailureMessages().Where(f => f.GetSeverity() == FailureSeverity.Warning))
            {
                Textos.Add("Aviso de Revit: " + f.GetDescriptionText());
                accesor.DeleteWarning(f);
            }
            return FailureProcessingResult.Continue;
        }
    }
}
