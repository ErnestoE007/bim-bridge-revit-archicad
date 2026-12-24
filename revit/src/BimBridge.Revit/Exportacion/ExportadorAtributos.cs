using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 3: tipos con capas (muros, suelos, cubiertas, techos), los materiales que usan y el
/// número de ejemplares por categoría, del que salen las capas de Archicad.
/// </summary>
public static class ExportadorAtributos
{
    /// <summary>Categorías que se cuentan para crear sus capas en Archicad.</summary>
    private static readonly BuiltInCategory[] CategoriasContadas =
    [
        BuiltInCategory.OST_Walls, BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows,
        BuiltInCategory.OST_Floors, BuiltInCategory.OST_Ceilings, BuiltInCategory.OST_Roofs,
        BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_StructuralFraming,
        BuiltInCategory.OST_StructuralFoundation, BuiltInCategory.OST_Stairs, BuiltInCategory.OST_StairsRailing,
        BuiltInCategory.OST_Rooms, BuiltInCategory.OST_Toposolid, BuiltInCategory.OST_Furniture,
        BuiltInCategory.OST_PlumbingFixtures, BuiltInCategory.OST_GenericModel,
        BuiltInCategory.OST_LightingFixtures, BuiltInCategory.OST_LightingDevices, BuiltInCategory.OST_ElectricalFixtures,
        BuiltInCategory.OST_ElectricalEquipment, BuiltInCategory.OST_CommunicationDevices, BuiltInCategory.OST_DataDevices,
        BuiltInCategory.OST_FireAlarmDevices, BuiltInCategory.OST_SecurityDevices, BuiltInCategory.OST_TelephoneDevices,
        BuiltInCategory.OST_NurseCallDevices, BuiltInCategory.OST_Sprinklers, BuiltInCategory.OST_PlumbingEquipment,
        BuiltInCategory.OST_SpecialityEquipment, BuiltInCategory.OST_Casework, BuiltInCategory.OST_Entourage, BuiltInCategory.OST_Planting,
        BuiltInCategory.OST_SWallRectOpening, BuiltInCategory.OST_ShaftOpening, BuiltInCategory.OST_FloorOpening,
    ];

    public sealed record Resultado(
        IReadOnlyList<TipoExportado> Tipos, IReadOnlyList<MaterialExportado> Materiales, IReadOnlyDictionary<string, int> Conteos);

    /// <param name="categorias">Solo los tipos y conteos de estas categorías (OST_…). Null: todas.</param>
    /// <param name="avance">Se llama tras cada tipo con (hechos, total). Puede lanzar OperationCanceledException para cancelar.</param>
    public static Resultado Leer(Document doc, IReadOnlySet<string>? categorias = null, Action<int, int>? avance = null)
    {
        var usados = TiposUsados(doc)
            .Where(t => categorias is null || categorias.Contains(t.Categoria))
            .ToList();
        var tipos = new List<TipoExportado>();
        foreach (var (t, categoria) in usados)
        {
            tipos.Add(Tipo(t, categoria));
            avance?.Invoke(tipos.Count, usados.Count);
        }
        tipos = tipos.OrderBy(t => t.Categoria).ThenBy(t => t.Nombre).ToList();
        var materialesUsados = tipos.SelectMany(t => t.Capas).Select(c => c.MaterialUniqueId).OfType<string>().ToHashSet();
        // Pilares, vigas y cimentaciones no tienen capas: llevan su material estructural.
        materialesUsados.UnionWith(Estructurales(doc)
            .Where(e => categorias is null || categorias.Contains(e.Category?.BuiltInCategory.ToString() ?? ""))
            .Select(e => MaterialEstructural(doc, e)).OfType<string>());
        var rutasTexturas = new Dictionary<string, string>();
        var materiales = materialesUsados
            .Select(uid => doc.GetElement(uid) as Material)
            .OfType<Material>()
            .OrderBy(m => m.Name, StringComparer.Ordinal)
            .Select(m => Material(doc, m, rutasTexturas))
            .OrderBy(m => m.Nombre, StringComparer.Ordinal)
            .ToList();

        var conteos = new Dictionary<string, int>();
        foreach (var categoria in CategoriasContadas)
        {
            if (categorias is not null && !categorias.Contains(categoria.ToString())) continue;
            var n = new FilteredElementCollector(doc).OfCategory(categoria).WhereElementIsNotElementType().GetElementCount();
            if (n > 0)
            {
                conteos[categoria.ToString()] = n;
            }
        }
        return new Resultado(tipos, materiales, conteos);
    }

