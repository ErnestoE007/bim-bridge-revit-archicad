using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Exportacion;

namespace BimBridge.Revit.Armado;

/// <summary>Columna rectangular y vertical lista para armar: centro de la sección abajo (m, coordenadas internas) y giro.</summary>
public sealed record ColumnaParaArmar(FamilyInstance Elemento, Punto3 Base, double Giro, ColumnaLeida Datos);

/// <summary>Lee los pilares estructurales que se pueden armar y dice por qué se dejan fuera los demás.</summary>
public static class LectorColumnas
{
    /// <summary>Comentario que marca las armaduras puestas por BIM Bridge: solo esas se sustituyen al repetir.</summary>
    public const string Marca = "BIM Bridge · armado de columna";

    public static (IReadOnlyList<ColumnaParaArmar> Columnas, IReadOnlyList<string> Omitidas) Leer(Document doc, ICollection<ElementId> seleccion)
    {
        var filtro = new ElementCategoryFilter(BuiltInCategory.OST_StructuralColumns);
        var todas = new FilteredElementCollector(doc).WherePasses(filtro).OfClass(typeof(FamilyInstance)).Cast<FamilyInstance>().ToList();
        var elegidas = todas.Where(c => seleccion.Contains(c.Id)).ToList();
        if (elegidas.Count == 0) elegidas = todas;

        var columnas = new List<ColumnaParaArmar>();
        var motivos = new List<string>();
        foreach (var fi in elegidas)
        {
            var (columna, motivo) = Leer(doc, fi);
            if (columna is not null) columnas.Add(columna);
            else motivos.Add(motivo!);
        }
        return (columnas, [.. motivos.GroupBy(m => m).Select(g => $"{g.Count()} columna(s) sin armar: {g.Key}")]);
    }

    public static bool EsNuestra(Rebar r) => r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString()?.StartsWith(Marca, StringComparison.Ordinal) == true;

    private static (ColumnaParaArmar?, string?) Leer(Document doc, FamilyInstance fi)
    {
        if (fi.IsSlantedColumn) return (null, "están inclinadas.");
        var anfitrion = RebarHostData.GetRebarHostData(fi);
        if (anfitrion is null || !anfitrion.IsValidHost()) return (null, "Revit no les admite armadura (su material no es hormigón).");
        ColumnaExportada c;
        try
        {
            c = ExportadorEstructura.Columna(doc, fi, "OST_StructuralColumns", MarcoOrigen.Identidad, []);
        }
        catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
        {
            return (null, ex.Message);
        }
        if (c.Ruta == "G" || c.Caja is null || c.Seccion.Forma != "rectangular") return (null, "su sección no es rectangular.");
        // El cuerpo manda sobre los niveles: es donde tiene que quedar metido el acero.
        var (z0, z1) = (c.Caja.Min.Z, c.Caja.Max.Z);
        var propia = anfitrion.GetRebarsInHost().Any(r => !EsNuestra(r)) || anfitrion.GetRebarContainersInHost().Count > 0;
        var largo = (z1 - z0) * 1000;
        var nuestras = anfitrion.GetRebarsInHost().Where(EsNuestra).ToList();
        var textos = nuestras.Select(r => r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).AsString()).Distinct().ToList();
        var guardado = textos.Count == 1 ? TextoArmado.Leer(textos[0]) : null;
        var cambiada = nuestras.Count > 0 && (guardado is null || !CalculoArmado.Coincide(
            new SeccionColumna(c.Seccion.Ancho * 1000, c.Seccion.Fondo * 1000, largo), guardado.Value.Armado,
            [.. nuestras.Select(r => (Milimetros(((RebarBarType)doc.GetElement(r.GetTypeId())).BarNominalDiameter), r.NumberOfBarPositions))]));
        var datos = new ColumnaLeida(fi.Id.Value, $"{c.Familia}: {c.NombreTipo}",
            c.Seccion.Ancho * 1000, c.Seccion.Fondo * 1000, largo, propia, guardado?.Armado, guardado?.Reglas, cambiada);
        return (new ColumnaParaArmar(fi, c.Ubicacion with { Z = z0 }, c.Giro, datos), null);
    }

    /// <summary>Diámetros (mm) de los tipos de varilla del proyecto; los comerciales si trae menos de cuatro útiles.</summary>
    public static IReadOnlyList<double> Diametros(Document doc)
    {
        var propios = new FilteredElementCollector(doc).OfClass(typeof(RebarBarType)).Cast<RebarBarType>()
            .Select(t => Math.Round(Milimetros(t.BarNominalDiameter), 1)).Where(d => d is >= 9.4 and <= 36).Distinct().Order().ToList();
        return propios.Count >= 4 ? propios : CalculoArmado.DiametrosComerciales;
    }

    internal static double Milimetros(double interno) => UnitUtils.ConvertFromInternalUnits(interno, UnitTypeId.Millimeters);
    internal static double Interno(double mm) => UnitUtils.ConvertToInternalUnits(mm, UnitTypeId.Millimeters);
}
