using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Armado;
using BimBridge.Revit.Interfaz;

namespace BimBridge.Revit.Commands;

/// <summary>Propone el acero de todos los elementos de hormigón (o de los seleccionados), deja cambiarlo y lo dibuja.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class ArmarCommand : IExternalCommand
{
    private const string Titulo = "BIM Bridge · Armar acero";

    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var ui = commandData.Application.ActiveUIDocument;
        var doc = ui?.Document;
        if (ui is null || doc is null || doc.IsFamilyDocument)
        {
            message = "Abre un proyecto con elementos de hormigón antes de armarlos.";
            return Result.Failed;
        }
        var (elementos, omitidos) = LectorArmado.Leer(doc, ui.Selection.GetElementIds());
        if (elementos.Count == 0)
        {
            new TaskDialog(Titulo) { MainInstruction = "No hay elementos de hormigón que se puedan armar", MainContent = string.Join("\n", omitidos) }.Show();
            return Result.Cancelled;
        }

        var modelo = new ArmadoModelo(elementos.Select(e => e.Datos), LectorArmado.Diametros(doc), omitidos);
        var ventana = new VentanaArmado(modelo, doc.Title);
        new WindowInteropHelper(ventana).Owner = commandData.Application.MainWindowHandle;
        if (ventana.ShowDialog() != true) return Result.Cancelled;

        var total = modelo.Total;
        var r = ArmadorModelo.Armar(doc, modelo, elementos);
        var notas = r.Errores.Concat(r.Avisos).ToList();
        new TaskDialog(Titulo)
        {
            MainInstruction = r.Hechos > 0 ? $"{r.Hechos} elementos armados" : "No se armó ningún elemento",
            MainContent = (r.Hechos > 0 ? total + ".\n\nPara cambiar algo, vuelve a pulsar «Armar acero»: salen los valores de cada elemento.\n\nNo se comprueban las cargas: el armado definitivo lo tiene que calcular y firmar el ingeniero estructural." : "")
                + (r.Errores.Count > 0 ? $"\n\n{r.Errores.Count} elementos dieron error (ver detalles)." : ""),
            ExpandedContent = notas.Count == 0 ? "" : string.Join("\n", notas.Take(40)),
        }.Show();
        return r.Hechos > 0 ? Result.Succeeded : Result.Failed;
    }
}

/// <summary>Crea o pone al día la planilla de hierros y la abre.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class PlanillaHierrosCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var ui = commandData.Application.ActiveUIDocument;
        if (ui is null || ui.Document.IsFamilyDocument)
        {
            message = "Abre un proyecto antes de crear la planilla de hierros.";
            return Result.Failed;
        }
        using var t = new Transaction(ui.Document, "Planilla de hierros (BIM Bridge)");
        t.Start();
        var (tabla, varillas, peso) = PlanillaHierros.Crear(ui.Document);
        if (varillas == 0)
        {
            t.RollBack();
            TaskDialog.Show("BIM Bridge · Planilla de hierros", "El modelo no tiene varillas. Pulsa antes «Armar acero».");
            return Result.Cancelled;
        }
        t.Commit();
        ui.ActiveView = tabla;
        TaskDialog.Show("BIM Bridge · Planilla de hierros",
            $"{varillas:N0} varillas, {peso:N0} kg.\n\nQuedan dos tablas en Navegador de proyectos → Tablas de planificación/Cantidades: «{PlanillaHierros.Detalle}» y «{PlanillaHierros.Resumen}».\n\nSi cambias el acero, vuelve a pulsar el botón para poner los pesos al día.");
        return Result.Succeeded;
    }
}
