using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>Paso de unidades internas de Revit (pies, radianes) a las del contrato (metros, radianes).</summary>
public static class Unidades
{
    public static double Metros(double interno) => UnitUtils.ConvertFromInternalUnits(interno, UnitTypeId.Meters);

    public static Punto3 Metros(XYZ interno) => new(Metros(interno.X), Metros(interno.Y), Metros(interno.Z));
}
