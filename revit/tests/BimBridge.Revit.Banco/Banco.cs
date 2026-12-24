using System.Diagnostics;
using System.IO;
using System.Text.Json;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace BimBridge.Banco;

/// <summary>Solo actúa si la variable BIMBRIDGE_BANCO dice «tarea|modelo.rvt|carpeta de salida».</summary>
public sealed class Banco : IExternalApplication
{
    public Result OnStartup(UIControlledApplication app)
    {
        var encargo = Environment.GetEnvironmentVariable("BIMBRIDGE_BANCO")?.Split('|');
        if (encargo is not { Length: 3 }) return Result.Succeeded;
        app.ControlledApplication.ApplicationInitialized += (s, _) =>
        {
            var salida = Directory.CreateDirectory(encargo[2]).FullName;
            string Json(object r) => JsonSerializer.Serialize(r,
                new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping });
            string texto;
            try
            {
                var aplicacion = (Autodesk.Revit.ApplicationServices.Application)s!;
                aplicacion.FailuresProcessing += (_, e) => e.GetFailuresAccessor().DeleteAllWarnings();
                var ruta = ModelPathUtils.ConvertUserVisiblePathToModelPath(encargo[1]);
                using var opciones = new OpenOptions { DetachFromCentralOption = DetachFromCentralOption.DetachAndPreserveWorksets };
                var doc = aplicacion.OpenDocumentFile(ruta, opciones);
                // Se escribe antes de cerrar: las consultas se evalúan al convertir en texto.
                texto = Json(encargo[0] switch
                {
                    "analizar" => Analisis.Leer(doc, salida),
                    "revisar" => Armar.Revisar(doc),
                    "armar" => Armar.Probar(doc, salida, false),
                    "armar-extras" => Armar.Probar(doc, salida, true),
                    _ => throw new ArgumentException("Tarea desconocida: " + encargo[0]),
                });
            }
            catch (Exception ex)
            {
                texto = Json(new { error = ex.ToString() });
            }
            File.WriteAllText(Path.Combine(salida, encargo[0] + ".json"), texto);
            Process.GetCurrentProcess().Kill();
        };
        return Result.Succeeded;
    }

    public Result OnShutdown(UIControlledApplication app) => Result.Succeeded;
}
