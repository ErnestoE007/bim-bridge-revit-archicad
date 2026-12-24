using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Exportacion;

namespace BimBridge.Revit.Armado;

/// <summary>
/// Elemento listo para armar. Marco lleva los ejes del cuerpo (ver CuerpoArmado) al modelo, en unidades internas.
/// Debajo es la columna de la que sigue esta, si la hay.
/// </summary>
public sealed record ElementoParaArmar(Element Elemento, Transform Marco, ElementoLeido Datos, long? Debajo = null);

/// <summary>Lee los elementos de hormigón que se pueden armar, con sus apoyos y vecinos, y dice por qué se dejan fuera los demás.</summary>
public static class LectorArmado
{
    private const double Junto = 100;

    /// <summary>Medidas en mm de un prisma: centro de la base, ejes unitarios y dimensiones a lo largo de cada uno.</summary>
    private sealed record Prisma(Element Elemento, XYZ Base, XYZ X, XYZ Y, XYZ Z, double Ancho, double Alto, double Largo, double Volumen)
    {
        public double Cota0 => Base.Z;
        public double Cota1 => Base.Z + Largo * Z.Z;

        public bool Contiene(XYZ p, double holgura)
        {
            var d = p - Base;
            return Math.Abs(d.DotProduct(X)) <= Ancho / 2 + holgura && Math.Abs(d.DotProduct(Y)) <= Alto / 2 + holgura;
        }

        /// <summary>Mismo sitio, dirección y medidas, con 5 mm de holgura.</summary>
        public bool Repite(Prisma o) => (Base + Largo / 2 * Z).DistanceTo(o.Base + o.Largo / 2 * o.Z) < 5 && Math.Abs(Z.DotProduct(o.Z)) > 0.999
            && Math.Abs(Ancho - o.Ancho) < 5 && Math.Abs(Alto - o.Alto) < 5 && Math.Abs(Largo - o.Largo) < 5;

        public Transform Marco
        {
            get
            {
                var t = Transform.Identity;
                (t.Origin, t.BasisX, t.BasisY, t.BasisZ) = (new XYZ(Interno(Base.X), Interno(Base.Y), Interno(Base.Z)), X, Y, Z);
                return t;
            }
        }
    }

    private sealed class NoSePuede(string motivo) : Exception(motivo);

    private static readonly Dictionary<string, TipoArmado> Clases = TipoArmado.Todos.ToDictionary(t => t.Clave);

