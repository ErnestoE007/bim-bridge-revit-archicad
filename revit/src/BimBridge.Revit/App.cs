using System.Reflection;
using Autodesk.Revit.UI;

namespace BimBridge.Revit;

/// <summary>Punto de entrada del add-in: crea la pestaña "BIM Bridge" en la cinta.</summary>
public sealed class App : IExternalApplication
{
    internal const string NombrePestana = "BIM Bridge";

    public Result OnStartup(UIControlledApplication application)
    {
        application.CreateRibbonTab(NombrePestana);
        var panel = application.CreateRibbonPanel(NombrePestana, "Archicad");
        var ruta = Assembly.GetExecutingAssembly().Location;

        panel.AddItem(new PushButtonData("BimBridge.Exportar", "Exportar\na Archicad", ruta, typeof(Commands.ExportarCommand).FullName)
        {
            ToolTip = "Exporta el modelo a un paquete .bimbridge para importarlo en Archicad.",
        });
        panel.AddItem(new PushButtonData("BimBridge.ExportarVarios", "Exportar\nvarios archivos", ruta, typeof(Commands.ExportarVariosCommand).FullName)
        {
            ToolTip = "Exporta una lista de archivos de Revit, uno detrás de otro. Los abre, los exporta y los cierra sin guardar.",
            AvailabilityClassName = typeof(Commands.SiempreDisponible).FullName,
        });
        panel.AddItem(new PushButtonData("BimBridge.ProbarConexion", "Probar\nconexión", ruta, typeof(Commands.ProbarConexionCommand).FullName)
        {
            ToolTip = "Comprueba si Archicad 29 y Tapir responden en este equipo (prueba P6).",
        });

        var pruebas = application.CreateRibbonPanel(NombrePestana, "Pruebas");
        pruebas.AddItem(new PushButtonData("BimBridge.CasoPatron", "Construir\nCaso Patrón", ruta, typeof(Commands.ConstruirCasoPatronCommand).FullName)
        {
            ToolTip = "Construye en este proyecto el modelo de pruebas de caso_patron\\especificacion.md.",
        });
        pruebas.AddItem(new PushButtonData("BimBridge.Instalaciones", "Añadir\ntuberías", ruta, typeof(Commands.AnadirInstalacionesCommand).FullName)
        {
            ToolTip = "Añade al Caso Patrón ya construido las tuberías y conductos de prueba (solo eso; no toca lo demás).",
        });
        pruebas.AddItem(new PushButtonData("BimBridge.ModeloGrande", "Hacer\nmodelo grande", ruta, typeof(Commands.ModeloGrandeCommand).FullName)
        {
            ToolTip = "Guarda una copia del proyecto abierto y repite su edificio hasta pasar de 20 000 elementos, para medir tiempos.",
        });
        return Result.Succeeded;
    }

    public Result OnShutdown(UIControlledApplication application) => Result.Succeeded;
}
