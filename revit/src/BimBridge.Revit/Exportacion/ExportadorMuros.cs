using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 5: muros con su línea de ubicación, normal exterior, altura real y nivel. Los apilados salen con
/// sus miembros (uno por miembro); los muros cortina, con el cuerpo de sus paneles y montantes.
/// </summary>
public static class ExportadorMuros
{
    public sealed record Resultado(
        IReadOnlyList<MuroExportado> Muros, IReadOnlyDictionary<string, MallaExportada> Geometrias,
        IReadOnlyList<OmitidoExportado> Omitidos);

    /// <param name="avance">Se llama tras cada muro con (hechos, total). Puede lanzar OperationCanceledException.</param>
    public static Resultado Leer(Document doc, MarcoOrigen marco, Action<int, int>? avance = null)
    {
        var muros = new List<MuroExportado>();
        var geometrias = new Dictionary<string, MallaExportada>();
        var omitidos = new List<OmitidoExportado>();
        var todos = new FilteredElementCollector(doc).OfClass(typeof(Wall)).Cast<Wall>()
            .Where(m => !m.IsStackedWallMember)
            .ToList();
        var hechos = 0;
        foreach (var muro in todos)
        {
            try
            {
                if (muro.IsStackedWall)
                {
                    var padre = Muro(doc, muro, marco, "Stacked", null);
                    muros.Add(padre);
                    foreach (var id in muro.GetStackedWallMemberIds())
                    {
                        if (doc.GetElement(id) is Wall miembro)
                        {
                            muros.Add(Miembro(doc, miembro, muro, padre, marco));
                        }
                    }
                }
                else if (muro.WallType.Kind == WallKind.Curtain)
                {
                    var clave = "muro-" + muro.UniqueId;
                    var cuerpo = Cuerpo(muro, marco);
                    if (cuerpo is null)
                    {
                        omitidos.Add(new OmitidoExportado(muro.UniqueId, "OST_Walls", "Muro cortina sin cuerpo que exportar."));
                    }
                    else
                    {
                        geometrias[clave] = cuerpo;
                        muros.Add(Muro(doc, muro, marco, "Curtain", null) with { Ruta = "G", ClaveGeometria = clave });
                    }
                }
                else
                {
                    muros.Add(Muro(doc, muro, marco, "Basic", null));
                }
            }
            catch (Exception ex) when (ex is MuroNoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(muro.UniqueId, "OST_Walls", ex.Message));
            }
            avance?.Invoke(++hechos, todos.Count);
        }
        return new Resultado(muros, geometrias, omitidos);
    }

    private sealed class MuroNoTrasladable(string motivo) : Exception(motivo);

    private static MuroExportado Muro(Document doc, Wall muro, MarcoOrigen marco, string clase, string? padre)
    {
        if (doc.GetElement(muro.LevelId) is not Level nivel)
        {
            throw new MuroNoTrasladable("El muro no tiene nivel base.");
        }
        if (muro.Location is not LocationCurve ubicacion)
        {
            throw new MuroNoTrasladable("El muro no tiene línea de ubicación.");
        }
        var curva = Curva(ubicacion.Curve, marco);
        var normal = muro.Orientation;
        var orientacion = Plano(marco.Vector(new Punto3(normal.X, normal.Y, normal.Z)));
        orientacion = curva.EsArco ? GeometriaMuros.OrientacionArco(curva, orientacion) : GeometriaMuros.Unitario(orientacion);

        var desfaseBase = Metros(muro, BuiltInParameter.WALL_BASE_OFFSET);
        var superior = muro.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE)?.AsElementId() is { } idSuperior
            ? doc.GetElement(idSuperior) as Level
            : null;
        var desfaseSuperior = superior is null ? 0.0 : Metros(muro, BuiltInParameter.WALL_TOP_OFFSET);
        var unido = muro.get_Parameter(BuiltInParameter.WALL_TOP_IS_ATTACHED)?.AsInteger() == 1;
        var caja = muro.get_BoundingBox(null);
        var (altura, fuente) = GeometriaMuros.Altura(
            Cota(nivel, marco), desfaseBase, superior is null ? null : Cota(superior, marco), desfaseSuperior,
            Metros(muro, BuiltInParameter.WALL_USER_HEIGHT_PARAM), unido,
            caja is null ? null : marco.Cota(Unidades.Metros(caja.Max.Z)));

        var linea = muro.get_Parameter(BuiltInParameter.WALL_KEY_REF_PARAM)?.AsInteger() ?? 0;
        return new MuroExportado
        {
            UniqueId = muro.UniqueId,
            ElementId = muro.Id.Value,
            Clase = clase,
            PadreApiladoUniqueId = padre,
            TipoUniqueId = muro.WallType.UniqueId,
            Familia = muro.WallType.FamilyName,
            NombreTipo = muro.WallType.Name,
            NivelUniqueId = nivel.UniqueId,
            Curva = curva,
            LineaUbicacion = GeometriaMuros.LineaUbicacion(linea),
            // Un muro cortina puede tener ancho 0 en Revit; el contrato pide un ancho positivo y no se usa para él.
            Ancho = Math.Max(Unidades.Metros(muro.Width), 0.001),
            Orientacion = orientacion,
            Volteado = muro.Flipped,
            DesfaseBase = desfaseBase,
            Altura = altura,
            NivelSuperiorUniqueId = fuente == "topConstraint" ? superior?.UniqueId : null,
            DesfaseSuperior = fuente == "topConstraint" ? desfaseSuperior : 0.0,
            FuenteAltura = fuente,
            Estructural = muro.get_Parameter(BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT)?.AsInteger() == 1,
            Marca = muro.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = muro.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    /// <summary>Miembro de un muro apilado: su base y su altura salen de su propia geometría.</summary>
    private static MuroExportado Miembro(Document doc, Wall miembro, Wall muroPadre, MuroExportado padre, MarcoOrigen marco)
    {
        var nivel = (Level)doc.GetElement(muroPadre.LevelId);
        var caja = miembro.get_BoundingBox(null)
                   ?? throw new MuroNoTrasladable("Un miembro del muro apilado no tiene geometría.");
        var abajo = marco.Cota(Unidades.Metros(caja.Min.Z)) - Cota(nivel, marco);
        var alto = Unidades.Metros(caja.Max.Z - caja.Min.Z);
        var muro = miembro.Location is LocationCurve
            ? Muro(doc, miembro, marco, "StackedMember", padre.UniqueId)
            : padre with { UniqueId = miembro.UniqueId, ElementId = miembro.Id.Value, Clase = "StackedMember",
                           PadreApiladoUniqueId = padre.UniqueId, TipoUniqueId = miembro.WallType.UniqueId,
                           Familia = miembro.WallType.FamilyName, NombreTipo = miembro.WallType.Name,
                           Ancho = Unidades.Metros(miembro.Width) };
        return muro with
        {
            NivelUniqueId = padre.NivelUniqueId, DesfaseBase = abajo, Altura = alto, FuenteAltura = "unconnected",
            NivelSuperiorUniqueId = null, DesfaseSuperior = 0.0,
        };
    }

    private static Curva2 Curva(Curve curva, MarcoOrigen marco)
    {
        Punto2 P(XYZ p) => Plano(marco.Punto(Unidades.Metros(p)));
        return curva switch
        {
            Line l => new Curva2(P(l.GetEndPoint(0)), P(l.GetEndPoint(1))),
            Arc a when Math.Abs(a.Normal.Z) > 0.999 => GeometriaMuros.Arco(
                P(a.Center), Unidades.Metros(a.Radius), P(a.GetEndPoint(0)), P(a.GetEndPoint(1)), a.Length / a.Radius, a.Normal.Z),
            Arc => throw new MuroNoTrasladable("Muro curvo sobre un arco inclinado."),
            _ => throw new MuroNoTrasladable($"Su línea de ubicación es una curva {curva.GetType().Name}: solo se trasladan rectas y arcos."),
        };
    }

    /// <summary>Paneles y montantes del muro cortina, triangulados, en coordenadas del modelo.</summary>
    private static MallaExportada? Cuerpo(Wall muro, MarcoOrigen marco)
    {
        var doc = muro.Document;
        var partes = new List<Element>();
        if (muro.CurtainGrid is { } rejilla)
        {
            partes.AddRange(rejilla.GetPanelIds().Concat(rejilla.GetMullionIds()).Select(doc.GetElement).OfType<Element>());
        }
        if (partes.Count == 0) partes.Add(muro);
        return Mallas.De(partes, marco);
    }

    private static Punto2 Plano(Punto3 p) => new(p.X, p.Y);

    private static double Cota(Level nivel, MarcoOrigen marco) => marco.Cota(Unidades.Metros(nivel.ProjectElevation));

    private static double Metros(Element e, BuiltInParameter p) => Unidades.Metros(e.get_Parameter(p)?.AsDouble() ?? 0.0);
}
