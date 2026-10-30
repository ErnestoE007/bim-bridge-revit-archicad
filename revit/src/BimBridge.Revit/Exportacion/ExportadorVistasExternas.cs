using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 17: las vistas que no se traducen enteras viajan además como archivo en external/ del paquete: las 3D como
/// PDF y las que tienen cotas como DWG (con las cotas). Tapir no coloca archivos externos: el informe de Archicad
/// dice dónde está cada uno para colocarlo a mano.
/// </summary>
public static class ExportadorVistasExternas
{
    /// <summary>Exporta los archivos en &lt;carpeta&gt;/external y devuelve las vistas con su ArchivoExterno puesto.</summary>
    public static (IReadOnlyList<VistaExportada> Vistas, IReadOnlyList<string> Avisos) Exportar(
        Document doc, IReadOnlyList<VistaExportada> vistas, string carpeta)
    {
        var avisos = new List<string>();
        var usados = new HashSet<string>();
        var destino = Path.Combine(carpeta, PaqueteVistas.CarpetaExternos);
        var salida = new List<VistaExportada>(vistas.Count);
        foreach (var v in vistas)
        {
            if (v.FormatoExterno is not { } formato || doc.GetElement(v.UniqueId) is not View vista)
            {
                salida.Add(v);
                continue;
            }
            var nombre = PaqueteVistas.NombreExterno(v, usados);
            try
            {
                Directory.CreateDirectory(destino);
                var ok = formato == "pdf"
                    ? doc.Export(destino, [vista.Id], new PDFExportOptions { FileName = nombre, Combine = true })
                    : doc.Export(destino, nombre, [vista.Id], new DWGExportOptions());
                var archivo = $"{nombre}.{formato}";
                if (ok && File.Exists(Path.Combine(destino, archivo)))
                {
                    salida.Add(v with { ArchivoExterno = $"{PaqueteVistas.CarpetaExternos}/{archivo}" });
                    continue;
                }
                avisos.Add($"La vista «{v.Nombre}» no se pudo exportar como {formato.ToUpperInvariant()}.");
            }
            catch (Exception ex) when (ex is Autodesk.Revit.Exceptions.ApplicationException or IOException or UnauthorizedAccessException)
            {
                avisos.Add($"La vista «{v.Nombre}» no se pudo exportar como {formato.ToUpperInvariant()}: {ex.Message}");
            }
            salida.Add(v);
        }
        return (salida, avisos);
    }
}
