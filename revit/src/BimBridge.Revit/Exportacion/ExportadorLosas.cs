using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 7: suelos, cielos rasos y cubiertas. Suelos y cielos rasos salen con el contorno de su boceto (arcos
/// incluidos), la cota de su cara de referencia y el espesor; si tienen pendiente o puntos editados viajan con
/// su cuerpo (Forma). Las cubiertas por perímetro salen con cada borde (pendiente, alero y desfase); si Archicad
/// no puede hacerlas nativas, y las de extrusión siempre, viajan con su cuerpo. Todas llevan su caja 3D para
/// comprobar en Archicad.
/// </summary>
public static class ExportadorLosas
{
    public sealed record Resultado(
        IReadOnlyList<LosaExportada> Suelos, IReadOnlyList<LosaExportada> Techos, IReadOnlyList<CubiertaExportada> Cubiertas,
        IReadOnlyDictionary<string, MallaExportada> Geometrias, IReadOnlyList<OmitidoExportado> Omitidos);

    /// <param name="categorias">OST_Floors, OST_Ceilings y OST_Roofs, las que el usuario marcó.</param>
    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias, Action<int, int>? avance = null)
    {
        var suelos = new List<LosaExportada>();
        var techos = new List<LosaExportada>();
        var cubiertas = new List<CubiertaExportada>();
        var geometrias = new Dictionary<string, MallaExportada>();
        var omitidos = new List<OmitidoExportado>();

        var elementos = new List<(Element Elemento, string Categoria)>();
        if (categorias.Contains("OST_Floors"))
        {
            elementos.AddRange(new FilteredElementCollector(doc).OfClass(typeof(Floor)).Cast<Floor>()
                .Where(f => f.Category?.BuiltInCategory == BuiltInCategory.OST_Floors)
                .Select(f => ((Element)f, "OST_Floors")));
        }
        if (categorias.Contains("OST_Ceilings"))
        {
            elementos.AddRange(new FilteredElementCollector(doc).OfClass(typeof(Ceiling)).Select(c => (c, "OST_Ceilings")));
        }
        if (categorias.Contains("OST_Roofs"))
        {
            elementos.AddRange(new FilteredElementCollector(doc).OfClass(typeof(RoofBase)).Select(r => (r, "OST_Roofs")));
        }

        var hechos = 0;
        foreach (var (e, categoria) in elementos)
        {
            try
            {
                var malla = Mallas.De([e], marco);
                var clave = categoria == "OST_Roofs" ? "cubierta-" + e.UniqueId : "losa-" + e.UniqueId;
                if (e is RoofBase cubierta)
                {
                    var c = Cubierta(doc, cubierta, marco) with { Caja = GeometriaLosas.Caja(malla) };
                    if (c.Ruta == "G")
                    {
                        if (malla is null) throw new NoTrasladable("Cubierta sin cuerpo que exportar.");
                        geometrias[clave] = malla;
                        c = c with { ClaveGeometria = clave };
                    }
                    cubiertas.Add(c);
                }
                else
                {
                    var l = Losa(doc, (HostObject)e, categoria, marco) with { Caja = GeometriaLosas.Caja(malla) };
                    if (l.FormaEditada)
                    {
                        if (malla is null) throw new NoTrasladable("Losa con pendiente sin cuerpo que exportar.");
                        geometrias[clave] = malla;
                        l = l with { Ruta = "G", ClaveGeometria = clave };
                    }
                    (categoria == "OST_Floors" ? suelos : techos).Add(l);
                }
            }
            catch (Exception ex) when (ex is NoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(e.UniqueId, categoria, ex.Message));
            }
            avance?.Invoke(++hechos, elementos.Count);
        }
        return new Resultado(suelos, techos, cubiertas, geometrias, omitidos);
    }

    internal sealed class NoTrasladable(string motivo) : Exception(motivo);

    internal static LosaExportada Losa(Document doc, HostObject e, string categoria, MarcoOrigen marco)
    {
        var esSuelo = categoria == "OST_Floors";
        if (doc.GetElement(e.LevelId) is not Level nivel) throw new NoTrasladable("No tiene nivel.");
        var idBoceto = e switch { Floor f => f.SketchId, Ceiling c => c.SketchId, _ => ElementId.InvalidElementId };
        if (doc.GetElement(idBoceto) is not Sketch boceto) throw new NoTrasladable("No tiene boceto.");

        var (horizontal, pendiente) = CaraReferencia(e, esSuelo);
        var bucles = new List<BucleExportado>();
        foreach (CurveArray arreglo in boceto.Profile)
        {
            var curvas = arreglo.Cast<Curve>().Select(c => Curva(c, marco)).ToList();
            try
            {
                bucles.Add(GeometriaLosas.Bucle(curvas));
            }
            catch (ArgumentException) when (!horizontal)
            {
                // En una losa con flecha de pendiente, lo que no cierra es la flecha: viaja con su cuerpo.
            }
        }
        if (bucles.Count == 0) throw new NoTrasladable("Su boceto no tiene ningún contorno cerrado.");

        var tipo = doc.GetElement(e.GetTypeId()) as HostObjAttributes;
        var espesor = Metros(e, esSuelo ? BuiltInParameter.FLOOR_ATTR_THICKNESS_PARAM : BuiltInParameter.CEILING_THICKNESS);
        if (espesor <= 0 && tipo?.GetCompoundStructure() is { } estructura) espesor = Unidades.Metros(estructura.GetWidth());
        if (espesor <= 0) throw new NoTrasladable("No tiene espesor.");
        var area = e.get_Parameter(BuiltInParameter.HOST_AREA_COMPUTED)?.AsDouble();

        return new LosaExportada
        {
            UniqueId = e.UniqueId,
            ElementId = e.Id.Value,
            Categoria = categoria,
            TipoUniqueId = tipo?.UniqueId ?? throw new NoTrasladable("No tiene tipo."),
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = nivel.UniqueId,
            Contorno = GeometriaLosas.Contorno(bucles),
            Desfase = Metros(e, esSuelo ? BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM : BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM),
            CaraReferencia = esSuelo ? "top" : "bottom",
            Espesor = espesor,
            FormaEditada = !horizontal,
            Pendiente = pendiente,
            Estructural = esSuelo && e.get_Parameter(BuiltInParameter.FLOOR_PARAM_IS_STRUCTURAL)?.AsInteger() == 1,
            Area = area is { } a ? UnitUtils.ConvertFromInternalUnits(a, UnitTypeId.SquareMeters) : null,
            Marca = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    /// <summary>¿La cara de referencia (arriba en suelos, abajo en cielos rasos) es plana y horizontal? Si es un plano
    /// inclinado, su pendiente.</summary>
    private static (bool Horizontal, double? Pendiente) CaraReferencia(HostObject e, bool arriba)
    {
        var referencias = arriba ? HostObjectUtils.GetTopFaces(e) : HostObjectUtils.GetBottomFaces(e);
        var caras = referencias.Select(r => e.GetGeometryObjectFromReference(r)).ToList();
        if (caras.Count == 0) return (true, null);
        if (caras.All(c => c is PlanarFace p && Math.Abs(p.FaceNormal.Z) > 0.99999)) return (true, null);
        if (caras.Count == 1 && caras[0] is PlanarFace plana) return (false, Math.Acos(Math.Min(1.0, Math.Abs(plana.FaceNormal.Z))));
        return (false, null);
    }

    private static CubiertaExportada Cubierta(Document doc, RoofBase cubierta, MarcoOrigen marco)
    {
        var idNivel = cubierta.LevelId;
        if (idNivel == ElementId.InvalidElementId)
        {
            idNivel = cubierta.get_Parameter(BuiltInParameter.ROOF_CONSTRAINT_LEVEL_PARAM)?.AsElementId() ?? idNivel;
        }
        if (doc.GetElement(idNivel) is not Level nivel) throw new NoTrasladable("No tiene nivel.");
        var tipo = cubierta.RoofType ?? throw new NoTrasladable("No tiene tipo.");
        var espesor = Metros(cubierta, BuiltInParameter.ROOF_ATTR_THICKNESS_PARAM);
        if (espesor <= 0 && tipo.GetCompoundStructure() is { } estructura) espesor = Unidades.Metros(estructura.GetWidth());
        if (espesor <= 0) throw new NoTrasladable("No tiene espesor.");

        var c = new CubiertaExportada
        {
            UniqueId = cubierta.UniqueId,
            ElementId = cubierta.Id.Value,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = nivel.UniqueId,
            Clase = cubierta is FootPrintRoof ? "footprint" : "extrusion",
            DesfaseBase = Metros(cubierta, cubierta is FootPrintRoof ? BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM : BuiltInParameter.ROOF_CONSTRAINT_OFFSET_PARAM),
            Espesor = espesor,
            Ruta = "G",
            Marca = cubierta.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = cubierta.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
        if (cubierta is not FootPrintRoof huella) return c;

        // Bucles de la huella: el mayor es el perímetro (sus bordes), el resto son huecos.
        var bucles = new List<(BucleExportado Bucle, List<BordeCubierta> Bordes)>();
        foreach (ModelCurveArray arreglo in huella.GetProfiles())
        {
            var bordes = new List<BordeCubierta>();
            foreach (ModelCurve mc in arreglo)
            {
                var define = huella.get_DefinesSlope(mc);
                // Revit guarda la pendiente como subida/recorrido.
                double? pendiente = define ? Math.Atan(huella.get_SlopeAngle(mc)) : null;
                bordes.Add(new BordeCubierta(Curva(mc.GeometryCurve, marco), define, pendiente,
                    Unidades.Metros(Seguro(() => huella.get_Overhang(mc))), Unidades.Metros(Seguro(() => huella.get_Offset(mc)))));
            }
            bucles.Add((GeometriaLosas.Bucle(bordes.Select(b => b.Curva).ToList()), bordes));
        }
        if (bucles.Count == 0) throw new NoTrasladable("La huella de la cubierta está vacía.");
        var exterior = bucles.OrderByDescending(b => Math.Abs(GeometriaLosas.AreaFirmada(b.Bucle))).First();
        var huecos = bucles.Where(b => b != exterior).Select(b => b.Bucle).ToList();
        return c with
        {
            Bordes = exterior.Bordes,
            Huecos = huecos,
            Ruta = GeometriaLosas.RutaCubierta(exterior.Bordes),
        };
    }

    /// <summary>Alero y desfase solo existen en algunos bordes: si Revit no los da, valen 0.</summary>
    private static double Seguro(Func<double> leer)
    {
        try
        {
            return leer();
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException)
        {
            return 0.0;
        }
    }

    internal static Curva2 Curva(Curve curva, MarcoOrigen marco)
    {
        Punto2 P(XYZ p)
        {
            var q = marco.Punto(Unidades.Metros(p));
            return new Punto2(q.X, q.Y);
        }
        return curva switch
        {
            Line l => new Curva2(P(l.GetEndPoint(0)), P(l.GetEndPoint(1))),
            Arc a when Math.Abs(a.Normal.Z) > 0.999 => GeometriaMuros.Arco(
                P(a.Center), Unidades.Metros(a.Radius), P(a.GetEndPoint(0)), P(a.GetEndPoint(1)), a.Length / a.Radius, a.Normal.Z),
            _ => throw new NoTrasladable($"Su contorno tiene una curva {curva.GetType().Name}: solo se trasladan rectas y arcos."),
        };
    }

    private static double Metros(Element e, BuiltInParameter p) => Unidades.Metros(e.get_Parameter(p)?.AsDouble() ?? 0.0);
}
