using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Modelos de Revit vinculados (RevitLinkInstance) cargados. Cada ejemplar se exporta como paquete propio con el
/// marco del anfitrión compuesto con la transformación del vínculo, así su geometría sale ya en coordenadas del
/// anfitrión y en Archicad se coloca en el origen.
/// </summary>
public static class ExportadorVinculos
{
    public sealed record Vinculo(VinculoExportado Datos, Document Documento, MarcoOrigen Marco);

    public static (IReadOnlyList<Vinculo> Cargados, IReadOnlyList<string> Avisos) Leer(Document doc, MarcoOrigen marco)
    {
        var cargados = new List<Vinculo>();
        var avisos = new List<string>();
        var usadas = new HashSet<string>();
        foreach (var li in new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)).Cast<RevitLinkInstance>())
        {
            var vinculado = li.GetLinkDocument();
            if (vinculado is null)
            {
                avisos.Add($"El vínculo «{li.Name}» no está cargado en Revit: no se exporta.");
                continue;
            }
            var t = li.GetTotalTransform();
            if (t.HasReflection || Math.Abs(t.BasisZ.Z - 1) > 1e-6)
            {
                avisos.Add($"El vínculo «{li.Name}» está reflejado o inclinado: no se exporta.");
                continue;
            }
            var traslacion = Unidades.Metros(t.Origin);
            var giro = Math.Atan2(t.BasisX.Y, t.BasisX.X);
            var archivo = string.IsNullOrEmpty(vinculado.PathName) ? vinculado.Title + ".rvt" : Path.GetFileName(vinculado.PathName);
            var datos = new VinculoExportado(li.UniqueId, archivo, marco.Punto(traslacion),
                marco.Vector(new Punto3(Math.Cos(giro), Math.Sin(giro), 0)), Vinculos.Ruta(archivo, usadas));
            cargados.Add(new Vinculo(datos, vinculado, marco.DeVinculo(traslacion, giro)));
        }
        return (cargados, avisos);
    }

    /// <summary>Cuántos vínculos cargados tiene el documento (para el paso 1 del asistente).</summary>
    public static int Contar(Document doc) =>
        new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)).Cast<RevitLinkInstance>()
            .Count(li => li.GetLinkDocument() is not null);
}
