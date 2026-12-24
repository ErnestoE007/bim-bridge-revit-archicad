using System.Diagnostics;
using System.IO;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Armado;

namespace BimBridge.Banco;

/// <summary>Arma un modelo entero dos veces (lo automático y con todo cambiado) y comprueba lo que quedó dibujado.</summary>
internal static class Armar
{
    public static object Probar(Document doc, string salida, bool extras)
    {
        var creados = extras ? Extras.Crear(doc) : [];
        var antes = Vuelta(doc, salida, "1 automático", (_, _) => null);
        // Segunda vuelta: refuerzos, piel, ramas, mallas de arriba… todo lo que por defecto es 0.
        var elegido = new Dictionary<string, string>
        {
            ["nas"] = "2", ["nai"] = "1", ["np"] = "1", ["nr"] = "3", ["da"] = "12", ["d3"] = "10", ["d4"] = "10", ["lx"] = "1/3", ["sx"] = "10", ["sc"] = "20", ["cp"] = "2",
        };
        var despues = Vuelta(doc, salida, "2 cambiado", (t, c) => t is TipoZapata or TipoMuro && c is "sx" ? null : elegido.GetValueOrDefault(c));
        object planilla;
        using (var t = new Transaction(doc, "Planilla"))
        {
            t.Start();
            try
            {
            PlanillaHierros.Crear(doc);
            var (tabla, varillas, peso) = PlanillaHierros.Crear(doc);
            t.Commit();
            var cuerpo = tabla.GetTableData().GetSectionData(SectionType.Body);
            planilla = new { varillas, peso, filas = Enumerable.Range(0, Math.Min(cuerpo.NumberOfRows, 25))
                .Select(f => string.Join(" | ", Enumerable.Range(0, cuerpo.NumberOfColumns).Select(c => tabla.GetCellText(SectionType.Body, f, c)))).ToList() };
            }
            catch (Exception ex) { planilla = ex.ToString(); }
        }
        doc.SaveAs(Path.Combine(salida, "armado.rvt"), new SaveAsOptions { OverwriteExistingFile = true });
        return new { creados, antes, despues, planilla };
    }

    /// <summary>Sobre un modelo ya armado: varillas sin nada dentro de su elemento, varillas repetidas y cuánto de cada escalera queda dentro.</summary>
    public static object Revisar(Document doc)
    {
        var (fuera, repes, escaleras) = (new List<string>(), new Dictionary<string, List<string>>(), new List<string>());
        var (elementos, _) = LectorArmado.Leer(doc, []);
        foreach (var e in elementos)
        {
            var geometria = (e.Elemento is Stairs s ? doc.GetElement(s.GetStairsRuns().First()) : e.Elemento).get_Geometry(new Options { DetailLevel = ViewDetailLevel.Fine });
            var solidos = BimBridge.Revit.Exportacion.Mallas.Solidos(geometria).ToList();
            var inverso = e.Marco.Inverse;
            string En(XYZ p) => inverso.OfPoint(p) is var q ? $"({q.X * 304.8:0},{q.Y * 304.8:0},{q.Z * 304.8:0})" : "";
            foreach (var b in LectorArmado.Acero(e.Elemento).OfType<Rebar>())
            {
                var (dentro, total, texto) = (0.0, 0.0, "");
                foreach (var i in new[] { 0, b.NumberOfBarPositions - 1 }.Distinct())
                {
                    var mover = b.GetShapeDrivenAccessor().GetBarPositionTransform(i);
                    foreach (var c in b.GetCenterlineCurves(false, false, false, MultiplanarOption.IncludeOnlyPlanarCurves, 0).Select(c => c.CreateTransformed(mover)))
                    {
                        total += c.Length;
                        texto += $" {En(c.GetEndPoint(0))}→{En(c.GetEndPoint(1))}";
                        foreach (var so in solidos) using (var x = so.IntersectWithCurve(c, new SolidCurveIntersectionOptions())) for (var k = 0; k < x.SegmentCount; k++) dentro += x.GetCurveSegment(k).Length;
                    }
                }
                var linea = $"{e.Elemento.Id} {e.Datos.Clase.Clave} {e.Datos.Cuerpo.Ancho:0}×{e.Datos.Cuerpo.Alto:0}×{e.Datos.Cuerpo.Largo:0}, {b.Quantity} varillas, dentro {dentro / total:P0}:{(texto.Length > 260 ? texto[..260] : texto)}";
                if (dentro < 1e-6) fuera.Add(linea);
                if (e.Elemento is Stairs) escaleras.Add(linea);
                var cs = b.GetCenterlineCurves(false, false, false, MultiplanarOption.IncludeOnlyPlanarCurves, 0);
                var (p, q) = (cs[0].GetEndPoint(0), cs[^1].Evaluate(0.7, true));
                var clave = $"{p.X:0.00} {p.Y:0.00} {p.Z:0.00} {q.X:0.00} {q.Y:0.00} {q.Z:0.00} {b.GetTypeId()} {b.Quantity}";
                if (!repes.TryGetValue(clave, out var l)) repes[clave] = l = [];
                l.Add($"{e.Elemento.Id} {e.Datos.Clase.Clave} {e.Datos.Cuerpo.Largo:0}: {En(p)}");
            }
        }
        return new { fuera = fuera.Count, lista = fuera.Take(25), repes = repes.Values.Count(l => l.Count > 1), repetidas = repes.Values.Where(l => l.Count > 1).Take(25), escaleras };
    }

