using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Armaduras de acero: el eje de cada varilla, con sus ganchos y dobleces, en su posición real (también las movidas a
/// mano dentro de un juego). Las posiciones se calculan como en el exportador IFC de Autodesk (RebarExporter).
/// </summary>
public static class ExportadorArmaduras
{
    public sealed record Resultado(IReadOnlyList<ArmaduraExportada> Armaduras, IReadOnlyList<OmitidoExportado> Omitidos);

    public static Resultado Leer(Document doc, MarcoOrigen marco, Action<int, int>? avance = null)
    {
        var armaduras = new List<ArmaduraExportada>();
        var omitidos = new List<OmitidoExportado>();
        var elementos = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rebar).WhereElementIsNotElementType().ToElements();
        var hechos = 0;
        foreach (var e in elementos)
        {
            try
            {
                armaduras.Add(Armadura(doc, e, marco));
            }
            catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException or Autodesk.Revit.Exceptions.ApplicationException)
            {
                omitidos.Add(new OmitidoExportado(e.UniqueId, Core.Armaduras.Categoria, ex.Message));
            }
            avance?.Invoke(++hechos, elementos.Count);
        }
        return new Resultado(armaduras, omitidos);
    }

    private static ArmaduraExportada Armadura(Document doc, Element e, MarcoOrigen marco)
    {
        var (ejes, diametro, largo) = e switch
        {
            Rebar r => (Ejes(r), Diametro(doc, r.GetTypeId()), r.TotalLength),
            RebarInSystem s => (Ejes(s), Diametro(doc, s.GetTypeId()), s.TotalLength),
            RebarContainer c => DeContenedor(doc, c),
            _ => throw new ExportadorLosas.NoTrasladable("No es una varilla que se pueda leer."),
        };
        var varillas = Core.Armaduras.Agrupar(ejes.Select(eje =>
            Core.Armaduras.Limpiar(eje.SelectMany(Puntos).Select(p => marco.Punto(Unidades.Metros(p))))));
        if (varillas.Count == 0) throw new ExportadorLosas.NoTrasladable("No tiene varillas que exportar.");
        var anfitrion = doc.GetElement(e switch
        {
            Rebar r => r.GetHostId(),
            RebarInSystem s => s.GetHostId(),
            RebarContainer c => c.GetHostId(),
            _ => ElementId.InvalidElementId,
        });
        return new ArmaduraExportada
        {
            UniqueId = e.UniqueId,
            ElementId = e.Id.Value,
            NombreTipo = (doc.GetElement(e.GetTypeId()) as ElementType)?.Name,
            Forma = Texto(e.get_Parameter(BuiltInParameter.REBAR_SHAPE)?.AsValueString()),
            EsEstribo = e.get_Parameter(BuiltInParameter.REBAR_ELEM_HOOK_STYLE)?.AsInteger() == (int)RebarStyle.StirrupTie,
            Diametro = Unidades.Metros(diametro),
            Varillas = varillas,
            LargoTotal = Unidades.Metros(largo),
            ElementoArmado = anfitrion?.UniqueId,
            NombreElementoArmado = Nombre(anfitrion),
            Marca = Texto(e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString()),
            Comentarios = Texto(e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString()),
        };
    }

    private static string? Texto(string? s) => string.IsNullOrWhiteSpace(s) ? null : s;

    private static string? Nombre(Element? e)
    {
        if (e is null) return null;
        var marca = Texto(e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString());
        return $"{e.Category?.Name} {e.Name}".Trim() + (marca is null ? "" : $" · {marca}");
    }

    private static double Diametro(Document doc, ElementId tipo) =>
        doc.GetElement(tipo) is RebarBarType { BarNominalDiameter: > 0 } t ? t.BarNominalDiameter
            : throw new ExportadorLosas.NoTrasladable("Su tipo no tiene diámetro.");

    // --- ejes, en unidades y coordenadas de Revit ------------------------------------------------------

    private static IEnumerable<IEnumerable<Curve>> Ejes(Rebar r)
    {
        var fijas = r.CanHaveVaryingLengthBars ? null : Curvas(r, 0);
        var accesor = r.IsRebarFreeForm() ? null : r.GetShapeDrivenAccessor();
        for (var i = 0; i < r.NumberOfBarPositions; i++)
        {
            if (!r.DoesBarExistAtPosition(i)) continue;
            var t = r.GetMovedBarTransform(i);
            if (accesor is not null) t = t.Multiply(accesor.GetBarPositionTransform(i));
            yield return (fijas ?? Curvas(r, i)).Select(c => c.CreateTransformed(t)).ToList();
        }
    }

    private static IList<Curve> Curvas(Rebar r, int posicion) =>
        r.GetCenterlineCurves(true, false, false, MultiplanarOption.IncludeAllMultiplanarCurves, posicion);

    private static IEnumerable<IEnumerable<Curve>> Ejes(RebarInSystem s)
    {
        var curvas = s.GetCenterlineCurves(true, false, false);
        for (var i = 0; i < s.NumberOfBarPositions; i++)
        {
            if (!s.DoesBarExistAtPosition(i)) continue;
            var t = s.GetMovedBarTransform(i).Multiply(s.GetBarPositionTransform(i));
            yield return curvas.Select(c => c.CreateTransformed(t)).ToList();
        }
    }

    private static (IEnumerable<IEnumerable<Curve>> Ejes, double Diametro, double Largo) DeContenedor(Document doc, RebarContainer c)
    {
        var ejes = new List<IEnumerable<Curve>>();
        var (largo, diametros) = (0.0, new List<double>());
        for (var n = 0; n < c.ItemsCount; n++)
        {
            var item = c.GetItem(n);
            var curvas = item.GetCenterlineCurves(true, false, false);
            diametros.Add(Diametro(doc, item.BarTypeId));
            largo += item.TotalLength;
            for (var i = 0; i < item.NumberOfBarPositions; i++)
                if (item.DoesBarExistAtPosition(i))
                    ejes.Add(curvas.Select(x => x.CreateTransformed(item.GetBarPositionTransform(i))).ToList());
        }
        if (diametros.Count == 0) throw new ExportadorLosas.NoTrasladable("El contenedor de varillas está vacío.");
        if (diametros.Max() - diametros.Min() > 1e-6)
            throw new ExportadorLosas.NoTrasladable("Es un contenedor con varillas de varios diámetros: sepáralo en Revit para que viaje.");
        return (ejes, diametros[0], largo);
    }

    /// <summary>Rectas por sus extremos, dobleces en tramos de 22,5° como mucho y el resto (hélices) como lo tesela Revit.</summary>
    private static IEnumerable<XYZ> Puntos(Curve c)
    {
        switch (c)
        {
            case Line:
                return [c.GetEndPoint(0), c.GetEndPoint(1)];
            case Arc { IsBound: true }:
                var n = Core.Armaduras.Tramos(c.GetEndParameter(1) - c.GetEndParameter(0));
                return Enumerable.Range(0, n + 1).Select(i => c.Evaluate((double)i / n, true)).ToList();
            default:
                return c.Tessellate();
        }
    }
}
