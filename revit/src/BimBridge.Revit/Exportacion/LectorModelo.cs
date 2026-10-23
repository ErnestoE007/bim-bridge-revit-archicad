using Autodesk.Revit.DB;
using BimBridge.Core.Interfaz;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 4: lo que el asistente necesita antes de exportar. Cuenta los elementos de cada casilla del
/// catálogo y lista los tipos y familias en uso para las tablas de mapeo.
/// </summary>
public static class LectorModelo
{
    public sealed record Resultado(
        IReadOnlyDictionary<string, int> Conteos,
        IReadOnlyList<TipoEnUso> Tipos,
        IReadOnlyList<FamiliaEnUso> Familias,
        IReadOnlyList<(string Categoria, string Texto)> Avisos);

    public static Resultado Leer(Document doc)
    {
        var conteos = new Dictionary<string, int>();
        var tipos = new List<TipoEnUso>();
        var familias = new List<FamiliaEnUso>();

        foreach (var cat in Catalogo.Categorias)
        {
            if (!Enum.TryParse<BuiltInCategory>(cat.Clave, out var bic)) continue;
            var ejemplares = new FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType().ToElements();
            if (ejemplares.Count == 0) continue;
            conteos[cat.Clave] = ejemplares.Count;

            if (Catalogo.TipoArchicad(cat.Clave) is not null)
            {
                tipos.AddRange(ejemplares
                    .GroupBy(e => e.GetTypeId())
                    .Where(g => g.Key != ElementId.InvalidElementId)
                    .Select(g => (Tipo: doc.GetElement(g.Key) as ElementType, Cantidad: g.Count()))
                    .Where(x => x.Tipo is not null)
                    .Select(x => new TipoEnUso(cat.Clave, x.Tipo!.FamilyName, x.Tipo.Name, x.Cantidad)));
            }
            if (Catalogo.CategoriasGdl.Contains(cat.Clave))
            {
                familias.AddRange(ejemplares.OfType<FamilyInstance>()
                    .GroupBy(f => f.Symbol.Family.Name)
                    .Select(g => new FamiliaEnUso(cat.Clave, g.Key, g.Count())));
            }
        }

        var vistas = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>()
            .Count(v => !v.IsTemplate && v.ViewType is not (ViewType.DrawingSheet or ViewType.Schedule or ViewType.ProjectBrowser
                or ViewType.SystemBrowser or ViewType.Internal or ViewType.Undefined or ViewType.ColumnSchedule or ViewType.PanelSchedule));
        if (vistas > 0) conteos["VISTAS"] = vistas;
        var tablas = new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>()
            .Count(t => !t.IsTemplate && !t.IsTitleblockRevisionSchedule && !t.IsInternalKeynoteSchedule);
        if (tablas > 0) conteos["OST_Schedules"] = tablas;

        return new Resultado(conteos, tipos, familias, Avisos(doc));
    }

    /// <summary>Lo que el usuario debe saber antes de exportar, por categoría.</summary>
    private static List<(string, string)> Avisos(Document doc)
    {
        var avisos = new List<(string, string)>();
        var muros = new FilteredElementCollector(doc).OfClass(typeof(Wall)).Cast<Wall>()
            .GroupBy(m => m.WallType.Id).Select(g => (Tipo: g.First().WallType, Cantidad: g.Count()));
        foreach (var (tipo, n) in muros)
        {
            var cuantos = n == 1 ? "1 muro" : $"{n} muros";
            if (tipo.Kind == WallKind.Curtain)
                avisos.Add(("OST_Walls", $"\"{tipo.Name}\" ({cuantos}) es muro cortina: llega a Archicad como Forma con su cuerpo exacto, no como muro cortina editable."));
            else if (tipo.Kind == WallKind.Stacked)
                avisos.Add(("OST_Walls", $"\"{tipo.Name}\" ({cuantos}) es muro apilado: llega a Archicad como un muro por miembro."));
        }
        return avisos;
    }
}
