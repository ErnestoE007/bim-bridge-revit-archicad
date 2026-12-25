using System.IO;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using Autodesk.Revit.DB.Structure;

namespace BimBridge.Banco;

/// <summary>Añade a la copia, apartado del edificio, lo que Casa Larrea no tiene: losas, muros con su zapata, columnas redondas.</summary>
internal static class Extras
{
    private static double Pies(double m) => m / 0.3048;

    public static List<string> Crear(Document doc)
    {
        var notas = new List<string>();
        var nivel = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().MinBy(l => Math.Abs(l.ProjectElevation))!;
        var (x0, y0) = (Pies(60), Pies(0));
        void Probar(string que, Action hacer)
        {
            using var t = new Transaction(doc, que);
            t.Start();
            try { hacer(); t.Commit(); notas.Add(que + ": creado"); }
            catch (Exception ex) { t.RollBack(); notas.Add($"{que}: {ex.Message}"); }
        }
        var hormigon = new FilteredElementCollector(doc).OfClass(typeof(Material)).Cast<Material>()
            .FirstOrDefault(m => m.StructuralAssetId != ElementId.InvalidElementId && ((PropertySetElement)doc.GetElement(m.StructuralAssetId)).GetStructuralAsset().StructuralAssetClass == StructuralAssetClass.Concrete && !m.Name.Contains("loque"));
        notas.Add("hormigón: " + hormigon?.Name);

        CurveLoop Rectangulo(double x, double y, double a, double b)
        {
            XYZ[] p = [new(x0 + Pies(x), y0 + Pies(y), 0), new(x0 + Pies(x + a), y0 + Pies(y), 0), new(x0 + Pies(x + a), y0 + Pies(y + b), 0), new(x0 + Pies(x), y0 + Pies(y + b), 0)];
            return CurveLoop.Create([.. Enumerable.Range(0, 4).Select(i => (Curve)Line.CreateBound(p[i], p[(i + 1) % 4]))]);
        }
        T Tipo<T>(string nombre, double espesor, T original) where T : HostObjAttributes
        {
            var t = (T)original.Duplicate(nombre);
            var c = t.GetCompoundStructure();
            c.SetLayers([new CompoundStructureLayer(Pies(espesor), MaterialFunctionAssignment.Structure, hormigon!.Id)]);
            t.SetCompoundStructure(c);
            return t;
        }
        var suelos = new FilteredElementCollector(doc).OfClass(typeof(FloorType)).Cast<FloorType>().ToList();
        Probar("losa maciza de 15 cm con hueco", () =>
        {
            var tipo = Tipo("Losa 15 prueba", 0.15, suelos.First(s => !s.IsFoundationSlab));
            Floor.Create(doc, [Rectangulo(0, 0, 5, 4), Rectangulo(2, 1.5, 1, 1)], tipo.Id, nivel.Id, true, null, 0);
        });
        Probar("losa de cimentación de 40 cm", () =>
        {
            var tipo = Tipo("Platea 40 prueba", 0.40, suelos.First(s => s.IsFoundationSlab));
            Floor.Create(doc, [Rectangulo(8, 0, 5, 4)], tipo.Id, nivel.Id, true, null, 0);
        });
        Probar("muros de 20 y 30 cm con zapata corrida", () =>
        {
            var basico = new FilteredElementCollector(doc).OfClass(typeof(WallType)).Cast<WallType>().First(w => w.Kind == WallKind.Basic);
            foreach (var (espesor, y) in new[] { (0.20, 7.0), (0.30, 10.0) })
            {
                var tipo = Tipo($"Muro {espesor} prueba", espesor, basico);
                var w = Wall.Create(doc, Line.CreateBound(new(x0, y0 + Pies(y), 0), new(x0 + Pies(4), y0 + Pies(y), 0)), tipo.Id, nivel.Id, Pies(2.5), 0, false, true);
                doc.Regenerate();
                if (new FilteredElementCollector(doc).OfClass(typeof(WallFoundationType)).FirstElementId() is { } z && z != ElementId.InvalidElementId) WallFoundation.Create(doc, z, w.Id);
            }
        });
        Probar("columna redonda", () =>
        {
            var raiz = @"C:\ProgramData\Autodesk\RVT 2026\Libraries";
            var ruta = Directory.EnumerateFiles(raiz, "*.rfa", SearchOption.AllDirectories).OrderBy(f => Path.GetFileName(f).Length)
                .FirstOrDefault(f => (f.Contains("ormig", StringComparison.OrdinalIgnoreCase) || f.Contains("oncrete", StringComparison.OrdinalIgnoreCase)) && f.Contains("ilar", StringComparison.OrdinalIgnoreCase)
                    && (f.Contains("edond", StringComparison.OrdinalIgnoreCase) || f.Contains("ircular", StringComparison.OrdinalIgnoreCase))) ?? throw new InvalidOperationException("no hay familia en " + raiz);
            if (!doc.LoadFamily(ruta, out var familia)) throw new InvalidOperationException("no se cargó " + ruta);
            notas.Add(ruta);
            var simbolo = (FamilySymbol)doc.GetElement(familia.GetFamilySymbolIds().First());
            simbolo.Activate();
            doc.Create.NewFamilyInstance(new XYZ(x0 + Pies(16), y0, nivel.ProjectElevation), simbolo, nivel, StructuralType.Column);
        });
        try
        {
            var tipo = new FilteredElementCollector(doc).OfClass(typeof(StairsType)).Cast<StairsType>().FirstOrDefault(t => t.ConstructionMethod == StairsConstructionMethod.CastInPlace)
                ?? throw new InvalidOperationException("no hay tipo de hormigón");
            var arriba = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().Where(l => l.ProjectElevation > nivel.ProjectElevation + Pies(2)).MinBy(l => l.ProjectElevation)!;
            using var edicion = new StairsEditScope(doc, "Escalera");
            var id = edicion.Start(nivel.Id, arriba.Id);
            using (var t = new Transaction(doc, "Tramo"))
            {
                t.Start();
                doc.GetElement(id).ChangeTypeId(tipo.Id);
                var inicio = new XYZ(x0 + Pies(20), y0, nivel.ProjectElevation);
                StairsRun.CreateStraightRun(doc, id, Line.CreateBound(inicio, inicio + new XYZ(Pies(4.5), 0, 0)), StairsRunJustification.Center);
                t.Commit();
            }
            edicion.Commit(new Callar());
            var hecha = (Stairs)doc.GetElement(id);
            notas.Add($"escalera {tipo.Name}: creada, material {doc.GetElement(((StairsRunType)doc.GetElement(hecha.GetStairsRuns().Select(doc.GetElement).First().GetTypeId())).MaterialId)?.Name}");
        }
        catch (Exception ex) { notas.Add("escalera: " + ex.Message); }
        return notas;
    }

    private sealed class Callar : IFailuresPreprocessor
    {
        public FailureProcessingResult PreprocessFailures(FailuresAccessor a)
        {
            a.DeleteAllWarnings();
            return FailureProcessingResult.Continue;
        }
    }
}
