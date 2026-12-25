using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 8: pilares, vigas y cimentaciones. La sección sale del cuerpo original de la familia (sin uniones ni
/// recortes) medido en los ejes del propio elemento, no de la caja global: un pilar girado no sale deformado, y
/// rectangular o circular se decide por el área, no por el nombre. Lo que no es ni lo uno ni lo otro viaja con su
/// cuerpo (Forma). La armadura va aparte (ExportadorArmaduras): aquí solo se cuenta.
/// </summary>
public static class ExportadorEstructura
{
    public sealed record Resultado(
        IReadOnlyList<ColumnaExportada> Columnas, IReadOnlyList<VigaExportada> Vigas, IReadOnlyList<CimentacionExportada> Cimentaciones,
        IReadOnlyDictionary<string, MallaExportada> Geometrias, IReadOnlyList<OmitidoExportado> Omitidos, int Armaduras);

    /// <summary>Puntos del cuerpo (m, en el origen elegido) y su volumen (m³).</summary>
    private sealed record Cuerpo(IReadOnlyList<Punto3> Puntos, double Volumen);

    /// <param name="categorias">OST_StructuralColumns, OST_Columns, OST_StructuralFraming y OST_StructuralFoundation, las marcadas.</param>
    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias, Action<int, int>? avance = null)
    {
        var columnas = new List<ColumnaExportada>();
        var vigas = new List<VigaExportada>();
        var cimentaciones = new List<CimentacionExportada>();
        var geometrias = new Dictionary<string, MallaExportada>();
        var omitidos = new List<OmitidoExportado>();

        var elementos = new List<(Element Elemento, string Categoria)>();
        foreach (var categoria in new[] { "OST_StructuralColumns", "OST_Columns", "OST_StructuralFraming" })
        {
            if (!categorias.Contains(categoria)) continue;
            elementos.AddRange(new FilteredElementCollector(doc).OfCategory(Enum.Parse<BuiltInCategory>(categoria))
                .OfClass(typeof(FamilyInstance)).Select(e => (e, categoria)));
        }
        if (categorias.Contains("OST_StructuralFoundation"))
        {
            elementos.AddRange(new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_StructuralFoundation)
                .WhereElementIsNotElementType().Where(e => e is FamilyInstance or WallFoundation or Floor)
                .Select(e => (e, "OST_StructuralFoundation")));
        }

        var hechos = 0;
        foreach (var (e, categoria) in elementos)
        {
            try
            {
                switch (e)
                {
                    case FamilyInstance fi when categoria == "OST_StructuralFraming":
                        vigas.Add(Viga(doc, fi, marco, geometrias));
                        break;
                    case FamilyInstance fi when categoria == "OST_StructuralFoundation":
                        cimentaciones.Add(Zapata(doc, fi, marco));
                        break;
                    case FamilyInstance fi:
                        columnas.Add(Columna(doc, fi, categoria, marco, geometrias));
                        break;
                    case WallFoundation wf:
                        cimentaciones.Add(ZapataCorrida(doc, wf, marco));
                        break;
                    case Floor f:
                        cimentaciones.Add(LosaCimentacion(doc, f, marco));
                        break;
                }
            }
            catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(e.UniqueId, categoria, ex.Message));
            }
            avance?.Invoke(++hechos, elementos.Count);
        }
        var armaduras = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rebar).WhereElementIsNotElementType()
            .GetElementCount();
        return new Resultado(columnas, vigas, cimentaciones, geometrias, omitidos, armaduras);
    }

    // --- pilares -----------------------------------------------------------------------------------

    private static ColumnaExportada Columna(Document doc, FamilyInstance fi, string categoria, MarcoOrigen marco,
        Dictionary<string, MallaExportada> geometrias)
    {
        var abajo = doc.GetElement(fi.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_PARAM)?.AsElementId() ?? fi.LevelId) as Level
            ?? doc.GetElement(fi.LevelId) as Level ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel base.");
        var arriba = doc.GetElement(fi.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_PARAM)?.AsElementId() ?? ElementId.InvalidElementId) as Level;
        var desfaseBase = Metros(fi, BuiltInParameter.FAMILY_BASE_LEVEL_OFFSET_PARAM);
        var desfaseArriba = Metros(fi, BuiltInParameter.FAMILY_TOP_LEVEL_OFFSET_PARAM);
        var cotaBase = marco.Cota(Unidades.Metros(abajo.ProjectElevation)) + desfaseBase;

        var t = fi.GetTransform();
        var cuerpo = CuerpoOriginal(fi, marco);
        Curva3? inclinado = null;
        var eje = new Punto3(0, 0, 1);
        Punto3 baseEje;
        double altura;
        if (fi.IsSlantedColumn && fi.Location is LocationCurve lc)
        {
            var (p0, p1) = (marco.Punto(Unidades.Metros(lc.Curve.GetEndPoint(0))), marco.Punto(Unidades.Metros(lc.Curve.GetEndPoint(1))));
            if (p1.Z < p0.Z) (p0, p1) = (p1, p0);
            inclinado = new Curva3(p0, p1);
            baseEje = p0;
            altura = p1.Z - p0.Z;
            eje = Unitario(new Punto3(p1.X - p0.X, p1.Y - p0.Y, p1.Z - p0.Z));
        }
        else
        {
            var cotaArriba = arriba is null ? cotaBase + Metros(fi, BuiltInParameter.INSTANCE_LENGTH_PARAM)
                : marco.Cota(Unidades.Metros(arriba.ProjectElevation)) + desfaseArriba;
            var punto = fi.Location is LocationPoint lp ? marco.Punto(Unidades.Metros(lp.Point))
                : throw new ExportadorLosas.NoTrasladable("No tiene punto de inserción.");
            baseEje = punto with { Z = cotaBase };
            altura = cotaArriba - cotaBase;
        }
        if (altura <= 0.001) throw new ExportadorLosas.NoTrasladable("Su altura es nula.");

        // Ejes de la sección: el x local del ejemplar, perpendicular al eje del pilar.
        var u = Perpendicular(marco.Vector(Unidades.Metros(t.BasisX)), eje);
        var v = Cruz(eje, u);
        var (seccion, cu, cv) = Medir(cuerpo, eje, u, v);
        // El centro de la sección puede no estar en el punto de inserción de la familia.
        var du = cu - (baseEje.X * u.X + baseEje.Y * u.Y + baseEje.Z * u.Z);
        var dv = cv - (baseEje.X * v.X + baseEje.Y * v.Y + baseEje.Z * v.Z);
        var giro = Angulos.Normalizar(Math.Atan2(u.Y, u.X));
        var tipo = fi.Symbol;
        var columna = new ColumnaExportada
        {
            UniqueId = fi.UniqueId,
            ElementId = fi.Id.Value,
            Categoria = categoria,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = abajo.UniqueId,
            Ubicacion = new Punto3(baseEje.X + du * u.X + dv * v.X, baseEje.Y + du * u.Y + dv * v.Y, baseEje.Z),
            Giro = giro,
            Seccion = seccion ?? Rectangulo(cuerpo, eje, u, v),
            DesfaseBase = desfaseBase,
            Altura = altura,
            NivelSuperiorUniqueId = arriba?.UniqueId,
            DesfaseSuperior = arriba is null ? null : desfaseArriba,
            Inclinado = inclinado,
            Estructural = categoria == "OST_StructuralColumns",
            MaterialUniqueId = Material(doc, fi),
            Caja = Caja(cuerpo),
            Marca = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = fi.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
        return seccion is null ? ConCuerpo(columna, fi, marco, geometrias) : columna;
    }

    private static ColumnaExportada ConCuerpo(ColumnaExportada c, Element e, MarcoOrigen marco, Dictionary<string, MallaExportada> geometrias)
    {
        var clave = "estructura-" + e.UniqueId;
        geometrias[clave] = Mallas.De([e], marco) ?? throw new ExportadorLosas.NoTrasladable("Sección de perfil sin cuerpo que exportar.");
        return c with { Ruta = "G", ClaveGeometria = clave };
    }

    // --- vigas -------------------------------------------------------------------------------------

    private static VigaExportada Viga(Document doc, FamilyInstance fi, MarcoOrigen marco, Dictionary<string, MallaExportada> geometrias)
    {
        if (fi.Location is not LocationCurve lc) throw new ExportadorLosas.NoTrasladable("No tiene línea de ubicación.");
        var nivel = doc.GetElement(fi.get_Parameter(BuiltInParameter.INSTANCE_REFERENCE_LEVEL_PARAM)?.AsElementId() ?? fi.LevelId) as Level
            ?? doc.GetElement(fi.LevelId) as Level ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel de referencia.");
        var eje = Eje(lc.Curve, marco);
        var direccion = Unitario(new Punto3(eje.Fin.X - eje.Inicio.X, eje.Fin.Y - eje.Inicio.Y, eje.Fin.Z - eje.Inicio.Z));
        if (eje.EsArco)
        {
            // En una viga curva se mide con la tangente en el punto medio; si el área no cuadra, viaja con su cuerpo.
            direccion = Unitario(marco.Vector(Unidades.Metros(lc.Curve.ComputeDerivatives(0.5, true).BasisX)));
        }
        var arriba = Perpendicular(new Punto3(0, 0, 1), direccion);
        var lado = Cruz(direccion, arriba);
        var cuerpo = CuerpoOriginal(fi, marco);
        var (seccion, _, _) = Medir(cuerpo, direccion, lado, arriba);
        var tipo = fi.Symbol;
        var viga = new VigaExportada
        {
            UniqueId = fi.UniqueId,
            ElementId = fi.Id.Value,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = nivel.UniqueId,
            Eje = eje,
            Seccion = seccion ?? Rectangulo(cuerpo, direccion, lado, arriba),
            Giro = fi.get_Parameter(BuiltInParameter.STRUCTURAL_BEND_DIR_ANGLE)?.AsDouble() ?? 0.0,
            JustificacionZ = GeometriaEstructura.JustificacionZ(fi.get_Parameter(BuiltInParameter.Z_JUSTIFICATION)?.AsInteger() ?? 0),
            JustificacionY = GeometriaEstructura.JustificacionY(fi.get_Parameter(BuiltInParameter.Y_JUSTIFICATION)?.AsInteger() ?? 1),
            DesfaseZ = Metros(fi, BuiltInParameter.Z_OFFSET_VALUE),
            DesfaseY = Metros(fi, BuiltInParameter.Y_OFFSET_VALUE),
            MaterialUniqueId = Material(doc, fi),
            Caja = Caja(cuerpo),
            Marca = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = fi.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
        if (seccion is not null) return viga;
        var clave = "estructura-" + fi.UniqueId;
        geometrias[clave] = Mallas.De([fi], marco) ?? throw new ExportadorLosas.NoTrasladable("Sección de perfil sin cuerpo que exportar.");
        return viga with { Ruta = "G", ClaveGeometria = clave };
    }

    private static Curva3 Eje(Curve curva, MarcoOrigen marco)
    {
        Punto3 P(XYZ p) => marco.Punto(Unidades.Metros(p));
        return curva switch
        {
            Line l => new Curva3(P(l.GetEndPoint(0)), P(l.GetEndPoint(1))),
            Arc a when Math.Abs(a.Normal.Z) > 0.999 => new Curva3(P(a.GetEndPoint(0)), P(a.GetEndPoint(1)), P(a.Center),
                Unidades.Metros(a.Radius), new Punto3(0, 0, 1), Math.CopySign(a.Length / a.Radius, a.Normal.Z)),
            _ => throw new ExportadorLosas.NoTrasladable($"Su eje es una curva {curva.GetType().Name}: solo se trasladan rectas y arcos en planta."),
        };
    }

    // --- cimentaciones -----------------------------------------------------------------------------

    private static CimentacionExportada Zapata(Document doc, FamilyInstance fi, MarcoOrigen marco)
    {
        var nivel = doc.GetElement(fi.LevelId) as Level
            ?? doc.GetElement(fi.get_Parameter(BuiltInParameter.FAMILY_LEVEL_PARAM)?.AsElementId() ?? ElementId.InvalidElementId) as Level
            ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel.");
        var cuerpo = CuerpoOriginal(fi, marco);
        var vertical = new Punto3(0, 0, 1);
        var u = Perpendicular(marco.Vector(Unidades.Metros(fi.GetTransform().BasisX)), vertical);
        var v = Cruz(vertical, u);
        var (s0, s1) = Rango(cuerpo.Puntos, u);
        var (t0, t1) = Rango(cuerpo.Puntos, v);
        var (z0, z1) = Rango(cuerpo.Puntos, vertical);
        var cu = (s0 + s1) / 2;
        var cv = (t0 + t1) / 2;
        var tipo = fi.Symbol;
        return new CimentacionExportada
        {
            UniqueId = fi.UniqueId,
            ElementId = fi.Id.Value,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = nivel.UniqueId,
            Clase = "isolated",
            Espesor = z1 - z0,
            CotaSuperior = z1,
            Ubicacion = new Punto3(cu * u.X + cv * v.X, cu * u.Y + cv * v.Y, z1),
            Giro = Angulos.Normalizar(Math.Atan2(u.Y, u.X)),
            Ancho = s1 - s0,
            Largo = t1 - t0,
            MaterialUniqueId = Material(doc, fi),
            Caja = Caja(cuerpo),
            Marca = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = fi.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static CimentacionExportada ZapataCorrida(Document doc, WallFoundation wf, MarcoOrigen marco)
    {
        var muro = doc.GetElement(wf.WallId) as Wall;
        var nivel = doc.GetElement(muro?.LevelId ?? wf.LevelId) as Level ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel.");
        var opciones = new Options { DetailLevel = ViewDetailLevel.Fine };
        var solidos = Mallas.Solidos(wf.get_Geometry(opciones)).ToList();
        // La cara de abajo más grande es la huella de la zapata.
        var cara = solidos.SelectMany(s => s.Faces.OfType<PlanarFace>()).Where(f => f.FaceNormal.Z < -0.999)
            .OrderByDescending(f => f.Area).FirstOrDefault() ?? throw new ExportadorLosas.NoTrasladable("No tiene cara inferior plana.");
        var bucles = cara.GetEdgesAsCurveLoops()
            .Select(bucle => GeometriaLosas.Bucle(bucle.Select(c => ExportadorLosas.Curva(c, marco)).ToList()))
            .OrderByDescending(b => Math.Abs(GeometriaLosas.AreaFirmada(b))).ToList();
        var cuerpo = new Cuerpo(Puntos(solidos, Transform.Identity, marco), 0);
        var (z0, z1) = Rango(cuerpo.Puntos, new Punto3(0, 0, 1));
        var tipo = doc.GetElement(wf.GetTypeId()) as ElementType ?? throw new ExportadorLosas.NoTrasladable("No tiene tipo.");
        return new CimentacionExportada
        {
            UniqueId = wf.UniqueId,
            ElementId = wf.Id.Value,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = nivel.UniqueId,
            Clase = "wall",
            Espesor = z1 - z0,
            CotaSuperior = z1,
            MuroUniqueId = muro?.UniqueId,
            Contorno = bucles,
            MaterialUniqueId = Material(doc, wf),
            Caja = Caja(cuerpo),
            Marca = wf.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = wf.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static CimentacionExportada LosaCimentacion(Document doc, Floor f, MarcoOrigen marco)
    {
        var losa = ExportadorLosas.Losa(doc, f, "OST_Floors", marco);
        if (losa.FormaEditada) throw new ExportadorLosas.NoTrasladable("Losa de cimentación con pendiente: no se traslada todavía.");
        var nivel = (Level)doc.GetElement(f.LevelId);
        return new CimentacionExportada
        {
            UniqueId = f.UniqueId,
            ElementId = f.Id.Value,
            TipoUniqueId = losa.TipoUniqueId,
            Familia = losa.Familia,
            NombreTipo = losa.NombreTipo,
            NivelUniqueId = losa.NivelUniqueId,
            Clase = "slab",
            Espesor = losa.Espesor,
            CotaSuperior = marco.Cota(Unidades.Metros(nivel.ProjectElevation)) + losa.Desfase,
            Contorno = losa.Contorno,
            Caja = GeometriaLosas.Caja(Mallas.De([f], marco)),
            Marca = losa.Marca,
            Comentarios = losa.Comentarios,
        };
    }

    // --- geometría ---------------------------------------------------------------------------------

    /// <summary>Cuerpo de la familia antes de uniones y recortes, colocado en el modelo.</summary>
    private static Cuerpo CuerpoOriginal(FamilyInstance fi, MarcoOrigen marco)
    {
        var opciones = new Options { DetailLevel = ViewDetailLevel.Fine };
        var solidos = Mallas.Solidos(fi.GetOriginalGeometry(opciones)).ToList();
        if (solidos.Count == 0) throw new ExportadorLosas.NoTrasladable("La familia no tiene cuerpo 3D.");
        var volumen = UnitUtils.ConvertFromInternalUnits(solidos.Sum(s => s.Volume), UnitTypeId.CubicMeters);
        // El cuerpo original puede llegar en coordenadas de la familia o ya colocado: se queda el que cae donde el
        // cuerpo final (que está bien colocado, aunque recortado por las uniones).
        var tal = Puntos(solidos, Transform.Identity, marco);
        var colocado = Puntos(solidos, fi.GetTransform(), marco);
        var final = Puntos(Mallas.Solidos(fi.get_Geometry(opciones)), Transform.Identity, marco);
        if (final.Count == 0) return new Cuerpo(colocado, volumen);
        var referencia = Caja(new Cuerpo(final, 0));
        return new Cuerpo(Distancia(Caja(new Cuerpo(tal, 0)), referencia) < Distancia(Caja(new Cuerpo(colocado, 0)), referencia)
            ? tal : colocado, volumen);
    }

    private static double Distancia(CajaExportada a, CajaExportada b) =>
        Math.Abs(a.Min.X - b.Min.X) + Math.Abs(a.Min.Y - b.Min.Y) + Math.Abs(a.Min.Z - b.Min.Z)
        + Math.Abs(a.Max.X - b.Max.X) + Math.Abs(a.Max.Y - b.Max.Y) + Math.Abs(a.Max.Z - b.Max.Z);

    private static List<Punto3> Puntos(IEnumerable<Solid> solidos, Transform t, MarcoOrigen marco) =>
        solidos.SelectMany(s => s.Edges.Cast<Edge>()).SelectMany(e => e.Tessellate())
            .Select(p => marco.Punto(Unidades.Metros(t.OfPoint(p)))).ToList();

    /// <summary>Sección medida en los ejes (u, v) perpendiculares al eje, y la proyección de su centro sobre u y v.</summary>
    private static (SeccionExportada? Seccion, double Cu, double Cv) Medir(Cuerpo c, Punto3 eje, Punto3 u, Punto3 v)
    {
        var (l0, l1) = Rango(c.Puntos, eje);
        var (a0, a1) = Rango(c.Puntos, u);
        var (b0, b1) = Rango(c.Puntos, v);
        var largo = l1 - l0;
        var seccion = largo > 0.001 ? GeometriaEstructura.Seccion(a1 - a0, b1 - b0, c.Volumen / largo) : null;
        return (seccion, (a0 + a1) / 2, (b0 + b1) / 2);
    }

    private static SeccionExportada Rectangulo(Cuerpo c, Punto3 eje, Punto3 u, Punto3 v)
    {
        var (a0, a1) = Rango(c.Puntos, u);
        var (b0, b1) = Rango(c.Puntos, v);
        return new SeccionExportada("rectangular", a1 - a0, b1 - b0);
    }

    private static (double Min, double Max) Rango(IReadOnlyList<Punto3> puntos, Punto3 d)
    {
        var proyecciones = puntos.Select(p => p.X * d.X + p.Y * d.Y + p.Z * d.Z).ToList();
        return (proyecciones.Min(), proyecciones.Max());
    }

    private static CajaExportada Caja(Cuerpo c) => new(
        new Punto3(c.Puntos.Min(p => p.X), c.Puntos.Min(p => p.Y), c.Puntos.Min(p => p.Z)),
        new Punto3(c.Puntos.Max(p => p.X), c.Puntos.Max(p => p.Y), c.Puntos.Max(p => p.Z)));

    private static Punto3 Unitario(Punto3 p)
    {
        var n = Math.Sqrt(p.X * p.X + p.Y * p.Y + p.Z * p.Z);
        return new Punto3(p.X / n, p.Y / n, p.Z / n);
    }

    private static Punto3 Cruz(Punto3 a, Punto3 b) =>
        new(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X);

    /// <summary>La parte de <paramref name="v"/> perpendicular a <paramref name="eje"/>, unitaria.</summary>
    private static Punto3 Perpendicular(Punto3 v, Punto3 eje)
    {
        var d = v.X * eje.X + v.Y * eje.Y + v.Z * eje.Z;
        var p = new Punto3(v.X - d * eje.X, v.Y - d * eje.Y, v.Z - d * eje.Z);
        if (Math.Sqrt(p.X * p.X + p.Y * p.Y + p.Z * p.Z) < 1e-6)
            p = Math.Abs(eje.Z) < 0.9 ? Cruz(new Punto3(0, 0, 1), eje) : new Punto3(1, 0, 0);
        return Unitario(p);
    }

    private static string? Material(Document doc, Element e)
    {
        var id = e.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)?.AsElementId();
        if (id is null || id == ElementId.InvalidElementId)
            id = doc.GetElement(e.GetTypeId())?.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)?.AsElementId();
        return id is null || id == ElementId.InvalidElementId ? null : doc.GetElement(id)?.UniqueId;
    }

    private static double Metros(Element e, BuiltInParameter p) => Unidades.Metros(e.get_Parameter(p)?.AsDouble() ?? 0.0);
}
