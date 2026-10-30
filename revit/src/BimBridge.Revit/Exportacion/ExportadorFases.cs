using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase de creación, fase de derribo y estado de reforma (respecto a la última fase) de cada elemento exportado que
/// tenga fases. Van como propiedades del grupo Revit; en Archicad se seleccionan por ellas para darles su estado.
/// </summary>
public static class ExportadorFases
{
    public static IReadOnlyList<string> Nombres(Document doc) => doc.Phases.Cast<Phase>().Select(f => f.Name).ToList();

    public static ParametrosExportados Leer(Document doc, IEnumerable<string> uniqueIds)
    {
        var fases = doc.Phases.Cast<Phase>().ToList();
        if (fases.Count == 0) return ParametrosExportados.Vacio;
        var nombres = fases.Select(f => f.Name).ToList();
        var indice = fases.Select((f, i) => (f.Id, i)).ToDictionary(x => x.Id, x => x.i);
        var valores = new Dictionary<string, IReadOnlyDictionary<string, object?>>();
        var conDerribo = false;
        foreach (var uid in uniqueIds)
        {
            if (doc.GetElement(uid) is not { } e || !e.HasPhases()) continue;
            if (!indice.TryGetValue(e.CreatedPhaseId, out var creada)) continue;
            int? derribada = indice.TryGetValue(e.DemolishedPhaseId, out var d) ? d : null;
            conDerribo |= derribada is not null;
            valores[uid] = Fases.Valores(nombres, creada, derribada);
        }
        return valores.Count == 0 ? ParametrosExportados.Vacio
            : new ParametrosExportados(valores, Fases.Definiciones(conDerribo));
    }
}
