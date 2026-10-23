using Autodesk.Revit.DB;

namespace BimBridge.Revit.CasoPatron;

/// <summary>
/// Estado compartido entre los pasos del constructor: el documento, lo que ya se creó
/// (niveles, tipos, muros) y el registro de lo hecho, lo omitido y lo que queda a mano.
/// </summary>
internal sealed class Contexto
{
    /// <summary>Prefijo del campo Comentarios que marca cada elemento creado por el constructor.</summary>
    internal const string Marca = "CasoPatron:";

    internal Contexto(Document doc) => Doc = doc;

    internal Document Doc { get; }
    internal Dictionary<string, Level> Niveles { get; } = new();
    internal Dictionary<string, ElementId> Tipos { get; } = new();
    internal Dictionary<string, Element> Elementos { get; } = new();
    internal List<string> Hecho { get; } = new();
    internal List<string> Avisos { get; } = new();
    internal List<string> Errores { get; } = new();

    internal Level Nivel(string nombre) =>
        Niveles.TryGetValue(nombre, out var n) ? n : throw new PasoImposible($"falta el nivel \"{nombre}\"");

    internal ElementId Tipo(string clave) =>
        Tipos.TryGetValue(clave, out var t) ? t : throw new PasoImposible($"falta el tipo \"{clave}\"");

    internal T Elemento<T>(string clave) where T : Element =>
        Elementos.TryGetValue(clave, out var e) && e is T t ? t : throw new PasoImposible($"falta el elemento \"{clave}\"");

    /// <summary>
    /// Busca un elemento creado en una ejecución anterior por su marca en Comentarios y, si está,
    /// lo deja disponible para los pasos siguientes como si se acabara de crear.
    /// </summary>
    internal Element? Existente(string clave)
    {
        var buscado = Marca + clave;
        var e = new FilteredElementCollector(Doc).WhereElementIsNotElementType()
            .FirstOrDefault(x => x.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString() == buscado);
        if (e is not null)
        {
            Elementos[clave] = e;
        }
        return e;
    }

    /// <summary>Guarda el elemento con su clave y lo marca para que una segunda ejecución no lo duplique.</summary>
    internal T Registrar<T>(string clave, T elemento) where T : Element
    {
        elemento.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.Set(Marca + clave);
        Elementos[clave] = elemento;
        return elemento;
    }
}

/// <summary>El paso no puede ejecutarse porque falta algo que debía crear un paso anterior.</summary>
internal sealed class PasoImposible(string motivo) : Exception(motivo);

/// <summary>Medidas del Caso Patrón en metros, convertidas a las unidades internas de Revit.</summary>
internal static class U
{
    internal static double M(double metros) => UnitUtils.ConvertToInternalUnits(metros, UnitTypeId.Meters);
    internal static double Grados(double grados) => grados * Math.PI / 180.0;
    internal static XYZ P(double x, double y, double z = 0) => new(M(x), M(y), M(z));
    internal static Line L(double x0, double y0, double x1, double y1, double z = 0) => Line.CreateBound(P(x0, y0, z), P(x1, y1, z));

    internal static CurveLoop Rect(double x0, double y0, double x1, double y1, double z = 0)
    {
        var bucle = new CurveLoop();
        bucle.Append(L(x0, y0, x1, y0, z));
        bucle.Append(L(x1, y0, x1, y1, z));
        bucle.Append(L(x1, y1, x0, y1, z));
        bucle.Append(L(x0, y1, x0, y0, z));
        return bucle;
    }

    internal static CurveArray Arreglo(IEnumerable<Curve> curvas)
    {
        var arreglo = new CurveArray();
        foreach (var c in curvas)
        {
            arreglo.Append(c);
        }
        return arreglo;
    }
}
