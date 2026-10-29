using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Opciones de diseño: cada DesignOption con el nombre de su conjunto (OPTION_SET_ID) y si es la principal, y la
/// opción de cada elemento exportado que está en una.
/// </summary>
public static class ExportadorOpciones
{
    public static OpcionesExportadas Leer(Document doc, IEnumerable<string> uniqueIds)
    {
        var opciones = new FilteredElementCollector(doc).OfClass(typeof(DesignOption)).Cast<DesignOption>()
            .Select(o => new OpcionDiseno(o.UniqueId, Conjunto(doc, o), Nombre(o), o.IsPrimary))
            .OrderBy(o => o.Conjunto, StringComparer.CurrentCulture).ThenBy(o => o.Nombre, StringComparer.CurrentCulture)
            .ToList();
        if (opciones.Count == 0) return OpcionesExportadas.Vacio;
        var porElemento = new Dictionary<string, string>();
        foreach (var uid in uniqueIds)
        {
            if (doc.GetElement(uid)?.DesignOption is { } o) porElemento[uid] = o.UniqueId;
        }
        return new OpcionesExportadas(opciones, porElemento);
    }

    private static string Conjunto(Document doc, DesignOption o) =>
        o.get_Parameter(BuiltInParameter.OPTION_SET_ID)?.AsElementId() is { } id && doc.GetElement(id) is { } conjunto
            ? conjunto.Name : "Opciones";

    /// <summary>Revit añade «(principal)» al nombre de la opción principal; se quita, que ya va en isPrimary.</summary>
    private static string Nombre(DesignOption o) =>
        System.Text.RegularExpressions.Regex.Replace(o.Name, @"\s*[(<](principal|primary)[)>]\s*$", "", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
}
