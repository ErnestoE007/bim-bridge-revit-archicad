using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 13: lee los parámetros de la lista blanca (config/parameters_whitelist.json) de cada elemento del paquete,
/// primero en el ejemplar y, si no está y la lista lo permite, en su tipo. Longitudes, áreas, volúmenes y ángulos
/// van en m, m², m³ y rad; Sí/No como verdadero o falso; las listas (p. ej. Función) y las referencias (fase,
/// nivel) como el texto que muestra Revit.
/// </summary>
public static class ExportadorParametros
{
    public static ParametrosExportados Leer(Document doc, IEnumerable<(string UniqueId, string Categoria)> elementos, ListaBlanca lista)
    {
        var valores = new Dictionary<string, IReadOnlyDictionary<string, object?>>();
        var definiciones = new Dictionary<string, DefinicionParametro>();
        foreach (var (uid, categoria) in elementos)
        {
            if (doc.GetElement(uid) is not { } e) continue;
            var tipo = lista.IncluirTipo ? doc.GetElement(e.GetTypeId()) : null;
            var propios = new Dictionary<string, object?>();
            foreach (var nombre in lista.Nombres(categoria))
            {
                var (p, esEjemplar) = e.LookupParameter(nombre) is { } pe ? (pe, true)
                    : tipo?.LookupParameter(nombre) is { } pt ? (pt, false) : (null, false);
                if (p is null) continue;
                var (valor, unidad) = Valor(p);
                propios[nombre] = valor;
                definiciones.TryAdd(nombre, Definicion(nombre, p, unidad, esEjemplar));
            }
            if (propios.Count > 0) valores[uid] = propios;
        }
        return new ParametrosExportados(valores, definiciones.Values.OrderBy(d => d.Nombre, StringComparer.Ordinal).ToList());
    }

    private static DefinicionParametro Definicion(string nombre, Parameter p, string unidad, bool esEjemplar)
    {
        string? builtIn = p.Definition is InternalDefinition { BuiltInParameter: var bip } && bip != BuiltInParameter.INVALID
            ? bip.ToString() : null;
        return new DefinicionParametro(nombre, p.Definition.GetDataType().TypeId, p.StorageType.ToString(), unidad,
            esEjemplar, builtIn, p.IsShared ? p.GUID.ToString() : null);
    }

    private static (object? Valor, string Unidad) Valor(Parameter p)
    {
        if (!p.HasValue) return (null, Unidad(p.Definition.GetDataType()));
        var spec = p.Definition.GetDataType();
        switch (p.StorageType)
        {
            case StorageType.Double:
            {
                var unidad = Unidad(spec);
                var destino = unidad switch
                {
                    "m" => UnitTypeId.Meters,
                    "m2" => UnitTypeId.SquareMeters,
                    "m3" => UnitTypeId.CubicMeters,
                    "rad" => UnitTypeId.Radians,
                    _ => null,
                };
                if (destino is not null) return (UnitUtils.ConvertFromInternalUnits(p.AsDouble(), destino), unidad);
                return UnitUtils.IsMeasurableSpec(spec) ? (p.AsValueString(), "") : (p.AsDouble(), "");
            }
            case StorageType.Integer:
                if (spec == SpecTypeId.Boolean.YesNo) return (p.AsInteger() != 0, "");
                if (spec == SpecTypeId.Int.Integer) return (p.AsInteger(), "");
                return (p.AsValueString() ?? p.AsInteger().ToString(), "");
            case StorageType.String:
                return (string.IsNullOrEmpty(p.AsString()) ? null : p.AsString(), "");
            case StorageType.ElementId:
                return (string.IsNullOrEmpty(p.AsValueString()) ? null : p.AsValueString(), "");
            default:
                return (null, "");
        }
    }

    private static string Unidad(ForgeTypeId spec)
    {
        if (spec == SpecTypeId.Length) return "m";
        if (spec == SpecTypeId.Area) return "m2";
        if (spec == SpecTypeId.Volume) return "m3";
        if (spec == SpecTypeId.Angle) return "rad";
        return "";
    }
}
