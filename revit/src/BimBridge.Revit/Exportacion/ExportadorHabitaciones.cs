using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 10: habitaciones → zonas. El contorno sale de los límites de la habitación por la cara de acabado (como mide
/// Revit su área por defecto), con los huecos que deje un pilar exento. Las que no están colocadas o no están cerradas
/// (área 0) no se exportan.
/// </summary>
public static class ExportadorHabitaciones
{
    public sealed record Resultado(IReadOnlyList<HabitacionExportada> Habitaciones, IReadOnlyList<OmitidoExportado> Omitidos);

    public static Resultado Leer(Document doc, MarcoOrigen marco, Action<int, int>? avance = null)
    {
        var habitaciones = new List<HabitacionExportada>();
        var omitidos = new List<OmitidoExportado>();
        var opciones = new SpatialElementBoundaryOptions { SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish };
        var todas = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType()
            .OfType<Room>().ToList();
        var hechos = 0;
        foreach (var h in todas)
        {
            try
            {
                if (h.Location is null) throw new ExportadorLosas.NoTrasladable("No está colocada.");
                if (h.Area <= 0) throw new ExportadorLosas.NoTrasladable("No está cerrada (área 0) o está repetida.");
                habitaciones.Add(Habitacion(doc, h, opciones, marco));
            }
            catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(h.UniqueId, "OST_Rooms", ex.Message));
            }
            avance?.Invoke(++hechos, todas.Count);
        }
        return new Resultado(habitaciones, omitidos);
    }

    private static HabitacionExportada Habitacion(Document doc, Room h, SpatialElementBoundaryOptions opciones, MarcoOrigen marco)
    {
        var nivel = h.Level ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel.");
        var bucles = h.GetBoundarySegments(opciones)
            .Select(segmentos => GeometriaLosas.Bucle(segmentos.Select(s => ExportadorLosas.Curva(s.GetCurve(), marco)).ToList()))
            .ToList();
        if (bucles.Count == 0) throw new ExportadorLosas.NoTrasladable("No tiene contorno.");
        var punto = (h.Location as LocationPoint)?.Point;
        var volumen = h.Volume > 0 ? UnitUtils.ConvertFromInternalUnits(h.Volume, UnitTypeId.CubicMeters) : (double?)null;
        return new HabitacionExportada
        {
            UniqueId = h.UniqueId,
            ElementId = h.Id.Value,
            NivelUniqueId = nivel.UniqueId,
            Nombre = h.get_Parameter(BuiltInParameter.ROOM_NAME)?.AsString() ?? "",
            Numero = h.Number ?? "",
            Departamento = h.get_Parameter(BuiltInParameter.ROOM_DEPARTMENT)?.AsString(),
            Ocupacion = h.get_Parameter(BuiltInParameter.ROOM_OCCUPANCY)?.AsString(),
            Limite = "Finish",
            Contorno = GeometriaLosas.Contorno(bucles),
            Area = UnitUtils.ConvertFromInternalUnits(h.Area, UnitTypeId.SquareMeters),
            Perimetro = Unidades.Metros(h.Perimeter),
            Volumen = volumen,
            DesfaseBase = Unidades.Metros(h.BaseOffset),
            LimiteSuperiorUniqueId = h.UpperLimit?.UniqueId,
            DesfaseLimite = Unidades.Metros(h.LimitOffset),
            AlturaSinLimite = Unidades.Metros(h.UnboundedHeight),
            PuntoEtiqueta = punto is null ? null : Plano(punto, marco),
            Comentarios = h.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static Punto2 Plano(XYZ p, MarcoOrigen marco)
    {
        var q = marco.Punto(Unidades.Metros(p));
        return new Punto2(q.X, q.Y);
    }
}
