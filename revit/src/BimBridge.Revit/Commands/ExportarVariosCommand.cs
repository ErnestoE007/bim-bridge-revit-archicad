using System.Reflection;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Exportacion;
using BimBridge.Revit.Interfaz;

namespace BimBridge.Revit.Commands;

/// <summary>Abre «Exportar varios archivos»: una lista de .rvt que se exportan uno detrás de otro sin guardarlos.</summary>
[Transaction(TransactionMode.Manual)]
public sealed class ExportarVariosCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var ui = commandData.Application;
        var instalacion = Instalacion.Leer(Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)!);
        var (perfiles, problemaPerfiles) = PerfilesOficina.Cargar(PerfilesOficina.RutaPorDefecto);
        var (varios, problemaVarios) = PreferenciasVarios.Cargar(PreferenciasVarios.RutaPorDefecto);
        var problema = string.Join("\n", new[] { problemaPerfiles, problemaVarios }.OfType<string>());
        // La primera vez se parte de lo último elegido en «Exportar a Archicad».
        var (una, _) = Preferencias.Cargar(Preferencias.RutaPorDefecto);
        varios ??= new PreferenciasVarios { Perfil = una.Perfil, Origen = una.Origen, Carpeta = una.Carpeta, PorIfc = una.PorIfc };

        var modelo = new VariosModelo(r => ExportadorVarios.LeerFicha(r, ui.Application.VersionNumber), perfiles, varios,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "BIM Bridge"));

        using var exportador = new ExportadorVarios(ui, ListaBlanca.Cargar(instalacion.CarpetaConfig));
        var ventana = new VentanaVarios(modelo, exportador.Exportar, exportador.Dispose,
            () => modelo.PreferenciasActuales().Guardar(PreferenciasVarios.RutaPorDefecto),
            // Archicad pudo abrirse mientras tanto: al pulsar solo importa que esté instalada la parte de Archicad.
            paquete => ExportarCommand.MotivoSinArchicad(instalacion, archicadVivo: true) is { } motivo
                ? $"⚠ No se puede: {motivo}." : ExportarCommand.AbrirEnArchicad(instalacion, paquete));
        new WindowInteropHelper(ventana).Owner = ui.MainWindowHandle;
        if (problema.Length > 0) TaskDialog.Show("BIM Bridge · Exportar varios archivos", problema);
        ventana.ShowDialog();
        return Result.Succeeded;
    }
}

/// <summary>El botón funciona también sin ningún proyecto abierto.</summary>
public sealed class SiempreDisponible : IExternalCommandAvailability
{
    public bool IsCommandAvailable(UIApplication applicationData, CategorySet selectedCategories) => true;
}
