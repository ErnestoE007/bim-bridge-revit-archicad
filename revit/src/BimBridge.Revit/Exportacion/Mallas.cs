using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>Cuerpos de Revit triangulados, para los elementos que viajan como Forma (ruta G).</summary>
public static class Mallas
{
    /// <summary>Sólidos de los elementos, triangulados, en coordenadas del modelo. Null si no hay cuerpo.</summary>
    public static MallaExportada? De(IEnumerable<Element> partes, MarcoOrigen marco)
    {
        var vertices = new List<Punto3>();
        var caras = new List<int[]>();
        var cerrada = true;
        var opciones = new Options { DetailLevel = ViewDetailLevel.Fine };
        foreach (var solido in partes.SelectMany(p => Solidos(p.get_Geometry(opciones))))
        {
            TriangulatedSolidOrShell malla;
            try
            {
                malla = SolidUtils.TessellateSolidOrShell(solido, new SolidOrShellTessellationControls());
            }
            catch (Autodesk.Revit.Exceptions.InvalidOperationException)
            {
                // Un sólido que Revit no sabe triangular se deja fuera; el resto del cuerpo sigue.
                cerrada = false;
                continue;
            }
            for (var i = 0; i < malla.ShellComponentCount; i++)
            {
                var componente = malla.GetShellComponent(i);
                cerrada &= componente.IsClosed;
                var inicio = vertices.Count;
                for (var v = 0; v < componente.VertexCount; v++)
                {
                    vertices.Add(marco.Punto(Unidades.Metros(componente.GetVertex(v))));
                }
                for (var t = 0; t < componente.TriangleCount; t++)
                {
                    var tri = componente.GetTriangle(t);
                    caras.Add([inicio + tri.VertexIndex0, inicio + tri.VertexIndex1, inicio + tri.VertexIndex2]);
                }
            }
        }
        return vertices.Count >= 4 && caras.Count >= 4 ? new MallaExportada(vertices, caras, cerrada) : null;
    }

    public static IEnumerable<Solid> Solidos(GeometryElement? geometria)
    {
        if (geometria is null) yield break;
        foreach (var objeto in geometria)
        {
            if (objeto is Solid s && s.Faces.Size > 0 && s.Volume > 0)
            {
                yield return s;
            }
            else if (objeto is GeometryInstance instancia)
            {
                foreach (var interior in Solidos(instancia.GetInstanceGeometry()))
                {
                    yield return interior;
                }
            }
        }
    }
}
