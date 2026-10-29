using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 16: las tablas de planificación del documento para schedules/*.json. La definición (campos, filtros, orden y
/// totales) va para rehacer los datos en Archicad; las celdas, tal como las formatea Revit, con anchos de columna y
/// altos de fila en metros de papel, para la copia 2D en su plano.
/// </summary>
public static class ExportadorTablas
{
    public static IReadOnlyList<TablaExportada> Leer(Document doc) =>
        new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>()
            .Where(t => !t.IsTemplate && !t.IsTitleblockRevisionSchedule && !t.IsInternalKeynoteSchedule && t.Definition is not null)
            .OrderBy(t => t.Name, StringComparer.CurrentCulture)
            .Select(t => Leer(doc, t))
            .ToList();

    private static TablaExportada Leer(Document doc, ViewSchedule t)
    {
        var def = t.Definition;
        var campos = def.GetFieldOrder().Select(def.GetField).ToList();
        var nombres = campos.ToDictionary(c => c.FieldId.IntegerValue, c => c.GetName());
        string Nombre(ScheduleFieldId id) => nombres.TryGetValue(id.IntegerValue, out var n) ? n : def.GetField(id).GetName();

        var datos = t.GetTableData();
        var (cabecera, altosCabecera, _) = Seccion(t, datos, SectionType.Header);
        var (cuerpo, altosCuerpo, anchos) = Seccion(t, datos, SectionType.Body);
        if (anchos.Count == 0) (_, _, anchos) = Seccion(t, datos, SectionType.Header);

        return new TablaExportada
        {
            UniqueId = t.UniqueId,
            Nombre = t.Name,
            Categoria = def.CategoryId is { } cat && cat != ElementId.InvalidElementId && Enum.IsDefined((BuiltInCategory)cat.Value)
                ? ((BuiltInCategory)cat.Value).ToString() : null,
            Desglosada = def.IsItemized,
            Campos = campos.Select(c => new CampoTabla(
                c.GetName(), c.ColumnHeading ?? c.GetName(),
                c.ParameterId is { } pid && pid != ElementId.InvalidElementId ? Parametro(doc, pid) : null,
                c.ParameterId is { } bip && bip.Value < -1 && Enum.IsDefined((BuiltInParameter)bip.Value)
                    ? ((BuiltInParameter)bip.Value).ToString() : null,
                c.IsCalculatedField, null, c.IsHidden, Totales(c.DisplayType))).ToList(),
            Filtros = def.GetFilters().Select(f => Filtro(f, Nombre)).OfType<FiltroTabla>().ToList(),
            Orden = def.GetSortGroupFields().Select(o => new OrdenTabla(Nombre(o.FieldId),
                o.SortOrder == ScheduleSortOrder.Descending ? "Descending" : "Ascending", o.ShowHeader, o.ShowFooter)).ToList(),
            TotalGeneral = def.ShowGrandTotal,
            Cabecera = cabecera,
            Cuerpo = cuerpo,
            AnchosColumna = anchos,
            AltosCabecera = altosCabecera,
            AltosCuerpo = altosCuerpo,
        };
    }

    private static (List<IReadOnlyList<string>> Filas, List<double> Altos, List<double> Anchos) Seccion(
        ViewSchedule t, TableData datos, SectionType tipo)
    {
        var filas = new List<IReadOnlyList<string>>();
        var altos = new List<double>();
        var anchos = new List<double>();
        var s = datos.GetSectionData(tipo);
        if (s is null || s.HideSection) return (filas, altos, anchos);
        for (var col = s.FirstColumnNumber; col < s.FirstColumnNumber + s.NumberOfColumns; col++)
            anchos.Add(Unidades.Metros(s.GetColumnWidth(col)));
        for (var fila = s.FirstRowNumber; fila < s.FirstRowNumber + s.NumberOfRows; fila++)
        {
            var celdas = new List<string>();
            for (var col = s.FirstColumnNumber; col < s.FirstColumnNumber + s.NumberOfColumns; col++)
                celdas.Add(t.GetCellText(tipo, fila, col) ?? "");
            filas.Add(celdas);
            altos.Add(Unidades.Metros(s.GetRowHeight(fila)));
        }
        return (filas, altos, anchos);
    }

    private static string? Parametro(Document doc, ElementId id)
    {
        if (id.Value < 0)
        {
            try { return LabelUtils.GetLabelFor((BuiltInParameter)id.Value); }
            catch (Exception ex) when (ex is ArgumentException or Autodesk.Revit.Exceptions.InvalidOperationException) { return null; }
        }
        return (doc.GetElement(id) as ParameterElement)?.Name;
    }

    private static string Totales(ScheduleFieldDisplayType tipo) => tipo switch
    {
        ScheduleFieldDisplayType.Totals => "total",
        ScheduleFieldDisplayType.MinMax => "minAndMax",
        ScheduleFieldDisplayType.Max => "max",
        ScheduleFieldDisplayType.Min => "min",
        _ => "none",
    };

    private static readonly HashSet<string> Operadores =
    [
        "Equal", "NotEqual", "GreaterThan", "GreaterThanOrEqual", "LessThan", "LessThanOrEqual", "Contains", "NotContains",
        "BeginsWith", "NotBeginsWith", "EndsWith", "NotEndsWith", "HasParameter", "HasValue", "HasNoValue",
    ];

    private static FiltroTabla? Filtro(ScheduleFilter f, Func<ScheduleFieldId, string> nombre)
    {
        var operador = f.FilterType.ToString();
        if (!Operadores.Contains(operador)) return null;
        object? valor = f.IsStringValue ? f.GetStringValue()
            : f.IsDoubleValue ? f.GetDoubleValue()
            : f.IsIntegerValue ? f.GetIntegerValue()
            : null;
        return new FiltroTabla(nombre(f.FieldId), operador, valor);
    }
}
