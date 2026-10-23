using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 9: escaleras y barandillas. Cada tramo recto viaja con su eje (centro del ancho, sacado de su huella en
/// planta, así no importa la justificación), sus contrahuellas y sus cotas; cada descanso con su contorno; y el
/// cuerpo entero de respaldo, por si Archicad no respeta la huella. Una
/// escalera con algún tramo curvo, compensado o dibujado a mano viaja entera con su cuerpo (Forma). Las barandillas
/// siempre viajan con su cuerpo: Archicad no las crea desde fuera.
/// </summary>
public static class ExportadorEscaleras
{
    public sealed record Resultado(
        IReadOnlyList<EscaleraExportada> Escaleras, IReadOnlyList<BarandillaExportada> Barandillas,
        IReadOnlyDictionary<string, MallaExportada> Geometrias, IReadOnlyList<OmitidoExportado> Omitidos);

    /// <param name="categorias">OST_Stairs y OST_StairsRailing, las marcadas.</param>
    public static Resultado Leer(Document doc, MarcoOrigen marco, IReadOnlySet<string> categorias, Action<int, int>? avance = null)
    {
        var escaleras = new List<EscaleraExportada>();
        var barandillas = new List<BarandillaExportada>();
        var geometrias = new Dictionary<string, MallaExportada>();
        var omitidos = new List<OmitidoExportado>();

        var elementos = new List<(Element Elemento, string Categoria)>();
        if (categorias.Contains("OST_Stairs"))
        {
            elementos.AddRange(new FilteredElementCollector(doc).OfClass(typeof(Stairs)).Select(e => (e, "OST_Stairs")));
        }
        if (categorias.Contains("OST_StairsRailing"))
        {
            elementos.AddRange(new FilteredElementCollector(doc).OfClass(typeof(Railing)).Select(e => (e, "OST_StairsRailing")));
        }

        var hechos = 0;
        foreach (var (e, categoria) in elementos)
        {
            try
            {
                switch (e)
                {
                    case Stairs s:
                        escaleras.Add(Escalera(doc, s, marco, geometrias));
                        break;
                    case Railing r:
                        barandillas.Add(Barandilla(doc, r, marco, geometrias));
                        break;
                }
            }
            catch (Exception ex) when (ex is ExportadorLosas.NoTrasladable or ArgumentException)
            {
                omitidos.Add(new OmitidoExportado(e.UniqueId, categoria, ex.Message));
            }
            avance?.Invoke(++hechos, elementos.Count);
        }
        return new Resultado(escaleras, barandillas, geometrias, omitidos);
    }

    // --- escaleras ---------------------------------------------------------------------------------

    private static EscaleraExportada Escalera(Document doc, Stairs s, MarcoOrigen marco, Dictionary<string, MallaExportada> geometrias)
    {
        var abajo = Nivel(doc, s, BuiltInParameter.STAIRS_BASE_LEVEL_PARAM)
            ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel base.");
        var arriba = Nivel(doc, s, BuiltInParameter.STAIRS_TOP_LEVEL_PARAM);
        // Las cotas de tramos y descansos son relativas a la base de la escalera.
        var cotaBase = marco.Cota(Unidades.Metros(abajo.ProjectElevation))
            + Unidades.Metros(s.get_Parameter(BuiltInParameter.STAIRS_BASE_OFFSET)?.AsDouble() ?? 0.0);
        var tramos = s.GetStairsRuns().Select(id => doc.GetElement(id)).OfType<StairsRun>().ToList();
        var descansos = s.GetStairsLandings().Select(id => doc.GetElement(id)).OfType<StairsLanding>().ToList();
        var tipo = doc.GetElement(s.GetTypeId()) as ElementType ?? throw new ExportadorLosas.NoTrasladable("No tiene tipo.");
        var malla = Mallas.De([s], marco) ?? Mallas.De([.. tramos, .. descansos], marco);
        var escalera = new EscaleraExportada
        {
            UniqueId = s.UniqueId,
            ElementId = s.Id.Value,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = abajo.UniqueId,
            NivelSuperiorUniqueId = arriba?.UniqueId,
            CotaBase = cotaBase,
            CotaSuperior = cotaBase + Unidades.Metros(s.Height),
            Contrahuella = Unidades.Metros(s.ActualRiserHeight),
            Huella = Unidades.Metros(s.ActualTreadDepth),
            Caja = malla is null ? null : GeometriaLosas.Caja(malla),
            Marca = s.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = s.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };

        var clave = "escalera-" + s.UniqueId;
        if (tramos.Count > 0 && tramos.All(t => t.StairsRunStyle == StairsRunStyle.Straight))
        {
            // El cuerpo va también: si Archicad no respeta la huella (P10b), la escalera cae a Forma.
            if (malla is not null) geometrias[clave] = malla;
            return escalera with
            {
                Tramos = tramos.Select(t => Tramo(t, cotaBase, marco)).OrderBy(t => t.CotaBase).ToList(),
                Descansos = descansos.Select(d => Descanso(d, cotaBase, marco)).OrderBy(d => d.Cota).ToList(),
                ClaveGeometria = malla is null ? null : clave,
            };
        }
        geometrias[clave] = malla ?? throw new ExportadorLosas.NoTrasladable("Tiene tramos curvos o compensados y no tiene cuerpo que exportar.");
        return escalera with { Ruta = "G", ClaveGeometria = clave };
    }

    private static TramoExportado Tramo(StairsRun t, double cotaBase, MarcoOrigen marco)
    {
        // Hacia dónde sube: del primer al último punto del camino del tramo.
        var camino = t.GetStairsPath().SelectMany(c => c.Tessellate()).Select(p => Plano(p, marco)).ToList();
        if (camino.Count < 2) throw new ExportadorLosas.NoTrasladable("Un tramo no tiene camino.");
        var direccion = new Punto2(camino[^1].X - camino[0].X, camino[^1].Y - camino[0].Y);
        var huella = t.GetFootprintBoundary().SelectMany(c => c.Tessellate()).Select(p => Plano(p, marco)).ToList();
        var (inicio, fin, _) = GeometriaEscaleras.Eje(huella, direccion);
        return new TramoExportado(t.UniqueId, inicio, fin, Unidades.Metros(t.ActualRunWidth), t.ActualRisersNumber,
            cotaBase + Unidades.Metros(t.BaseElevation), cotaBase + Unidades.Metros(t.TopElevation));
    }

    private static DescansoExportado Descanso(StairsLanding d, double cotaBase, MarcoOrigen marco)
    {
        var contorno = GeometriaLosas.Bucle(d.GetFootprintBoundary().Select(c => ExportadorLosas.Curva(c, marco)).ToList());
        return new DescansoExportado(d.UniqueId, contorno, cotaBase + Unidades.Metros(d.BaseElevation), Unidades.Metros(d.Thickness));
    }

    // --- barandillas -------------------------------------------------------------------------------

    private static BarandillaExportada Barandilla(Document doc, Railing r, MarcoOrigen marco, Dictionary<string, MallaExportada> geometrias)
    {
        var anfitrion = r.HasHost ? doc.GetElement(r.HostId) : null;
        var nivel = doc.GetElement(r.LevelId) as Level
            ?? (anfitrion is null ? null : doc.GetElement(anfitrion.LevelId) as Level)
            ?? (anfitrion is Stairs s ? Nivel(doc, s, BuiltInParameter.STAIRS_BASE_LEVEL_PARAM) : null)
            ?? throw new ExportadorLosas.NoTrasladable("No tiene nivel.");
        // El pasamanos superior y los pasamanos son elementos aparte: van en el mismo cuerpo.
        var partes = new List<Element> { r };
        if (doc.GetElement(r.TopRail) is { } superior) partes.Add(superior);
        partes.AddRange(r.GetHandRails().Select(doc.GetElement).OfType<Element>());
        var malla = Mallas.De(partes, marco) ?? throw new ExportadorLosas.NoTrasladable("No tiene cuerpo que exportar.");
        var clave = "barandilla-" + r.UniqueId;
        geometrias[clave] = malla;
        var tipo = doc.GetElement(r.GetTypeId()) as RailingType ?? throw new ExportadorLosas.NoTrasladable("No tiene tipo.");
        return new BarandillaExportada
        {
            UniqueId = r.UniqueId,
            ElementId = r.Id.Value,
            TipoUniqueId = tipo.UniqueId,
            Familia = tipo.FamilyName,
            NombreTipo = tipo.Name,
            NivelUniqueId = nivel.UniqueId,
            Camino = r.GetPath().Select(c => Curva(c, marco)).ToList(),
            Altura = Unidades.Metros(tipo.TopRailHeight),
            AnfitrionUniqueId = anfitrion?.UniqueId,
            ClaveGeometria = clave,
            Caja = GeometriaLosas.Caja(malla),
            Marca = r.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString(),
            Comentarios = r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString(),
        };
    }

    private static Curva3 Curva(Curve c, MarcoOrigen marco)
    {
        Punto3 P(XYZ p) => marco.Punto(Unidades.Metros(p));
        return c switch
        {
            Arc a => new Curva3(P(a.GetEndPoint(0)), P(a.GetEndPoint(1)), P(a.Center), Unidades.Metros(a.Radius),
                marco.Vector(Unidades.Metros(a.Normal)), a.Length / a.Radius),
            _ => new Curva3(P(c.GetEndPoint(0)), P(c.GetEndPoint(1))),
        };
    }

    private static Level? Nivel(Document doc, Element e, BuiltInParameter p) =>
        doc.GetElement(e.get_Parameter(p)?.AsElementId() ?? ElementId.InvalidElementId) as Level;

    private static Punto2 Plano(XYZ p, MarcoOrigen marco)
    {
        var q = marco.Punto(Unidades.Metros(p));
        return new Punto2(q.X, q.Y);
    }
}
