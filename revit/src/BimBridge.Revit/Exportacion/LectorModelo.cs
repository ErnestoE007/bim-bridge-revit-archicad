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
        IReadOnlyList<(string Categoria, string Texto)> Avisos,
        IReadOnlyList<ParametroEnUso> Parametros,
        IReadOnlyDictionary<string, IReadOnlyList<string>> CamposTablas);

    /// <summary>Basta con mirar unos cuantos ejemplares (y sus tipos) para saber qué parámetros tiene una categoría.</summary>
    private const int Muestra = 30;

    public static Resultado Leer(Document doc)
    {
        var conteos = new Dictionary<string, int>();
        var tipos = new List<TipoEnUso>();
        var familias = new List<FamiliaEnUso>();
        var parametros = new List<ParametroEnUso>();

        foreach (var cat in Catalogo.Categorias)
        {
            if (!Enum.TryParse<BuiltInCategory>(cat.Clave, out var bic)) continue;
            var ejemplares = new FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType().ToElements();
            if (ejemplares.Count == 0) continue;
            conteos[cat.Clave] = ejemplares.Count;

            if (bic is not BuiltInCategory.OST_Sheets) parametros.AddRange(Parametros(doc, cat.Clave, ejemplares));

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
        var vinculos = ExportadorVinculos.Contar(doc);
        if (vinculos > 0) conteos[BimBridge.Core.Vinculos.Clave] = vinculos;

        return new Resultado(conteos, tipos, familias, Avisos(doc), parametros, CamposTablas(doc));
    }

    /// <summary>Nombres de los parámetros (de ejemplar y de tipo) de una muestra de la categoría, con cuántos de esa
    /// muestra lo tienen con valor.</summary>
    private static IEnumerable<ParametroEnUso> Parametros(Document doc, string categoria, IList<Element> ejemplares)
    {
        var cuenta = new Dictionary<string, int>(StringComparer.Ordinal);
        foreach (var e in ejemplares.Take(Muestra))
        {
            var nombres = new HashSet<string>(StringComparer.Ordinal);
            foreach (Parameter p in e.Parameters) if (p.HasValue) nombres.Add(p.Definition.Name);
            if (doc.GetElement(e.GetTypeId()) is { } tipo)
                foreach (Parameter p in tipo.Parameters) if (p.HasValue) nombres.Add(p.Definition.Name);
            foreach (var n in nombres) cuenta[n] = cuenta.GetValueOrDefault(n) + 1;
        }
        return cuenta.Select(kv => new ParametroEnUso(categoria, kv.Key, kv.Value));
    }

    /// <summary>Por categoría, los campos (de parámetro, no calculados) que muestran las tablas de planificación.</summary>
    private static IReadOnlyDictionary<string, IReadOnlyList<string>> CamposTablas(Document doc) =>
        new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>()
            .Where(t => !t.IsTemplate && t.Definition is { } d && d.CategoryId != ElementId.InvalidElementId
                        && Enum.IsDefined((BuiltInCategory)d.CategoryId.Value))
            .GroupBy(t => ((BuiltInCategory)t.Definition.CategoryId.Value).ToString())
            .ToDictionary(g => g.Key, g => (IReadOnlyList<string>)g
                .SelectMany(t => t.Definition.GetFieldOrder().Select(t.Definition.GetField))
                .Where(f => !f.IsCalculatedField && f.ParameterId != ElementId.InvalidElementId)
                .Select(f => f.GetName()).Distinct().ToList());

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
                avisos.Add(("OST_Walls", $"\"{tipo.Name}\" ({cuantos}) es muro cortina: llega a Archicad como Forma con su cuerpo exacto, no como muro cortina editable (o como objeto IFC, con sus paneles y montantes, si marcas «por IFC» en el paso 3)."));
            else if (tipo.Kind == WallKind.Stacked)
                avisos.Add(("OST_Walls", $"\"{tipo.Name}\" ({cuantos}) es muro apilado: llega a Archicad como un muro por miembro."));
        }
        return avisos;
    }
}