    private static double Largo(Element b) => b is Rebar x ? x.TotalLength : ((RebarInSystem)b).TotalLength;

    private static object Vuelta(Document doc, string salida, string nombre, Func<TipoArmado, string, string?> elegir)
    {
        var reloj = Stopwatch.StartNew();
        var (elementos, omitidos) = LectorArmado.Leer(doc, []);
        var modelo = new ArmadoModelo(elementos.Select(e => e.Datos), LectorArmado.Diametros(doc), omitidos);
        foreach (var g in modelo.Grupos)
        {
            foreach (var f in g.Filas) f.Marcada = true;
            foreach (var c in g.Elegibles) if (elegir(g.Clase, c.Campo.Clave) is { } v) c.Texto = v;
        }
        var filas = modelo.Grupos.Select(g => new { g.Titulo, filas = g.Filas.Take(12).Select(f => $"{f.Cantidad} · {f.Tipo} · {f.Medidas} · {f.Resumen} · {f.TextoPeso} kg · {f.Estado}").ToList() }).ToList();
        var ejemplos = elementos.Where(e => e.Datos.Clase is TipoViga).Take(400).GroupBy(e => e.Datos.Cuerpo.Apoyos.Count).ToDictionary(g => g.Key + " apoyos",
            g => $"{g.Count()}; p. ej. {g.First().Datos.Id}: {g.First().Datos.Cuerpo.Largo:0} mm, {string.Join(" ", g.First().Datos.Cuerpo.Apoyos.Select(a => $"[{a.Inicio:0}–{a.Fin:0}]"))}");
        var columnas = elementos.Where(e => e.Datos.Clase is TipoColumna).GroupBy(e => $"zapata {e.Datos.Cuerpo.Zapata:0}, sigue arriba {e.Datos.Cuerpo.LargoArriba:0}, abajo {e.Datos.Cuerpo.SigueAbajo}")
            .ToDictionary(g => g.Key, g => g.Count());
        var (total, leer) = (modelo.Total, reloj.Elapsed.TotalSeconds);
        var r = ArmadorModelo.Armar(doc, modelo, elementos);
        var armar = reloj.Elapsed.TotalSeconds - leer;