    public static (IReadOnlyList<ElementoParaArmar> Elementos, IReadOnlyList<string> Omitidos) Leer(Document doc, ICollection<ElementId> seleccion)
    {
        List<Element> De(BuiltInCategory c) => [.. new FilteredElementCollector(doc).OfCategory(c).WhereElementIsNotElementType()];
        var columnas = De(BuiltInCategory.OST_StructuralColumns).OfType<FamilyInstance>().ToList();
        var vigas = De(BuiltInCategory.OST_StructuralFraming).OfType<FamilyInstance>().ToList();
        var cimientos = De(BuiltInCategory.OST_StructuralFoundation);
        var muros = De(BuiltInCategory.OST_Walls).OfType<Wall>().ToList();
        var losas = De(BuiltInCategory.OST_Floors).OfType<Floor>().ToList();
        var escaleras = De(BuiltInCategory.OST_Stairs).OfType<Stairs>().ToList();
        Element[] todos = [.. columnas, .. vigas, .. cimientos, .. muros, .. losas, .. escaleras];
        var elegidos = todos.Where(e => seleccion.Contains(e.Id)).Select(e => e.Id).ToHashSet();
        if (elegidos.Count == 0) elegidos = [.. todos.Select(e => e.Id)];

        var (leidos, motivos) = (new List<ElementoParaArmar>(), new List<(long Id, string Texto)>());
        // Los vecinos se miran en todo el modelo aunque solo se arme lo seleccionado.
        var prismas = new Dictionary<long, Prisma>();
        var fallos = new Dictionary<long, string>();
        foreach (var e in todos.Where(e => e is not (Floor or Stairs)))
        {
            // Muros y vigas que Revit no deja armar (ladrillo, acero) tampoco cuentan como apoyo.
            if (!Admite(e)) { fallos[e.Id.Value] = "Revit no les admite armadura: su material no es hormigón o no son estructurales."; continue; }
            try { prismas[e.Id.Value] = Medir(e); }
            catch (Exception ex) when (ex is NoSePuede or ExportadorLosas.NoTrasladable or ArgumentException) { fallos[e.Id.Value] = ex.Message; }
        }
        // En los modelos reales hay elementos dibujados dos veces en el mismo sitio o tapados por otro: armarlos duplicaría el acero.
        var visibles = prismas.ToDictionary(p => p.Key, p => Visible(p.Value.Elemento));
        var unicos = new List<Prisma>();
        foreach (var p in prismas.Values.OrderByDescending(p => visibles[p.Elemento.Id.Value]).ThenBy(p => p.Elemento.Id.Value).ToList())
        {
            if (unicos.Exists(p.Repite)) Quitar(p, "están repetidos: hay otro igual en el mismo sitio.");
            else if (visibles[p.Elemento.Id.Value] < 0.01 * p.Volumen) Quitar(p, "están metidos enteros dentro de otro elemento; revisa si sobran.");
            else unicos.Add(p);
        }
        void Quitar(Prisma p, string motivo)
        {
            prismas.Remove(p.Elemento.Id.Value);
            fallos[p.Elemento.Id.Value] = motivo;
        }
        List<Prisma> P(IEnumerable<Element> es) => [.. es.Select(e => prismas.GetValueOrDefault(e.Id.Value)).OfType<Prisma>()];
        var (pColumnas, pVigas, pCimientos, pMuros) = (P(columnas), P(vigas), P(cimientos), P(muros));
        var plataformas = cimientos.OfType<Floor>().Select(f => f.get_BoundingBox(null)).OfType<BoundingBoxXYZ>().ToList();

        double Hundida(XYZ pie)
        {
            var fondos = pCimientos.Where(z => z.Contiene(pie, 0) && z.Cota1 > pie.Z - Junto && z.Cota0 < pie.Z - Junto).Select(z => z.Cota0)
                .Concat(plataformas.Where(b => Interno(pie.X) > b.Min.X && Interno(pie.X) < b.Max.X && Interno(pie.Y) > b.Min.Y && Interno(pie.Y) < b.Max.Y)
                    .Select(b => (Arriba: Milimetros(b.Max.Z), Abajo: Milimetros(b.Min.Z))).Where(b => b.Arriba > pie.Z - Junto && b.Abajo < pie.Z - Junto).Select(b => b.Abajo)).ToList();
            return fondos.Count == 0 ? 0 : pie.Z - fondos.Min();
        }

        foreach (var e in todos.Where(e => elegidos.Contains(e.Id)))
        {
            try
            {
                switch (e)
                {
                    case Floor f: leidos.Add(Losa(f)); break;
                    case Stairs s: leidos.AddRange(Escalera(doc, s)); break;
                    default:
                        if (!prismas.TryGetValue(e.Id.Value, out var p)) throw new NoSePuede(fallos[e.Id.Value]);
                        leidos.Add(e switch
                        {
                            Wall => Elemento(p, "muro", new(p.Ancho, p.Alto, p.Largo) { Zapata = Hundida(p.Base), Area = p.Volumen / p.Alto / 1e6 }),
                            _ when e.Category.BuiltInCategory == BuiltInCategory.OST_StructuralColumns => Columna(p, pColumnas, Hundida(p.Base)),
                            _ when e.Category.BuiltInCategory == BuiltInCategory.OST_StructuralFraming => Viga(p, pColumnas, pMuros, pVigas),
                            _ => Zapata(p),
                        });
                        break;
                }
            }
            catch (Exception ex) when (ex is NoSePuede or ArgumentException)
            {
                motivos.Add((e.Id.Value, $"{e.Category.Name}: {ex.Message}"));
            }
        }
        return (leidos, [.. motivos.GroupBy(m => m.Texto).OrderByDescending(g => g.Count()).Select(g => $"Sin armar, {g.Count()} de {g.Key} (número en Revit: {string.Join(", ", g.Take(4).Select(m => m.Id))}{(g.Count() > 4 ? "…" : "")})")]);
    }

    /// <summary>Volumen (mm³) que le queda al elemento después de unirlo con los demás.</summary>
    private static double Visible(Element e) => UnitUtils.ConvertFromInternalUnits(
        Mallas.Solidos(e.get_Geometry(new Options { DetailLevel = ViewDetailLevel.Fine })).Sum(s => s.Volume), UnitTypeId.CubicMeters) * 1e9;

