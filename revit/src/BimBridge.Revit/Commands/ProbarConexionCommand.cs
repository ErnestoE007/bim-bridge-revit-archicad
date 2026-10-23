using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Core;

namespace BimBridge.Revit.Commands;

/// <summary>Prueba P6: ¿puede Revit hablar con la API JSON de Archicad en localhost:19723?</summary>
[Transaction(TransactionMode.ReadOnly)]
public sealed class ProbarConexionCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        using var cliente = new ArchicadJsonClient();
        // La API de Revit no se usa aquí, así que esperar la tarea en este hilo es seguro.
        var estado = Task.Run(() => cliente.ProbarConexionAsync()).GetAwaiter().GetResult();

        string texto;
        if (!estado.Vivo)
        {
            texto = "No hay respuesta de Archicad en el puerto 19723.\n\n" +
                    "Abre Archicad 29 con un proyecto y vuelve a probar.\n\n" +
                    $"Detalle: {estado.Error}";
        }
        else
        {
            var tapirOk = VersionTapir.EsCompatible(estado.VersionTapir);
            texto = $"Archicad responde: {estado.VersionArchicad}\n" +
                    $"Tapir: {estado.VersionTapir ?? "no instalado"}" +
                    (tapirOk ? " (compatible)" : $" (se necesita ≥ {VersionTapir.Minima})") +
                    (estado.Error is null ? "" : $"\n\n{estado.Error}");
        }

        TaskDialog.Show("BIM Bridge · Prueba P6", texto);
        return Result.Succeeded;
    }
}
