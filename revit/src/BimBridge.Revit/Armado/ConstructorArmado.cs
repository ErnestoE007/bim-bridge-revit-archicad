using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;
using static BimBridge.Revit.Armado.LectorArmado;

namespace BimBridge.Revit.Armado;

/// <summary>Una de las cuatro capas de la armadura por área de Revit; losas y muros usan parámetros con otro nombre.</summary>
internal sealed record CapaRevit(bool Arriba, bool Principal)
{
    public Parameter? Buscar(Element e, string dato)
    {
        foreach (var cara in Arriba ? new[] { "TOP", "FRONT" } : ["BOTTOM", "BACK"])
        {
            var nombre = $"REBAR_SYSTEM_{dato}_{cara}_DIR_{(Principal ? 1 : 2)}";
            foreach (var n in new[] { nombre, nombre + "_GENERIC" })
                if (Enum.TryParse<BuiltInParameter>(n, out var p) && e.get_Parameter(p) is { } x) return x;
        }
        return null;
    }
}

/// <summary>Dibuja en Revit las barras y mallas que calcula cada TipoArmado.</summary>
public sealed class ConstructorArmado
{
    internal static readonly IReadOnlyList<CapaRevit> Capas = [new(true, true), new(true, false), new(false, true), new(false, false)];

    private readonly Document _doc;
    private readonly View? _vista;
    private readonly Dictionary<double, RebarBarType> _tipos = [];
    private readonly Dictionary<(RebarStyle, int), RebarHookType> _ganchos = [];
    private readonly HashSet<ElementId> _nuevos = [];

    public ConstructorArmado(Document doc)
    {
        _doc = doc;
        _vista = doc.ActiveView is { IsTemplate: false } v and (View3D or ViewPlan or ViewSection) ? v : null;
    }

    /// <summary>Tras deshacer una parte, los tipos creados en ella ya no valen.</summary>
    public void Olvidar()
    {
        _tipos.Clear();
        _ganchos.Clear();
    }

    /// <summary>Quita el acero que tenga el elemento y dibuja el nuevo.</summary>
    public void Armar(ElementoParaArmar e, CuerpoArmado cuerpo, ReglasArmado r, Valores v)
    {
        var clase = e.Datos.Clase;
        // Una escalera de varios tramos comparte el elemento: solo se quita lo que había antes de empezar.
        var anteriores = Acero(e.Elemento).Where(a => !_nuevos.Contains(a.Id)).Select(a => a.Id).ToList();
        if (anteriores.Count > 0) _doc.Delete(anteriores);
        var comentario = TextoArmado.Escribir(clase, v, r);
        foreach (var b in clase.Barras(cuerpo, r, v)) Terminar(Barra(e, b), comentario);
        var mallas = clase.Mallas(cuerpo, r, v);
        if (mallas.Count > 0) Terminar(Malla(e, cuerpo, r, mallas, v), comentario);
    }

    private void Terminar(Element nuevo, string comentario)
    {
        nuevo.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.Set(comentario);
        if (_vista is not null && nuevo is Rebar r) r.SetUnobscuredInView(_vista, true);
        if (_vista is not null && nuevo is AreaReinforcement a) a.SetUnobscuredInView(_vista, true);
        _nuevos.Add(nuevo.Id);
    }

    private Rebar Barra(ElementoParaArmar e, JuegoBarras b)
    {
        var m = e.Marco;
        XYZ P(P3 p) => m.OfPoint(new XYZ(Interno(p.X), Interno(p.Y), Interno(p.Z)));
        var normal = m.OfVector(new XYZ(b.Reparto.X, b.Reparto.Y, b.Reparto.Z));
        var estilo = b.Ganchos ? RebarStyle.StirrupTie : RebarStyle.Standard;
        var tipo = Tipo(b.Diametro);
        var gancho = b.Ganchos ? Gancho(RebarStyle.StirrupTie, 135) : null;
        if (gancho is not null && !tipo.GetHookPermission(gancho.Id)) tipo.SetHookPermission(gancho.Id, true);
        List<Curve> curvas = [];
        if (b.Radio > 0)
        {
            // Casi la vuelta entera: los dos ganchos se cruzan en la misma varilla.
            curvas.Add(Arc.Create(P(b.Puntos[0]), Interno(b.Radio), 0, 2 * Math.PI - 0.02, m.BasisX, m.BasisY));
        }
        else
        {
            curvas.AddRange(b.Puntos.Zip(b.Puntos.Skip(1), (p, q) => (Curve)Line.CreateBound(P(p), P(q))));
            if (b.Cerrado) curvas.Add(Line.CreateBound(P(b.Puntos[^1]), P(b.Puntos[0])));
        }
#if REVIT2025
        // Revit 2025 aún no tiene BarTerminationsData.
        var creada = Rebar.CreateFromCurves(_doc, estilo, tipo, gancho, gancho, e.Elemento, normal, curvas,
            RebarHookOrientation.Left, RebarHookOrientation.Left, true, true);
#else
        using var remates = new BarTerminationsData(_doc);
        if (gancho is not null)
        {
            (remates.HookTypeIdAtStart, remates.HookTypeIdAtEnd) = (gancho.Id, gancho.Id);
            (remates.TerminationOrientationAtStart, remates.TerminationOrientationAtEnd) = (RebarTerminationOrientation.Left, RebarTerminationOrientation.Left);
        }
        var creada = Rebar.CreateFromCurves(_doc, estilo, tipo, e.Elemento, normal, curvas, remates, true, true);
#endif
        var r = creada ?? throw new InvalidOperationException("Revit no creó la varilla.");
        if (b.Cantidad > 1) r.GetShapeDrivenAccessor().SetLayoutAsFixedNumber(b.Cantidad, Interno(b.Tramo), true, true, true);
        return r;
    }