    private static bool Admite(Element e) => RebarHostData.GetRebarHostData(e)?.IsValidHost() == true;

    // --- elementos ---------------------------------------------------------------------------------

    private static ElementoParaArmar Columna(Prisma p, IReadOnlyList<Prisma> columnas, double zapata)
    {
        // Las curvas llegan en trocitos rectos: el diámetro medido y el área pueden quedarse un poco cortos.
        var lleno = p.Volumen / p.Largo / (p.Ancho * p.Alto);
        var redonda = Math.Abs(p.Ancho - p.Alto) < 0.02 * p.Ancho && Math.Abs(lleno - Math.PI / 4) < 0.03;
        if (!redonda && Math.Abs(lleno - 1) > 0.02) throw new NoSePuede("su sección no es rectangular ni circular.");
        var arriba = columnas.FirstOrDefault(c => c.Elemento.Id != p.Elemento.Id && Math.Abs(c.Cota0 - p.Cota1) < Junto && p.Contiene(c.Base, 0));
        var abajo = columnas.FirstOrDefault(c => c.Elemento.Id != p.Elemento.Id && Math.Abs(c.Cota1 - p.Cota0) < Junto && c.Contiene(p.Base, 0));
        return Elemento(p, redonda ? "columna redonda" : "columna", new(p.Ancho, p.Alto, p.Largo)
        {
            Redondo = redonda, Zapata = zapata, LargoArriba = arriba?.Largo ?? 0, SigueAbajo = zapata <= 0 && abajo is not null,
        }) with { Debajo = abajo?.Elemento.Id.Value };
    }

    private static ElementoParaArmar Zapata(Prisma p)
    {
        if (p.Volumen < 0.95 * p.Ancho * p.Alto * p.Largo) throw new NoSePuede("su cuerpo no es un bloque recto (escalonada, inclinada o cortada).");
        return Elemento(p, "zapata", new(p.Ancho, p.Alto, p.Largo));
    }

    private static ElementoParaArmar Viga(Prisma p, IReadOnlyList<Prisma> columnas, IReadOnlyList<Prisma> muros, IReadOnlyList<Prisma> vigas)
    {
        if (GeometriaEstructura.Seccion(p.Ancho / 1000, p.Alto / 1000, p.Volumen / p.Largo / 1e6)?.Forma != "rectangular")
            throw new NoSePuede("su sección no es rectangular.");
        var medio = p.Base + p.Largo / 2 * p.Z;
        var apoyos = new List<Apoyo>();

        // Tramo del eje de la viga que queda dentro de la huella de otro elemento vertical.
        void Pilar(Prisma o)
        {
            if (o.Cota0 > medio.Z || o.Cota1 < medio.Z - p.Alto / 2 - Junto) return;
            var plano = new XYZ(p.Z.X, p.Z.Y, 0);
            if (plano.GetLength() < 0.5) return;
            if (Recorte(p, o.Base, [(o.X, o.Ancho / 2), (o.Y, o.Alto / 2)]) is { } t) apoyos.Add(t);
        }
        foreach (var c in columnas.Concat(muros)) Pilar(c);
        foreach (var o in vigas)
        {
            if (o.Elemento.Id == p.Elemento.Id || Math.Abs(o.Z.DotProduct(p.Z)) > 0.9) continue;
            if (Recorte(p, o.Base + o.Largo / 2 * o.Z, [(o.Z, o.Largo / 2), (o.X, o.Ancho / 2)]) is not { } t) continue;
            var z = (p.Base + (t.Inicio + t.Fin) / 2 * p.Z).Z;
            var oz = o.Base.Z + (o.Z.Z == 0 ? 0 : o.Largo / 2 * o.Z.Z);
            if (Math.Abs(z - oz) > (p.Alto + o.Alto) / 2) continue;
            // Apoya en las vigas más altas que cruza y, si son iguales, solo en las que recibe su punta.
            var punta = t.Inicio < o.Ancho || t.Fin > p.Largo - o.Ancho;
            if (o.Alto > p.Alto + 10 || (o.Alto > p.Alto - 10 && punta && !Recibe(o, p))) apoyos.Add(t);
        }
        var unidos = new List<Apoyo>();
        foreach (var a in apoyos.OrderBy(a => a.Inicio))
        {
            if (unidos.Count > 0 && a.Inicio <= unidos[^1].Fin + 1) unidos[^1] = new(unidos[^1].Inicio, Math.Max(unidos[^1].Fin, a.Fin));
            else unidos.Add(a);
        }
        // Las varillas llegan a la cara de fuera del apoyo aunque la viga esté dibujada solo hasta su eje.
        var inicio = unidos.Count > 0 && unidos[0].Inicio < 0 && unidos[0].Inicio > -1000 ? unidos[0].Inicio : 0;
        var fin = unidos.Count > 0 && unidos[^1].Fin > p.Largo && unidos[^1].Fin < p.Largo + 1000 ? unidos[^1].Fin : p.Largo;
        var alargada = p with { Base = p.Base + inicio * p.Z, Largo = fin - inicio };
        return Elemento(alargada, p.Ancho < 199.5 ? "nervio" : "viga", new(p.Ancho, p.Alto, alargada.Largo)
        {
            Apoyos = [.. unidos.Select(a => new Apoyo(Math.Max(a.Inicio, inicio) - inicio, Math.Min(a.Fin, fin) - inicio)).Where(a => a.Fin - a.Inicio > 1)],
        });
    }

