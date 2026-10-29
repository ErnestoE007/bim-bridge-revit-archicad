using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 14: las anotaciones propias de una vista (textos, etiquetas, cotas, líneas de detalle, regiones rellenas y
/// nubes de revisión),
/// ya en el plano 2D de la vista. Lo que no se puede describir (curvas que no son rectas ni arcos, etiquetas sin
/// elemento) se deja fuera.
/// </summary>
public static class ExportadorAnotaciones
{
    public static IReadOnlyList<AnotacionExportada> Leer(Document doc, View v, ProyectorVista proyector)
    {
        var salida = new List<AnotacionExportada>();
        foreach (var e in new FilteredElementCollector(doc, v.Id).WhereElementIsNotElementType().Where(e => e.OwnerViewId == v.Id))
        {
            try
            {
                if (Leer(doc, e, proyector) is { } a) salida.Add(a);
            }
            catch (Exception ex) when (ex is ArgumentException or Autodesk.Revit.Exceptions.ApplicationException)
            {
                // Geometría que no se puede describir: no se exporta.
            }
        }
        return salida;
    }

    private static AnotacionExportada? Leer(Document doc, Element e, ProyectorVista p)
    {
        Punto2 P(XYZ x) => p.Punto(Unidades.Metros(x));
        switch (e)
        {
            case TextNote t:
                var altura = doc.GetElement(t.GetTypeId())?.get_Parameter(BuiltInParameter.TEXT_SIZE)?.AsDouble() ?? 0;
                return new TextoExportado(t.UniqueId, P(t.Coord), t.Text.TrimEnd('\r', '\n'), Unidades.Metros(altura),
                    p.Angulo(Vector(t.BaseDirection)), t.HorizontalAlignment switch
                    {
                        HorizontalTextAlignment.Center => "Center",
                        HorizontalTextAlignment.Right => "Right",
                        _ => "Left",
                    });
            case IndependentTag g when g.GetTaggedLocalElementIds().FirstOrDefault() is { } id && doc.GetElement(id) is { } etiquetado:
                return new EtiquetaExportada(g.UniqueId, P(g.TagHeadPosition), etiquetado.UniqueId, g.TagText ?? "", g.HasLeader);
            case RoomTag r when r.Room is { } habitacion:
                return new EtiquetaExportada(r.UniqueId, P(r.TagHeadPosition), habitacion.UniqueId, r.TagText ?? "", r.HasLeader);
            case Dimension d:
                return Cota(d, P);
            case DetailCurve c:
                return new LineaDetalleExportada(c.UniqueId, Curva(c.GeometryCurve, p), c.LineStyle?.Name);
            case RevisionCloud n:
                var revision = doc.GetElement(n.RevisionId) as Revision;
                var arco = RevisionSettings.GetRevisionSettings(doc).RevisionCloudSpacing;
                var curvas = n.GetSketchCurves().Select(c => Curva(c, p)).ToList();
                return curvas.Count == 0 ? null
                    : new NubeExportada(n.UniqueId, curvas, revision?.RevisionNumber, Unidades.Metros(arco));
            case FilledRegion f:
                var tipo = doc.GetElement(f.GetTypeId()) as FilledRegionType;
                var trama = tipo is null ? null : doc.GetElement(tipo.ForegroundPatternId)?.Name;
                var contorno = f.GetBoundaries().Select(bucle => GeometriaLosas.Bucle(bucle.Select(c => Curva(c, p)).ToList())).ToList();
                return contorno.Count == 0 ? null : new RegionExportada(f.UniqueId, contorno, tipo?.Name, trama);
            default:
                return null;
        }
    }

    private static CotaExportada? Cota(Dimension d, Func<XYZ, Punto2> P)
    {
        var tipo = d is SpotDimension
            ? (d.Category?.BuiltInCategory == BuiltInCategory.OST_SpotCoordinates ? "spotCoordinate" : "spotElevation")
            : d.DimensionShape switch
        {
            DimensionShape.Linear => "linear",
            DimensionShape.Radial => "radial",
            DimensionShape.Diameter => "diameter",
            DimensionShape.Angular => "angular",
            DimensionShape.ArcLength => "arcLength",
            _ => null,
        };
        if (tipo is null) return null;
        var puntos = new List<Punto2>();
        if (d.Curve is Line linea && d.NumberOfSegments == 0 && d.Value is { } valor)
        {
            // Cota de un tramo: sus dos extremos sobre la línea de cota.
            var mitad = linea.Direction * valor / 2;
            puntos.Add(P(d.Origin - mitad));
            puntos.Add(P(d.Origin + mitad));
        }
        else
        {
            foreach (DimensionSegment s in d.Segments)
            {
                puntos.Add(P(s.Origin));
            }
            if (puntos.Count < 2 && d.Origin is { } origen) puntos.Add(P(origen));
        }
        // Lo que Archicad necesita de una cota son sus puntos de enganche; con dos puntos ya se puede describir.
        return puntos.Count < 2 ? null : new CotaExportada(d.UniqueId, tipo, puntos, d.ValueString);
    }

    private static Curva2 Curva(Curve curva, ProyectorVista p) => curva switch
    {
        Line l => new Curva2(p.Punto(Unidades.Metros(l.GetEndPoint(0))), p.Punto(Unidades.Metros(l.GetEndPoint(1)))),
        Arc a => p.Arco(Unidades.Metros(a.Center), Unidades.Metros(a.Radius), Unidades.Metros(a.GetEndPoint(0)),
            Unidades.Metros(a.GetEndPoint(1)), a.Length / a.Radius, Vector(a.Normal)),
        _ => throw new ArgumentException($"Curva {curva.GetType().Name}: solo se exportan rectas y arcos."),
    };

    private static Punto3 Vector(XYZ v) => new(v.X, v.Y, v.Z);
}