    /// <summary>
    /// Tipos de muro, suelo, cubierta, techo, escalera y barandilla que tienen al menos un ejemplar, con la categoría de sus ejemplares.
    /// La del ejemplar manda: la categoría del propio tipo no siempre es la misma (los cielos rasos se quedaban
    /// fuera del paquete en Revit 2026, 17-oct-2026).
    /// </summary>
    private static IEnumerable<(ElementType Tipo, string Categoria)> TiposUsados(Document doc)
    {
        var clases = new[]
        {
            typeof(Wall), typeof(Floor), typeof(RoofBase), typeof(Ceiling), typeof(WallFoundation),
            typeof(Autodesk.Revit.DB.Architecture.Stairs), typeof(Autodesk.Revit.DB.Architecture.Railing),
        };
        // Los miembros de un muro apilado también viajan como muros: sus tipos tienen que estar en el paquete.
        var miembros = new FilteredElementCollector(doc).OfClass(typeof(Wall)).Cast<Wall>()
            .Where(m => m.IsStackedWall)
            .SelectMany(m => m.GetStackedWallMemberIds())
            .Select(id => doc.GetElement(id)?.GetTypeId() ?? ElementId.InvalidElementId);
        // Los tipos de muro apilado son de OST_StackedWalls en Revit, pero viajan como muros.
        var muro = BuiltInCategory.OST_Walls.ToString();
        return clases
            .SelectMany(c => new FilteredElementCollector(doc).OfClass(c).WhereElementIsNotElementType())
            .Select(e => (Id: e.GetTypeId(), Categoria: e is Wall ? muro : e.Category?.BuiltInCategory.ToString() ?? "OST_GenericModel"))
            .Concat(miembros.Select(id => (Id: id, Categoria: muro)))
            .Concat(Estructurales(doc).OfType<FamilyInstance>()
                .Select(e => (Id: e.GetTypeId(), Categoria: e.Category?.BuiltInCategory.ToString() ?? "OST_GenericModel")))
            .Where(x => x.Id != ElementId.InvalidElementId)
            .DistinctBy(x => x.Id)
            .Select(x => (Tipo: doc.GetElement(x.Id) as ElementType, x.Categoria))
            .Where(x => x.Tipo is not null)
            .Select(x => (x.Tipo!, x.Categoria));
    }

    private static readonly BuiltInCategory[] CategoriasEstructura =
    [
        BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralFraming,
        BuiltInCategory.OST_StructuralFoundation,
    ];

    /// <summary>Pilares, vigas y cimentaciones (ejemplares).</summary>
    private static IEnumerable<Element> Estructurales(Document doc) =>
        new FilteredElementCollector(doc).WherePasses(new ElementMulticategoryFilter(CategoriasEstructura))
            .WhereElementIsNotElementType().Where(e => e is FamilyInstance or WallFoundation or Floor);

    private static string? MaterialEstructural(Document doc, Element e)
    {
        var id = e.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)?.AsElementId();
        if (id is null || id == ElementId.InvalidElementId)
            id = doc.GetElement(e.GetTypeId())?.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)?.AsElementId();
        return id is null || id == ElementId.InvalidElementId ? null : doc.GetElement(id)?.UniqueId;
    }

    private static TipoExportado Tipo(ElementType tipo, string categoria)
    {
        var clase = tipo is WallType muro
            ? muro.Kind switch { WallKind.Curtain => "Curtain", WallKind.Stacked => "Stacked", _ => "Basic" }
            : "System";
        var estructura = (tipo as HostObjAttributes)?.GetCompoundStructure();
        var capas = new List<CapaExportada>();
        double? ancho = null;
        if (estructura is not null)
        {
            ancho = Unidades.Metros(estructura.GetWidth());
            var primeraNucleo = estructura.GetFirstCoreLayerIndex();
            var ultimaNucleo = estructura.GetLastCoreLayerIndex();
            var lista = estructura.GetLayers();
            for (var i = 0; i < lista.Count; i++)
            {
                var capa = lista[i];
                var material = capa.MaterialId == ElementId.InvalidElementId ? null : tipo.Document.GetElement(capa.MaterialId)?.UniqueId;
                capas.Add(new CapaExportada(Funcion(capa.Function), material, Unidades.Metros(capa.Width),
                    i >= primeraNucleo && i <= ultimaNucleo));
            }
        }
        return new TipoExportado(tipo.UniqueId, categoria,
            tipo.FamilyName, tipo.Name, clase, ancho, capas);
    }

    private static string Funcion(MaterialFunctionAssignment funcion) => funcion switch
    {
        MaterialFunctionAssignment.Structure => "Structure",
        MaterialFunctionAssignment.Insulation => "Insulation",
        MaterialFunctionAssignment.Finish1 => "Finish1",
        MaterialFunctionAssignment.Finish2 => "Finish2",
        MaterialFunctionAssignment.Membrane => "Membrane",
        MaterialFunctionAssignment.StructuralDeck => "StructuralDeck",
        // Substrate y "sin función" van como sustrato: capa normal, ni núcleo ni acabado.
        _ => "Substrate",
    };

    private static MaterialExportado Material(Document doc, Material m, IDictionary<string, string> rutasTexturas)
    {
        var color = m.Color;
        var (r, g, b) = color.IsValid ? (color.Red / 255.0, color.Green / 255.0, color.Blue / 255.0) : (0.8, 0.8, 0.8);
        var (textura, nombreTextura, mapaGenerado) = ExportadorApariencia.Textura(doc, m, rutasTexturas);
        return new MaterialExportado(m.UniqueId, m.Name, m.MaterialClass, r, g, b,
            m.Transparency / 100.0, Math.Min(m.Shininess / 128.0, 1.0),
            Patron(doc, m.SurfaceForegroundPatternId), Patron(doc, m.CutForegroundPatternId),
            ExportadorApariencia.Trama(doc, m.SurfaceForegroundPatternId), ExportadorApariencia.Trama(doc, m.CutForegroundPatternId),
            textura, nombreTextura, mapaGenerado);
    }

    private static string? Patron(Document doc, ElementId id) =>
        id == ElementId.InvalidElementId ? null : (doc.GetElement(id) as FillPatternElement)?.Name;
}