    private AreaReinforcement Malla(ElementoParaArmar e, CuerpoArmado cuerpo, ReglasArmado reglas, IReadOnlyList<CapaMalla> capas, Valores v)
    {
        // Revit separa la malla de la cara según el recubrimiento del propio elemento.
        Recubrir(e.Elemento, reglas.Recubrimiento);
        var tipoMalla = new FilteredElementCollector(_doc).OfClass(typeof(AreaReinforcementType)).FirstElementId();
        if (tipoMalla == ElementId.InvalidElementId) tipoMalla = AreaReinforcementType.CreateDefaultAreaReinforcementType(_doc);
        var principal = e.Elemento is Wall ? XYZ.BasisZ : e.Marco.BasisX;
        var gancho = v["g"] > 0 ? Gancho(RebarStyle.Standard, 90).Id : ElementId.InvalidElementId;
        var a = AreaReinforcement.Create(_doc, e.Elemento, principal, tipoMalla, Tipo(capas[0].Diametro).Id, gancho);
        void Poner(CapaRevit c, string dato, Action<Parameter> valor)
        {
            var p = c.Buscar(a, dato) ?? throw new InvalidOperationException($"Revit no ofrece el dato {dato} de la malla.");
            if (p.IsReadOnly) throw new InvalidOperationException($"Revit no deja cambiar el dato {dato} de la malla.");
            valor(p);
        }
        foreach (var c in Capas)
        {
            var m = capas.FirstOrDefault(x => x.Arriba == c.Arriba && x.Principal == c.Principal);
            Poner(c, "ACTIVE", p => p.Set(m is null ? 0 : 1));
            if (m is null) continue;
            Poner(c, "BAR_TYPE", p => p.Set(Tipo(m.Diametro).Id));
            Poner(c, "SPACING", p => p.Set(Interno(m.Separacion)));
        }
        // Una sola malla en un muro va en el centro del espesor.
        if (e.Elemento is Wall && capas.All(c => c.Arriba))
            a.AdditionalTopCoverOffset = Interno(Math.Max(0, cuerpo.Alto / 2 - reglas.Recubrimiento - capas.Sum(c => c.Diametro) / 2));
        return a;
    }

    private void Recubrir(Element e, double mm)
    {
        var tipo = new FilteredElementCollector(_doc).OfClass(typeof(RebarCoverType)).Cast<RebarCoverType>()
            .FirstOrDefault(t => Math.Abs(Milimetros(t.CoverDistance) - mm) < 0.5) ?? RebarCoverType.Create(_doc, $"{mm / 10:0.#} cm (BIM Bridge)", Interno(mm));
        RebarHostData.GetRebarHostData(e).SetCommonCoverType(tipo);
    }

    /// <summary>El tipo de varilla del proyecto con ese diámetro; si no hay, se crea.</summary>
    private RebarBarType Tipo(double diametro)
    {
        if (_tipos.TryGetValue(diametro, out var tipo)) return tipo;
        tipo = new FilteredElementCollector(_doc).OfClass(typeof(RebarBarType)).Cast<RebarBarType>()
            .Where(t => Math.Abs(Milimetros(t.BarNominalDiameter) - diametro) < 0.3)
            .OrderBy(t => t.Name.Length).FirstOrDefault();
        if (tipo is null)
        {
            tipo = RebarBarType.Create(_doc);
            tipo.Name = $"Ø{diametro:0.#} mm (BIM Bridge)";
            var d = Interno(diametro);
            using var medidas = new BarTypeDiameterOptions
            {
                BarNominalDiameter = d,
                BarModelDiameter = d,
                // Diámetros interiores de doblado de ACI 318: 6 db en varillas hasta 25 mm (8 db por encima) y 4 db en estribos hasta 16 mm.
                StandardBendDiameter = (diametro > 25.5 ? 8 : 6) * d,
                StandardHookBendDiameter = (diametro > 25.5 ? 8 : 6) * d,
                StirrupTieBendDiameter = (diametro > 16.5 ? 6 : 4) * d,
            };
            tipo.SetBarTypeDiameters(medidas);
        }
        return _tipos[diametro] = tipo;
    }

    /// <summary>Gancho del proyecto con ese ángulo (de estribo, mejor el sísmico); si no hay ninguno, se crea.</summary>
    private RebarHookType Gancho(RebarStyle estilo, int grados)
    {
        if (_ganchos.TryGetValue((estilo, grados), out var g)) return g;
        var angulo = grados * Math.PI / 180;
        g = new FilteredElementCollector(_doc).OfClass(typeof(RebarHookType)).Cast<RebarHookType>()
            .Where(h => h.Style == estilo && Math.Abs(h.HookAngle - angulo) < 0.01)
            .OrderByDescending(h => estilo == RebarStyle.StirrupTie && (h.Name.Contains("s\u00edsm", StringComparison.CurrentCultureIgnoreCase)
                || h.Name.Contains("seism", StringComparison.CurrentCultureIgnoreCase))).FirstOrDefault();
        if (g is null)
        {
            // Cola de 6 diámetros en estribos y de 12 en ganchos de 90°.
            g = RebarHookType.Create(_doc, angulo, grados == 90 ? 12 : 6);
            g.Style = estilo;
            g.Name = $"Gancho {grados}° {(estilo == RebarStyle.StirrupTie ? "de estribo " : "")}(BIM Bridge)";
        }
        return _ganchos[(estilo, grados)] = g;
    }
}
