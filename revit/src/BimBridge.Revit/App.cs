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
        panel.AddItem(new PushButtonData("BimBridge.ProbarConexion", "Probar\nconexión", ruta, typeof(Commands.ProbarConexionCommand).FullName)
        {
            ToolTip = "Comprueba si Archicad 29 y Tapir responden en este equipo (prueba P6).",
        });

        var estructura = application.CreateRibbonPanel(NombrePestana, "Estructura");
        estructura.AddItem(new PushButtonData("BimBridge.Armar", "Armar\nacero", ruta, typeof(Commands.ArmarCommand).FullName)
        {
            ToolTip = "Propone el acero de columnas, vigas, riostras, nervios, zapatas, losas, muros y escaleras de hormigón (los seleccionados o todos), deja cambiarlo y lo dibuja.",
        });
        estructura.AddItem(new PushButtonData("BimBridge.Planilla", "Planilla\nde hierros", ruta, typeof(Commands.PlanillaHierrosCommand).FullName)
        {
            ToolTip = "Crea la tabla con todas las varillas del modelo y el resumen por diámetro, con su peso en kg.",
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
        return Result.Succeeded;
    }

    public Result OnShutdown(UIControlledApplication application) => Result.Succeeded;
}