    /// <summary>¿La punta de la viga <paramref name="o"/> muere en <paramref name="p"/>? Entonces es ella la que se apoya.</summary>
    private static bool Recibe(Prisma o, Prisma p)
    {
        return Recorte(o, p.Base + p.Largo / 2 * p.Z, [(p.Z, p.Largo / 2), (p.X, p.Ancho / 2)]) is { } t
            && (t.Inicio < p.Ancho || t.Fin > o.Largo - p.Ancho) && o.Elemento.Id.Value > p.Elemento.Id.Value;
    }

    /// <summary>
    /// Entrada y salida (mm sobre el eje de la viga) de un rectángulo en planta, si su eje lo cruza dentro de la viga. El
    /// rectángulo se ensancha un poco menos de media viga: basta con que apoye parte de ella.
    /// </summary>
    private static Apoyo? Recorte(Prisma viga, XYZ centro, (XYZ Eje, double Mitad)[] lados)
    {
        var (t0, t1) = (double.MinValue, double.MaxValue);
        foreach (var (eje, mitad) in lados)
        {
            var (s, v) = ((centro.X - viga.Base.X) * eje.X + (centro.Y - viga.Base.Y) * eje.Y, viga.Z.X * eje.X + viga.Z.Y * eje.Y);
            if (Math.Abs(v) < 0.02)
            {
                if (Math.Abs(s) > mitad + 0.45 * viga.Ancho) return null;
                continue;
            }
            var (a, b) = ((s - mitad) / v, (s + mitad) / v);
            (t0, t1) = (Math.Max(t0, Math.Min(a, b)), Math.Min(t1, Math.Max(a, b)));
        }
        return t1 - t0 > 1 && t1 > -Junto && t0 < viga.Largo + Junto ? new(t0, t1) : null;
    }

    private static ElementoParaArmar Losa(Floor f)
    {
        if (!Admite(f)) throw new NoSePuede("Revit no les admite armadura: su material no es hormigón o no tienen marcada la casilla «Estructural».");
        var mm = Milimetros(f.get_Parameter(BuiltInParameter.FLOOR_ATTR_THICKNESS_PARAM)?.AsDouble() ?? 0);
        var area = UnitUtils.ConvertFromInternalUnits(f.get_Parameter(BuiltInParameter.HOST_AREA_COMPUTED)?.AsDouble() ?? 0, UnitTypeId.SquareMeters);
        if (mm <= 0 || area <= 0) throw new NoSePuede("no tienen espesor o área.");
        var g = f.SpanDirectionAngle;
        var marco = Transform.Identity;
        (marco.BasisX, marco.BasisY) = (new XYZ(Math.Cos(g), Math.Sin(g), 0), new XYZ(-Math.Sin(g), Math.Cos(g), 0));
        var clave = f.Category.BuiltInCategory == BuiltInCategory.OST_StructuralFoundation ? "losa de cimentación" : "losa";
        return new(f, marco, Datos(f, clave, new(0, mm, 0) { Area = area }));
    }

