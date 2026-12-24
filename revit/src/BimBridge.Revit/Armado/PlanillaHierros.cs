using System.IO;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;

namespace BimBridge.Revit.Armado;

/// <summary>
/// Planilla de hierros del proyecto: una tabla con cada varilla (marca, forma, cantidad, largos y peso) y otra con el
/// resumen por diámetro. Cuenta todo el acero, también el puesto a mano. Volver a crearla pone los pesos al día.
/// </summary>
public static class PlanillaHierros
{
    public const string Detalle = "Planilla de hierros (BIM Bridge)";
    public const string Resumen = "Resumen de hierros por diámetro (BIM Bridge)";
    private const string NombrePeso = "Peso de acero (kg)";
    private static readonly Guid IdPeso = new("6d5f0a0e-3c0b-4a53-9f43-2b8a5b6c7e10");

    /// <summary>Hay que llamarla dentro de una transacción. Devuelve la tabla de detalle, las varillas contadas y los kg.</summary>
    public static (ViewSchedule Tabla, int Varillas, double Peso) Crear(Document doc)
    {
        var parametro = ParametroPeso(doc);
        var (varillas, total) = (0, 0.0);
        foreach (var e in new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rebar).WhereElementIsNotElementType()
            .Where(e => e is Rebar or RebarInSystem).ToList())
        {
            if (doc.GetElement(e.GetTypeId()) is not RebarBarType tipo) continue;
            var metros = Metros(e is Rebar b ? b.TotalLength : ((RebarInSystem)e).TotalLength);
            var peso = metros * ArmadoColumna.PesoPorMetro(LectorArmado.Milimetros(tipo.BarNominalDiameter));
            if (e.get_Parameter(IdPeso) is { IsReadOnly: false } p) p.Set(peso);
            varillas += e is Rebar r ? r.Quantity : ((RebarInSystem)e).Quantity;
            total += peso;
        }
        foreach (var v in new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Where(v => v.Name is Detalle or Resumen).ToList())
        {
            // Si ya está puesta en un plano se rehace por dentro para no perder el sitio.
            var d = ((ViewSchedule)v).Definition;
            d.ClearSortGroupFields();
            d.ClearFields();
        }
        BuiltInParameter[] medidas = [BuiltInParameter.REBAR_ELEM_QUANTITY_OF_BARS, BuiltInParameter.REBAR_ELEM_LENGTH, BuiltInParameter.REBAR_ELEM_TOTAL_LENGTH];
        var tabla = Tabla(doc, Detalle, parametro, [BuiltInParameter.ELEM_TYPE_PARAM, BuiltInParameter.REBAR_NUMBER, BuiltInParameter.REBAR_SHAPE, .. medidas], true);
        Tabla(doc, Resumen, parametro, [BuiltInParameter.ELEM_TYPE_PARAM, BuiltInParameter.REBAR_ELEM_QUANTITY_OF_BARS, BuiltInParameter.REBAR_ELEM_TOTAL_LENGTH], false);
        return (tabla, varillas, total);
    }

    private static double Metros(double interno) => UnitUtils.ConvertFromInternalUnits(interno, UnitTypeId.Meters);

    private static ViewSchedule Tabla(Document doc, string nombre, ElementId peso, IReadOnlyList<BuiltInParameter> datos, bool detalle)
    {
        var tabla = new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().FirstOrDefault(v => v.Name == nombre);
        if (tabla is null)
        {
            tabla = ViewSchedule.CreateSchedule(doc, new ElementId(BuiltInCategory.OST_Rebar));
            tabla.Name = nombre;
        }
        var d = tabla.Definition;
        var posibles = d.GetSchedulableFields();
        var titulos = new Dictionary<BuiltInParameter, string>
        {
            [BuiltInParameter.ELEM_TYPE_PARAM] = "Varilla", [BuiltInParameter.REBAR_NUMBER] = "Marca", [BuiltInParameter.REBAR_SHAPE] = "Forma",
            [BuiltInParameter.REBAR_ELEM_QUANTITY_OF_BARS] = "Cantidad", [BuiltInParameter.REBAR_ELEM_LENGTH] = "Largo de cada una",
            [BuiltInParameter.REBAR_ELEM_TOTAL_LENGTH] = "Largo total",
        };
        var campos = new Dictionary<ElementId, ScheduleField>();
        foreach (var (id, titulo) in datos.Select(p => (new ElementId(p), titulos[p])).Append((peso, NombrePeso)))
        {
            if (posibles.FirstOrDefault(p => p.ParameterId == id) is not { } posible) continue;
            var campo = d.AddField(posible);
            campo.ColumnHeading = titulo;
            campos[id] = campo;
        }
        ElementId[] sumas = [new(BuiltInParameter.REBAR_ELEM_QUANTITY_OF_BARS), new(BuiltInParameter.REBAR_ELEM_TOTAL_LENGTH), peso];
        foreach (var s in sumas) if (campos.TryGetValue(s, out var c) && c.CanTotal()) c.DisplayType = ScheduleFieldDisplayType.Totals;
        if (campos.TryGetValue(peso, out var kg)) kg.SetFormatOptions(new FormatOptions(UnitTypeId.Fixed) { UseDefault = false, Accuracy = 0.1 });
        foreach (var clave in new[] { BuiltInParameter.ELEM_TYPE_PARAM, BuiltInParameter.REBAR_NUMBER, BuiltInParameter.REBAR_SHAPE, BuiltInParameter.REBAR_ELEM_LENGTH })
        {
            if (!campos.TryGetValue(new ElementId(clave), out var c)) continue;
            // En el detalle, un subtotal por diámetro.
            var grupo = new ScheduleSortGroupField(c.FieldId) { ShowFooter = detalle && clave == BuiltInParameter.ELEM_TYPE_PARAM };
            if (grupo.ShowFooter) grupo.ShowFooterTitle = true;
            d.AddSortGroupField(grupo);
        }
        d.IsItemized = false;
        (d.ShowGrandTotal, d.ShowGrandTotalTitle) = (true, true);
        return tabla;
    }

    /// <summary>El parámetro de proyecto donde se escribe el peso de cada varilla; se crea la primera vez.</summary>
    private static ElementId ParametroPeso(Document doc)
    {
        if (SharedParameterElement.Lookup(doc, IdPeso) is { } hay) return hay.Id;
        var app = doc.Application;
        var (anterior, temporal) = (app.SharedParametersFilename, Path.GetTempFileName());
        try
        {
            app.SharedParametersFilename = temporal;
            var definicion = app.OpenSharedParameterFile().Groups.Create("BIM Bridge").Definitions.Create(
                new ExternalDefinitionCreationOptions(NombrePeso, SpecTypeId.Number) { GUID = IdPeso, Description = "Peso de la varilla o del conjunto, escrito por BIM Bridge." });
            var categorias = app.Create.NewCategorySet();
            categorias.Insert(Category.GetCategory(doc, BuiltInCategory.OST_Rebar));
            doc.ParameterBindings.Insert(definicion, app.Create.NewInstanceBinding(categorias), GroupTypeId.Structural);
        }
        finally
        {
            app.SharedParametersFilename = anterior;
            File.Delete(temporal);
        }
        doc.Regenerate();
        return SharedParameterElement.Lookup(doc, IdPeso)?.Id ?? throw new InvalidOperationException("Revit no creó el dato del peso.");
    }
}
