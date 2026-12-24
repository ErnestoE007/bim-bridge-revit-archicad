using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core;
using static BimBridge.Revit.Armado.LectorColumnas;

namespace BimBridge.Revit.Armado;

/// <summary>Dibuja en Revit el armado de una columna: varillas, estribos cerrados y ganchos en las varillas intermedias.</summary>
public sealed class ConstructorArmado
{
    private const double Angulo135 = 135 * Math.PI / 180;

    private readonly Document _doc;
    private readonly ReglasArmado _reglas;
    private readonly View? _vista;
    private readonly Dictionary<double, RebarBarType> _tipos = [];
    private RebarHookType? _gancho;

    public ConstructorArmado(Document doc, ReglasArmado reglas)
    {
        (_doc, _reglas) = (doc, reglas);
        _vista = doc.ActiveView is { IsTemplate: false } v and (View3D or ViewPlan or ViewSection) ? v : null;
    }

    /// <summary>Quita lo que BIM Bridge puso antes en la columna y dibuja el armado. Devuelve los conjuntos creados.</summary>
    public int Armar(ColumnaParaArmar columna, ArmadoColumna a)
    {
        var fi = columna.Elemento;
        var anteriores = RebarHostData.GetRebarHostData(fi).GetRebarsInHost().Where(EsNuestra).Select(r => r.Id).ToList();
        if (anteriores.Count > 0) _doc.Delete(anteriores);

        var comentario = $"{Marca} · {TextoArmado.Escribir(a, _reglas)}";
        var datos = columna.Datos;
        var u = new XYZ(Math.Cos(columna.Giro), Math.Sin(columna.Giro), 0);
        var v = new XYZ(-u.Y, u.X, 0);
        var origen = new XYZ(Metros(columna.Base.X), Metros(columna.Base.Y), Metros(columna.Base.Z));
        XYZ P(double x, double y, double z) => origen + Interno(x) * u + Interno(y) * v + Interno(z) * XYZ.BasisZ;

        var creados = 0;
        void Poner(RebarStyle estilo, double diametro, XYZ normal, IList<Curve> curvas, bool ganchos, int cantidad, double tramo)
        {
            using var remates = new BarTerminationsData(_doc);
            var tipo = Tipo(diametro);
            if (ganchos)
            {
                var gancho = Gancho();
                if (!tipo.GetHookPermission(gancho.Id)) tipo.SetHookPermission(gancho.Id, true);
                remates.HookTypeIdAtStart = gancho.Id;
                remates.HookTypeIdAtEnd = gancho.Id;
                remates.TerminationOrientationAtStart = RebarTerminationOrientation.Left;
                remates.TerminationOrientationAtEnd = RebarTerminationOrientation.Left;
            }
            var r = Rebar.CreateFromCurves(_doc, estilo, tipo, fi, normal, curvas, remates, true, true)
                ?? throw new InvalidOperationException("Revit no creó la varilla.");
            if (cantidad > 1) r.GetShapeDrivenAccessor().SetLayoutAsFixedNumber(cantidad, Interno(tramo), true, true, true);
            r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.Set(comentario);
            if (_vista is not null) r.SetUnobscuredInView(_vista, true);
            creados++;
        }

        // Varillas: las dos caras paralelas a X completas y, entre ellas, las intermedias de las otras dos.
        var xs = CalculoArmado.Posiciones(datos.Ancho, a.VarillasX, a.Diametro, a.DiametroEstribo, _reglas);
        var ys = CalculoArmado.Posiciones(datos.Fondo, a.VarillasY, a.Diametro, a.DiametroEstribo, _reglas);
        var (abajo, arriba) = (_reglas.Recubrimiento, datos.Largo - _reglas.Recubrimiento);
        foreach (var y in new[] { ys[0], ys[^1] })
            Poner(RebarStyle.Standard, a.Diametro, u, [Line.CreateBound(P(xs[0], y, abajo), P(xs[0], y, arriba))], false, xs.Count, xs[^1] - xs[0]);
        if (ys.Count > 2)
        {
            foreach (var x in new[] { xs[0], xs[^1] })
                Poner(RebarStyle.Standard, a.Diametro, v, [Line.CreateBound(P(x, ys[1], abajo), P(x, ys[1], arriba))], false, ys.Count - 2, ys[^2] - ys[1]);
        }

        // Estribos y ganchos a eje de barra. La normal hacia arriba y el recorrido antihorario dejan el gancho hacia dentro.
        var mx = datos.Ancho / 2 - _reglas.Recubrimiento - a.DiametroEstribo / 2;
        var my = datos.Fondo / 2 - _reglas.Recubrimiento - a.DiametroEstribo / 2;
        var lado = (a.Diametro + a.DiametroEstribo) / 2;
        foreach (var t in CalculoArmado.Tramos(datos.Largo, a))
        {
            var tramo = t.Fin - t.Inicio;
            var z = t.Inicio;
            XYZ[] e = [P(-mx, my, z), P(-mx, -my, z), P(mx, -my, z), P(mx, my, z)];
            Poner(RebarStyle.StirrupTie, a.DiametroEstribo, XYZ.BasisZ,
                [.. Enumerable.Range(0, 4).Select(i => (Curve)Line.CreateBound(e[i], e[(i + 1) % 4]))], true, t.Cantidad, tramo);
            // Cada gancho pasa pegado a su varilla y un diámetro por encima del estribo, para no atravesarlo.
            foreach (var x in xs.Skip(1).SkipLast(1))
                Poner(RebarStyle.StirrupTie, a.DiametroEstribo, XYZ.BasisZ,
                    [Line.CreateBound(P(x + lado, -my, z + a.DiametroEstribo), P(x + lado, my, z + a.DiametroEstribo))], true, t.Cantidad, tramo);
            foreach (var y in ys.Skip(1).SkipLast(1))
                Poner(RebarStyle.StirrupTie, a.DiametroEstribo, XYZ.BasisZ,
                    [Line.CreateBound(P(-mx, y - lado, z + 2 * a.DiametroEstribo), P(mx, y - lado, z + 2 * a.DiametroEstribo))], true, t.Cantidad, tramo);
        }
        return creados;
    }

    private static double Metros(double m) => UnitUtils.ConvertToInternalUnits(m, UnitTypeId.Meters);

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

    /// <summary>Gancho de 135° para estribos (el «gancho sísmico»); si el proyecto no trae ninguno, se crea con cola de 6 db.</summary>
    private RebarHookType Gancho()
    {
        if (_gancho is not null) return _gancho;
        _gancho = new FilteredElementCollector(_doc).OfClass(typeof(RebarHookType)).Cast<RebarHookType>()
            .Where(h => h.Style == RebarStyle.StirrupTie && Math.Abs(h.HookAngle - Angulo135) < 0.01)
            .OrderByDescending(h => h.Name.Contains("s\u00edsm", StringComparison.CurrentCultureIgnoreCase)
                || h.Name.Contains("seism", StringComparison.CurrentCultureIgnoreCase)).FirstOrDefault();
        if (_gancho is null)
        {
            _gancho = RebarHookType.Create(_doc, Angulo135, 6);
            _gancho.Style = RebarStyle.StirrupTie;
            _gancho.Name = "Estribo sísmico 135° (BIM Bridge)";
        }
        return _gancho;
    }
}