        var (otra, _) = LectorArmado.Leer(doc, []);
        var estado = otra.GroupBy(e => e.Datos.Clase.Titulo).ToDictionary(g => g.Key, g =>
            $"{g.Count(e => e.Datos.Valores is not null && !e.Datos.Cambiada)} bien, {g.Count(e => e.Datos.Cambiada)} no coinciden, {g.Count(e => e.Datos.Ajena)} ajenas, {g.Count(e => e.Datos is { Valores: null, Cambiada: false, Ajena: false })} sin armar");
        // Peso calculado frente al que dan las varillas de Revit, y barras que se salen de su elemento.
        var pesos = new Dictionary<string, double>();
        var fuera = new Dictionary<string, int>();
        foreach (var e in elementos.Where(e => LectorArmado.Acero(e.Elemento).Count > 0))
        {
            var acero = LectorArmado.Acero(e.Elemento);
            var clase = e.Datos.Clase.Titulo;
            var varillas = acero.OfType<Rebar>().Cast<Element>().Concat(acero.OfType<AreaReinforcement>().SelectMany(a => a.GetRebarInSystemIds()).Select(doc.GetElement));
            pesos[clase] = pesos.GetValueOrDefault(clase) + varillas.Sum(b => Largo(b) * 0.3048
                * ArmadoColumna.PesoPorMetro(((RebarBarType)doc.GetElement(b.GetTypeId())).BarNominalDiameter * 304.8));
            var c = e.Datos.Cuerpo;
            if (e.Datos.Clase is TipoMuro or TipoMalla) continue;
            var inverso = e.Marco.Inverse;
            foreach (var b in acero.OfType<Rebar>())
            foreach (var i in new[] { 0, b.NumberOfBarPositions - 1 })
            {
                var mover = b.GetShapeDrivenAccessor().GetBarPositionTransform(i);
                var d = b.GetBendData().BarModelDiameter;
                foreach (var p in b.GetCenterlineCurves(false, false, false, MultiplanarOption.IncludeAllMultiplanarCurves, 0).SelectMany(x => x.Tessellate()).Select(p => inverso.OfPoint(mover.OfPoint(p)) * 304.8))
                {
                    var alto = c.Largo;
                    if (Math.Abs(p.X) < c.Ancho / 2 - 15 && Math.Abs(p.Y) < c.Alto / 2 - 15 && p.Z > 15 && p.Z < alto - 15) continue;
                    if (e.Datos.Clase is TipoColumna && (p.Z <= 15 || p.Z >= alto - 15)) continue;
                    var clave = $"{clase}: {(b.GetShapeId() is var s && doc.GetElement(s) is { } f ? f.Name : "?")} de {e.Datos.Id}";
                    fuera[clave] = fuera.GetValueOrDefault(clave) + 1;
                    break;
                }
            }
        }
        Fotos(doc, salida, nombre, elementos);
        return new
        {
            nombre, total, leer, armar, r.Hechos, errores = r.Errores.GroupBy(x => x[(x.LastIndexOf("): ", StringComparison.Ordinal) + 3)..]).Select(g => $"{g.Count()} × {g.Key} (p. ej. {g.First()})"), r.Avisos,
            omitidos, filas, ejemplos, columnas, estado, pesos, fuera = fuera.Count, fueraEjemplos = fuera.Take(15),
        };
    }

    /// <summary>Una foto 3D transparente por clase de elemento, recortada alrededor de uno de ellos.</summary>
    private static void Fotos(Document doc, string salida, string nombre, IReadOnlyList<ElementoParaArmar> elementos)
    {
        var tipo = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(v => v.ViewFamily == ViewFamily.ThreeDimensional);
        foreach (var g in elementos.GroupBy(e => e.Datos.Clase))
        {
            var e = g.OrderByDescending(x => x.Datos.Cuerpo.Apoyos.Count).ThenByDescending(x => x.Datos.Cuerpo.Zapata).First();
            if (e.Elemento.get_BoundingBox(null) is not { } caja) continue;
            using var t = new Transaction(doc, "Foto");
            t.Start();
            var v = View3D.CreateIsometric(doc, tipo.Id);
            v.DetailLevel = ViewDetailLevel.Fine;
            v.DisplayStyle = DisplayStyle.Shading;
            v.SetSectionBox(new BoundingBoxXYZ { Min = caja.Min - new XYZ(1.5, 1.5, 1.5), Max = caja.Max + new XYZ(1.5, 1.5, 3) });
            foreach (var c in new[] { BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_StructuralFraming, BuiltInCategory.OST_StructuralFoundation, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Walls, BuiltInCategory.OST_Stairs })
            {
                var o = new OverrideGraphicSettings();
                o.SetSurfaceTransparency(80);
                v.SetCategoryOverrides(new ElementId(c), o);
            }
            v.SetCategoryHidden(new ElementId(BuiltInCategory.OST_Rebar), false);
            v.SetCategoryHidden(new ElementId(BuiltInCategory.OST_Levels), true);
            foreach (var b in LectorArmado.Acero(e.Elemento).OfType<AreaReinforcement>()) b.SetUnobscuredInView(v, true);
            var solidos = LectorArmado.Acero(e.Elemento).OfType<Rebar>().ToList();
            foreach (var b in solidos) b.SetUnobscuredInView(v, true);
            t.Commit();
            using var op = new ImageExportOptions
            {
                ExportRange = ExportRange.SetOfViews, FilePath = Path.Combine(salida, $"{nombre} {g.Key.Clave}"), HLRandWFViewsFileType = ImageFileType.PNG,
                ShadowViewsFileType = ImageFileType.PNG, ZoomType = ZoomFitType.FitToPage, PixelSize = 1600, ImageResolution = ImageResolution.DPI_150,
            };
            op.SetViewsAndSheets([v.Id]);
            doc.ExportImage(op);
        }
    }
}