    /// <summary>Cada tramo recto de una escalera de hormigón: su cara inclinada de abajo da los ejes y las medidas.</summary>
    private static IEnumerable<ElementoParaArmar> Escalera(Document doc, Stairs s)
    {
        var tramos = s.GetStairsRuns().Select(doc.GetElement).OfType<StairsRun>().ToList();
        var leidos = new List<ElementoParaArmar>();
        foreach (var run in tramos)
        {
            Element? anfitrion = Admite(run) ? run : Admite(s) ? s : null;
            if (anfitrion is null) throw new NoSePuede("Revit no les admite armadura: su material no es hormigón.");
            var cara = Mallas.Solidos(run.get_Geometry(new Options { DetailLevel = ViewDetailLevel.Fine })).SelectMany(x => x.Faces.OfType<PlanarFace>())
                .Where(c => c.FaceNormal.Z is < -0.3 and > -0.99).MaxBy(c => c.Area) ?? throw new NoSePuede("no tienen una losa inclinada por debajo.");
            var grueso = Milimetros((doc.GetElement(run.GetTypeId()) as StairsRunType)?.StructuralDepth ?? 0);
            if (grueso <= 0) throw new NoSePuede("no tienen grosor de losa.");
            var y = -cara.FaceNormal;
            var z = (XYZ.BasisZ - XYZ.BasisZ.DotProduct(y) * y).Normalize();
            var puntos = cara.EdgeLoops.Cast<EdgeArray>().SelectMany(l => l.Cast<Edge>()).SelectMany(e => e.Tessellate()).Select(Mm).ToList();
            var p = Prismatico(run, puntos, y.CrossProduct(z), y, z, 1);
            var centrado = p with { Base = p.Base + grueso / 2 * y, Alto = grueso };
            leidos.Add(new(anfitrion, centrado.Marco, Datos(anfitrion, "escalera", new(p.Ancho, grueso, p.Largo))));
        }
        return leidos;
    }

    private static ElementoParaArmar Elemento(Prisma p, string clave, CuerpoArmado cuerpo) => new(p.Elemento, p.Marco, Datos(p.Elemento, clave, cuerpo));

    // --- geometría ---------------------------------------------------------------------------------

    private static Prisma Medir(Element e)
    {
        if (e is FamilyInstance fi)
        {
            var cuerpo = ExportadorEstructura.CuerpoOriginal(fi, MarcoOrigen.Identidad);
            List<XYZ> puntos = [.. cuerpo.Puntos.Select(p => new XYZ(p.X * 1000, p.Y * 1000, p.Z * 1000))];
            var z = XYZ.BasisZ;
            var y = Horizontal(fi.GetTransform().BasisY);
            if (e.Category.BuiltInCategory == BuiltInCategory.OST_StructuralFraming)
            {
                if (fi.Location is not LocationCurve { Curve: Line eje }) throw new NoSePuede("son curvas o no tienen línea de ubicación.");
                z = eje.Direction;
                if (Math.Abs(z.Z) > 0.9) throw new NoSePuede("son verticales.");
                y = (XYZ.BasisZ - z.Z * z).Normalize();
            }
            else if (fi.IsSlantedColumn) throw new NoSePuede("están inclinadas.");
            return Prismatico(e, puntos, y.CrossProduct(z), y, z, cuerpo.Volumen * 1e9);
        }
        var solidos = Mallas.Solidos(e.get_Geometry(new Options { DetailLevel = ViewDetailLevel.Fine })).ToList();
        List<XYZ> vertices = [.. solidos.SelectMany(s => s.Edges.Cast<Edge>()).SelectMany(a => a.Tessellate()).Select(Mm)];
        if (vertices.Count == 0) throw new NoSePuede("no tienen cuerpo 3D.");
        var muro = e as Wall ?? (e as WallFoundation is { } wf ? wf.Document.GetElement(wf.WallId) as Wall : null)
            ?? throw new NoSePuede("esta clase de cimentación no se arma todavía.");
        if (muro.Location is not LocationCurve { Curve: Line recta }) throw new NoSePuede("son curvos.");
        var fuera = Horizontal(muro.Orientation);
        if (Math.Abs(recta.Direction.DotProduct(fuera)) > 0.01) throw new NoSePuede("no son rectos.");
        return Prismatico(e, vertices, fuera.CrossProduct(XYZ.BasisZ), fuera, XYZ.BasisZ,
            UnitUtils.ConvertFromInternalUnits(solidos.Sum(s => s.Volume), UnitTypeId.CubicMeters) * 1e9);
    }

