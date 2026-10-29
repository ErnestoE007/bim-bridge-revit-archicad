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

    private const string Prefijo = "BIMBRIDGE:";

    /// <summary>
    /// Valores de los campos calculados por elemento. La API no da la fórmula ni qué elemento hay en cada fila, así que,
    /// dentro de la transacción que el comando deshace al acabar: se duplica la tabla, se desglosa sin agrupar, se le
    /// añade la columna Comentarios, se escribe en el Comentario de cada elemento su UniqueId y se lee fila a fila. Los
    /// valores salen en m, m², m³ o como número; el resto, como el texto de la celda.
    /// </summary>
    /// <summary>Lo que no se pudo leer en la última llamada a <see cref="Calculados(Document)"/>, para el informe.</summary>
    public static List<string> Problemas { get; } = [];

    public static ParametrosExportados Calculados(Document doc)
    {
        Problemas.Clear();
        var valores = new Dictionary<string, Dictionary<string, object?>>();
        var definiciones = new Dictionary<string, DefinicionParametro>();
        var tablas = new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>()
            .Where(t => !t.IsTemplate && !t.IsTitleblockRevisionSchedule && !t.IsInternalKeynoteSchedule && t.Definition is not null
                        && t.Definition.GetFieldOrder().Any(id => t.Definition.GetField(id).IsCalculatedField))
            .ToList();
        foreach (var original in tablas)
        {
            try
            {
                Calculados(doc, original, valores, definiciones);
            }
            catch (Autodesk.Revit.Exceptions.ApplicationException ex)
            {
                // Una tabla que no se deja duplicar o desglosar: sus calculados no llegan, el resto sí.
                Problemas.Add($"{original.Name}: {ex.Message}");
            }
        }
        return new ParametrosExportados(
            valores.ToDictionary(kv => kv.Key, kv => (IReadOnlyDictionary<string, object?>)kv.Value),
            definiciones.Values.OrderBy(d => d.Nombre, StringComparer.Ordinal).ToList());
    }

    private static void Calculados(Document doc, ViewSchedule original, Dictionary<string, Dictionary<string, object?>> valores,
        Dictionary<string, DefinicionParametro> definiciones)
    {
        if (doc.GetElement(original.Duplicate(ViewDuplicateOption.Duplicate)) is not ViewSchedule t) return;
        var def = t.Definition;
        def.IsItemized = true;
        def.ClearSortGroupFields();
        def.ShowGrandTotal = false;
        var comentarios = new ElementId(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
        var campoId = def.GetFieldOrder().FirstOrDefault(id => def.GetField(id).ParameterId.Value == comentarios.Value);
        if (campoId is null)
        {
            var disponible = def.GetSchedulableFields().FirstOrDefault(f => f.ParameterId.Value == comentarios.Value);
            if (disponible is null) return;
            campoId = def.AddField(disponible).FieldId;
        }
        def.GetField(campoId).IsHidden = false;
        var calculados = def.GetFieldOrder().Select(def.GetField).Where(f => f.IsCalculatedField && !f.IsHidden).ToList();
        foreach (var f in calculados) Formato(f);

        foreach (var e in new FilteredElementCollector(doc, t.Id).WhereElementIsNotElementType())
        {
            var p = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
            if (p is { IsReadOnly: false }) p.Set(Prefijo + e.UniqueId);
        }
        doc.Regenerate();
        t.RefreshData();

        var visibles = def.GetFieldOrder().Select(def.GetField).Where(f => !f.IsHidden).ToList();
        // ScheduleFieldId y ScheduleField son objetos nuevos en cada llamada: se comparan por su número.
        var orden = visibles.Select(f => f.FieldId.IntegerValue).ToList();
        var columna = orden.IndexOf(campoId.IntegerValue);
        var cuerpo = t.GetTableData().GetSectionData(SectionType.Body);
        var leidas = 0;
        for (var fila = cuerpo.FirstRowNumber; fila < cuerpo.FirstRowNumber + cuerpo.NumberOfRows; fila++)
        {
            var marca = t.GetCellText(SectionType.Body, fila, cuerpo.FirstColumnNumber + columna) ?? "";
            if (!marca.StartsWith(Prefijo, StringComparison.Ordinal)) continue;
            var uid = marca[Prefijo.Length..];
            leidas++;
            if (!valores.TryGetValue(uid, out var propios)) valores[uid] = propios = [];
            foreach (var f in calculados)
            {
                var texto = t.GetCellText(SectionType.Body, fila, cuerpo.FirstColumnNumber + orden.IndexOf(f.FieldId.IntegerValue)) ?? "";
                var (valor, unidad, almacenamiento) = Valor(f.GetSpecTypeId(), texto);
                propios[f.GetName()] = valor;
                definiciones.TryAdd(f.GetName(), new DefinicionParametro(f.GetName(), f.GetSpecTypeId().TypeId, almacenamiento, unidad, true));
            }
        }
        if (leidas == 0)
        {
            var muestra = cuerpo.NumberOfRows > 0 ? t.GetCellText(SectionType.Body, cuerpo.FirstRowNumber + Math.Min(2, cuerpo.NumberOfRows - 1),
                cuerpo.FirstColumnNumber + columna) : "";
            Problemas.Add($"{original.Name}: ninguna fila con su elemento (columna {columna} de {visibles.Count}, {cuerpo.NumberOfRows} filas, " +
                          $"{new FilteredElementCollector(doc, t.Id).GetElementCount()} elementos; ejemplo «{muestra}»)");
        }
    }

    private static readonly (ForgeTypeId Spec, ForgeTypeId Unidad, string Texto)[] UnidadesSi =
    [
        (SpecTypeId.Length, UnitTypeId.Meters, "m"),
        (SpecTypeId.Area, UnitTypeId.SquareMeters, "m2"),
        (SpecTypeId.Volume, UnitTypeId.CubicMeters, "m3"),
    ];

    /// <summary>Los calculados de longitud, área y volumen se leen en m, m² y m³, sin símbolo y con 6 decimales.</summary>
    private static void Formato(ScheduleField f)
    {
        var u = UnidadesSi.FirstOrDefault(x => x.Spec == f.GetSpecTypeId());
        if (u.Unidad is null) return;
        try
        {
            var opciones = new FormatOptions(u.Unidad) { UseDefault = false, Accuracy = 0.000001 };
            opciones.SetSymbolTypeId(new ForgeTypeId());
            f.SetFormatOptions(opciones);
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException)
        {
            // Si Revit no acepta el formato, se lee como lo muestre la tabla y se interpreta el número.
        }
    }

    private static (object? Valor, string Unidad, string Almacenamiento) Valor(ForgeTypeId spec, string texto)
    {
        var unidad = UnidadesSi.FirstOrDefault(x => x.Spec == spec).Texto ?? "";
        var numerico = unidad != "" || spec == SpecTypeId.Number || spec == SpecTypeId.Int.Integer;
        if (!numerico) return (string.IsNullOrWhiteSpace(texto) ? null : texto.Trim(), "", "String");
        var limpio = new string(texto.Where(ch => char.IsDigit(ch) || ch is '.' or ',' or '-').ToArray());
        if (limpio.Contains('.') && limpio.Contains(',')) limpio = limpio.Replace(",", "");
        limpio = limpio.Replace(',', '.');
        return double.TryParse(limpio, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v)
            ? (v, unidad, "Double") : (null, unidad, "Double");
    }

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