    private static Prisma Prismatico(Element e, IReadOnlyList<XYZ> puntos, XYZ x, XYZ y, XYZ z, double volumen)
    {
        (double Min, double Max) R(XYZ d) => (puntos.Min(p => p.DotProduct(d)), puntos.Max(p => p.DotProduct(d)));
        var ((x0, x1), (y0, y1), (z0, z1)) = (R(x), R(y), R(z));
        return new(e, (x0 + x1) / 2 * x + (y0 + y1) / 2 * y + z0 * z, x, y, z, Math.Round(x1 - x0, 1), Math.Round(y1 - y0, 1), Math.Round(z1 - z0, 1), volumen);
    }

    private static XYZ Horizontal(XYZ v)
    {
        var h = new XYZ(v.X, v.Y, 0);
        return h.GetLength() < 1e-6 ? XYZ.BasisY : h.Normalize();
    }

    private static XYZ Mm(XYZ p) => new(Milimetros(p.X), Milimetros(p.Y), Milimetros(p.Z));

    // --- acero que ya hay ----------------------------------------------------------------------------

    /// <summary>Todo el acero del elemento, puesto por quien sea.</summary>
    internal static IReadOnlyList<Element> Acero(Element e)
    {
        var h = RebarHostData.GetRebarHostData(e);
        return h is null ? [] : [.. h.GetRebarsInHost(), .. h.GetAreaReinforcementsInHost(), .. h.GetPathReinforcementsInHost(), .. h.GetRebarContainersInHost(),
            .. h.GetFabricAreasInHost(), .. h.GetFabricSheetsInHost()];
    }

    internal static string Comentario(Element e) => e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString() ?? "";

    private static ElementoLeido Datos(Element e, string clave, CuerpoArmado cuerpo)
    {
        var (doc, clase) = (e.Document, Clases[clave]);
        var tipo = doc.GetElement(e.GetTypeId()) as ElementType;
        var datos = new ElementoLeido(e.Id.Value, clase, tipo is null ? e.Name : $"{tipo.FamilyName}: {tipo.Name}", cuerpo);
        var acero = Acero(e);
        if (acero.Count == 0) return datos;
        if (acero.Any(a => !Comentario(a).StartsWith(TextoArmado.Marca, StringComparison.Ordinal))) return datos with { Ajena = true };
        var textos = acero.Select(Comentario).Distinct().ToList();
        if (textos.Count != 1 || TextoArmado.Leer(clase, textos[0]) is not { } guardado) return datos with { Cambiada = true };
        var barras = acero.OfType<Rebar>().Select(r => (Diametro(doc, r.GetTypeId()), r.NumberOfBarPositions)).ToList();
        var igual = clase.Coincide(cuerpo, guardado.Reglas, guardado.Valores, barras)
            && MallasIguales(doc, clase.Mallas(cuerpo, guardado.Reglas, guardado.Valores), [.. acero.OfType<AreaReinforcement>()]);
        return datos with { Valores = guardado.Valores, Reglas = guardado.Reglas, Cambiada = !igual };
    }

    private static bool MallasIguales(Document doc, IReadOnlyList<CapaMalla> debe, IReadOnlyList<AreaReinforcement> hay)
    {
        if (debe.Count == 0) return hay.Count == 0;
        if (hay.Count != 1) return false;
        return ConstructorArmado.Capas.All(c =>
        {
            var activa = c.Buscar(hay[0], "ACTIVE")?.AsInteger() == 1;
            var m = debe.FirstOrDefault(d => d.Arriba == c.Arriba && d.Principal == c.Principal);
            return m is null ? !activa : activa && Math.Abs(Diametro(doc, c.Buscar(hay[0], "BAR_TYPE")!.AsElementId()) - m.Diametro) < 0.3
                && Math.Abs(Milimetros(c.Buscar(hay[0], "SPACING")!.AsDouble()) - m.Separacion) < 1;
        });
    }

    private static double Diametro(Document doc, ElementId tipo) => doc.GetElement(tipo) is RebarBarType t ? Milimetros(t.BarNominalDiameter) : 0;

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
