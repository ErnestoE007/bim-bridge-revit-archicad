namespace BimBridge.Core;

/// <summary>Columna rectangular: varillas en las cuatro caras, estribo cerrado y ganchos en las intermedias.</summary>
public class TipoColumna : TipoArmado
{
    public override string Clave => "columna";
    public override string Titulo => "Columnas";
    public override bool SeparaPorLargo => true;

    protected static readonly Campo Diametro = new("d", "Varilla Ø (mm)", ClaseCampo.Diametro, 6, 40, "Con el diámetro elegido se calcula cuántas varillas hacen falta.", Principal: true);
    protected static readonly Campo[] Resto =
    [
        new("de", "Estribo Ø (mm)", ClaseCampo.Diametro, 5, 25, "Diámetro de los estribos y ganchos.", Principal: true),
        new("sx", "Extremos, cada (cm)", ClaseCampo.Centimetros, 3, 60, "Separación de los estribos abajo y arriba.", Principal: true),
        new("sc", "Centro, cada (cm)", ClaseCampo.Centimetros, 3, 60, "Separación de los estribos en el medio.", Principal: true),
        new("lx", "Largo de cada extremo (cm)", ClaseCampo.Centimetros, 1, 2000, "1/3 reparte la columna en tres partes iguales.", Cero: true, Fraccion: true, Principal: true),
        new("pz", "Pata en la zapata (cm)", ClaseCampo.Centimetros, 5, 150, "Las varillas bajan hasta la malla de la zapata y doblan 90° con este largo. 0 = no entran en la zapata.", Cero: true),
        new("tr", "Traslapo (cm)", ClaseCampo.Centimetros, 20, 300, "Lo que se montan las varillas de un piso con las del siguiente. 0 = no pasan de piso.", Cero: true),
        new("ea", "Traslapo: altura sobre el piso (cm)", ClaseCampo.Centimetros, 1, 300, "Dónde empieza el traslapo: 1/4 lo deja en la parte media de la columna; 0, a ras de piso. Usa lo mismo en todos los pisos.", Cero: true, Fraccion: true),
    ];

    public override IReadOnlyList<Campo> Campos { get; } =
    [
        Diametro,
        new("nx", "Varillas cara X", ClaseCampo.Entero, 2, 12, "Varillas de cada cara X, con las esquinas."),
        new("ny", "Varillas cara Y", ClaseCampo.Entero, 2, 12, "Varillas de cada cara Y, con las esquinas."),
        .. Resto,
    ];

    private static SeccionColumna S(CuerpoArmado c) => new(c.Ancho, c.Alto, c.Largo);
    private static ArmadoColumna A(CuerpoArmado c, Valores v) =>
        new(v["d"], v.N("nx"), v.N("ny"), v["de"], v["sx"] * 10, v["sc"] * 10, Largo(v["lx"], c.Largo));

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        var (a, motivo) = CalculoArmado.Proponer(S(c), r, diametros,
            new ColumnaElegida(Quiza(e, "d"), (int?)Quiza(e, "nx"), (int?)Quiza(e, "ny"), Quiza(e, "de")));
        if (a is null) return (null, motivo);
        return (new Valores([("d", a.Diametro), ("nx", a.VarillasX), ("ny", a.VarillasY), .. Comunes(r, a.Diametro, a.DiametroEstribo,
            a.SeparacionConfinada, a.SeparacionCentral, a.LongitudConfinada)]).Con(e), null);
    }

    protected static (string, double)[] Comunes(ReglasArmado r, double d, double de, double sx, double sc, double lx) =>
        [("de", de), ("sx", sx / 10), ("sc", sc / 10), ("lx", lx / 10), ("pz", Cm(12 * d)), ("tr", Traslapo(r, d)), ("ea", -0.25)];

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v) =>
        [.. CalculoArmado.Revisar(S(c), r, A(c, v)), .. RevisarEmpalmes(c, r, v)];

    protected static IEnumerable<string> RevisarEmpalmes(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var d = v["d"];
        if (c.Zapata > 0 && v["pz"] > 0 && v["pz"] * 10 < 12 * d - 1) yield return $"Pata corta en la zapata: el mínimo es {Cm(12 * d, 1):0} cm.";
        if (c.Zapata > 0 && v["pz"] == 0) yield return "Las varillas no entran en la zapata.";
        if (c.LargoArriba <= 0) yield break;
        if (v["tr"] == 0) { yield return "Las varillas no pasan al piso de arriba."; yield break; }
        if (v["tr"] + 1 < Traslapo(r, d)) yield return $"Traslapo corto: el mínimo es {Traslapo(r, d):0} cm.";
        var pie = Largo(v["ea"], c.LargoArriba);
        if (pie < c.LargoArriba / 4 - 1 || pie + v["tr"] * 10 > c.LargoArriba * 3 / 4 + 1)
            yield return "El traslapo no queda en la mitad central de la columna de arriba, que es donde lo pide la norma sismorresistente.";
    }

    /// <summary>Cotas de los extremos de las varillas: dentro de la zapata, a ras o donde empieza y acaba el traslapo.</summary>
    protected static (double Abajo, double Arriba, double Pata) Alcance(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var pasa = v["tr"] > 0;
        // Encima de la malla de la zapata: 75 mm de recubrimiento y dos varillas.
        var (abajo, pata) = c.Zapata > 160 && v["pz"] > 0 ? (-c.Zapata + 115, v["pz"] * 10)
            : (c.SigueAbajo && pasa ? Largo(v["ea"], c.Largo) : r.Recubrimiento, 0.0);
        return (abajo, c.LargoArriba > 0 && pasa ? c.Largo + Largo(v["ea"], c.LargoArriba) + v["tr"] * 10 : c.Largo - r.Recubrimiento, pata);
    }

    public override IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var a = A(c, v);
        if (!CalculoArmado.SePuedeDibujar(S(c), r, a)) return [];
        var xs = CalculoArmado.Posiciones(c.Ancho, a.VarillasX, a.Diametro, a.DiametroEstribo, r);
        var ys = CalculoArmado.Posiciones(c.Alto, a.VarillasY, a.Diametro, a.DiametroEstribo, r);
        var (z0, z1, pata) = Alcance(c, r, v);
        if (z1 - z0 < 100) return [];
        var (u, w) = (new P3(1, 0, 0), new P3(0, 1, 0));
        var b = new List<JuegoBarras>();
        IReadOnlyList<P3> Varilla(double x, double y, P3 fuera) => pata > 0
            ? [new P3(x, y, z0) + pata * fuera, new(x, y, z0), new(x, y, z1)] : [new(x, y, z0), new(x, y, z1)];
        // Las dos caras paralelas a X completas y, entre ellas, las intermedias de las otras dos.
        foreach (var y in new[] { ys[0], ys[^1] })
            b.Add(new(a.Diametro, Varilla(xs[0], y, new(0, Math.Sign(y), 0)), u, xs.Count, xs[^1] - xs[0]));
        if (ys.Count > 2)
            foreach (var x in new[] { xs[0], xs[^1] })
                b.Add(new(a.Diametro, Varilla(x, ys[1], new(Math.Sign(x), 0, 0)), w, ys.Count - 2, ys[^2] - ys[1]));

        var de = a.DiametroEstribo;
        var (mx, my) = (c.Ancho / 2 - r.Recubrimiento - de / 2, c.Alto / 2 - r.Recubrimiento - de / 2);
        var lado = (a.Diametro + de) / 2;
        foreach (var t in CalculoArmado.Tramos(c.Largo, a))
        {
            var (z, tramo, arriba) = (t.Inicio, t.Fin - t.Inicio, new P3(0, 0, 1));
            // Recorrido antihorario visto desde el reparto: el gancho queda hacia dentro.
            b.Add(new(de, [new(-mx, my, z), new(-mx, -my, z), new(mx, -my, z), new(mx, my, z)], arriba, t.Cantidad, tramo) { Cerrado = true, Ganchos = true });
            // Cada gancho pasa pegado a su varilla y un diámetro por encima del estribo, para no atravesarlo.
            foreach (var x in xs.Skip(1).SkipLast(1))
                b.Add(new(de, [new(x + lado, -my, z + de), new(x + lado, my, z + de)], arriba, t.Cantidad, tramo) { Ganchos = true });
            foreach (var y in ys.Skip(1).SkipLast(1))
                b.Add(new(de, [new(-mx, y - lado, z + 2 * de), new(mx, y - lado, z + 2 * de)], arriba, t.Cantidad, tramo) { Ganchos = true });
        }
        return b;
    }

    public override string Resumen(CuerpoArmado c, Valores v)
    {
        var a = A(c, v);
        return $"{a.Varillas} Ø{a.Diametro:0.#} ({a.Acero / (c.Ancho * c.Alto):P1})";
    }
}

/// <summary>Columna redonda: varillas en círculo y estribos circulares.</summary>
public sealed class TipoColumnaRedonda : TipoColumna
{
    public override string Clave => "columna redonda";
    public override string Titulo => "Columnas redondas";
    public override string Medidas(CuerpoArmado c) => $"Ø {c.Ancho / 10:0.#} cm";

    public override IReadOnlyList<Campo> Campos { get; } =
        [Diametro, new("n", "Varillas", ClaseCampo.Entero, 4, 40, "Varillas repartidas en círculo."), .. Resto];

    private static double Radio(CuerpoArmado c, ReglasArmado r, double d, double de) => c.Ancho / 2 - r.Recubrimiento - de - d / 2;
    private static double Libre(CuerpoArmado c, ReglasArmado r, double n, double d, double de) => 2 * Radio(c, r, d, de) * Math.Sin(Math.PI / n) - d;
    private static double Seccion(CuerpoArmado c) => ArmadoColumna.Area(c.Ancho);

    /// <summary>Separación que da la cuantía volumétrica de los estribos circulares de ACI 318.</summary>
    private static double Confinada(CuerpoArmado c, ReglasArmado r, double d, double de)
    {
        var nucleo = c.Ancho - 2 * r.Recubrimiento;
        var cuantia = Math.Max(0.45 * (Seccion(c) / ArmadoColumna.Area(nucleo) - 1), 0.12) * r.Fc / r.Fy;
        return Math.Floor(Math.Min(Math.Min(c.Ancho / 4, Math.Min(6 * d, r.SeparacionMaximaConfinada)), 4 * ArmadoColumna.Area(de) / (cuantia * nucleo)) / 10 + 1e-9) * 10;
    }

    private static double Extremos(CuerpoArmado c) => CalculoArmado.LongitudConfinada(new(c.Ancho, c.Ancho, c.Largo));
    private static double Central(ReglasArmado r, double d) => Math.Floor(Math.Min(6 * d, r.SeparacionMaximaCentral) / 10 + 1e-9) * 10;

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        var de = Dato(e, "de", diametros.Where(x => x >= r.DiametroEstriboMinimo - 0.5).DefaultIfEmpty(r.DiametroEstriboMinimo).Min());
        (int N, double D)? mejor = null;
        var acero = double.MaxValue;
        foreach (var d in e.TryGetValue("d", out var fijo) ? [fijo] : diametros.Where(x => x >= r.DiametroLongitudinalMinimo - 0.5 && x <= 36).Order().ToArray())
        {
            var n = (int)Dato(e, "n", Math.Max(6, Math.Ceiling(r.CuantiaMinima * Seccion(c) / ArmadoColumna.Area(d))));
            if (Libre(c, r, n, d, de) < (e.ContainsKey("n") ? 0 : Math.Max(40, 1.5 * d)) || n * ArmadoColumna.Area(d) >= acero) continue;
            (mejor, acero) = ((n, d), n * ArmadoColumna.Area(d));
        }
        if (mejor is not { } m) return (null, "Ninguna combinación de las varillas disponibles cabe: revisa sección y recubrimiento.");
        var sx = Math.Max(30, Confinada(c, r, m.D, de));
        return (new Valores([("d", m.D), ("n", m.N), .. Comunes(r, m.D, de, sx, Math.Max(sx, Central(r, m.D)), Extremos(c))]).Con(e), null);
    }

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var (n, d, de) = (v.N("n"), v["d"], v["de"]);
        if (n < 4 || d <= 0 || de <= 0) return ["Faltan varillas o estribos."];
        var avisos = new List<string>();
        var cuantia = n * ArmadoColumna.Area(d) / Seccion(c);
        if (n < 6) avisos.Add("Con estribos circulares hacen falta al menos 6 varillas.");
        if (Libre(c, r, n, d, de) < Math.Max(40, 1.5 * d)) avisos.Add($"Las varillas no caben: quedan {Libre(c, r, n, d, de):0} mm libres.");
        if (cuantia < r.CuantiaMinima) avisos.Add($"Poco acero: {cuantia:P1} de la sección; el mínimo es {r.CuantiaMinima:P1}.");
        else if (cuantia > r.CuantiaMaxima) avisos.Add($"Demasiado acero: {cuantia:P1} de la sección; el máximo es {r.CuantiaMaxima:P1}.");
        if (c.Ancho < r.DimensionMinima - 0.5) avisos.Add($"El diámetro es menor que el mínimo sismorresistente, {r.DimensionMinima / 10:0} cm.");
        if (d < r.DiametroLongitudinalMinimo - 0.5) avisos.Add($"Varilla fina: el mínimo es {r.DiametroLongitudinalMinimo:0} mm.");
        if (de < r.DiametroEstriboMinimo - 0.5) avisos.Add($"Estribo fino: el mínimo es {r.DiametroEstriboMinimo:0} mm.");
        if (v["sx"] * 10 > Confinada(c, r, d, de) + 0.5) avisos.Add($"Estribos de los extremos muy separados: el máximo es {Confinada(c, r, d, de) / 10:0.#} cm.");
        if (v["sc"] * 10 > Central(r, d) + 0.5) avisos.Add($"Estribos del centro muy separados: el máximo es {Central(r, d) / 10:0.#} cm.");
        if (Largo(v["lx"], c.Largo) < Extremos(c) - 0.5) avisos.Add($"Zona de estribos juntos corta: el mínimo es {Extremos(c) / 10:0.#} cm en cada extremo.");
        return [.. avisos, .. RevisarEmpalmes(c, r, v)];
    }

    public override IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var (n, d, de) = (v.N("n"), v["d"], v["de"]);
        if (n < 4 || d <= 0 || de <= 0 || v["sx"] < 3 || v["sc"] < 3 || Radio(c, r, d, de) <= 0 || Libre(c, r, n, d, de) <= 0) return [];
        var (z0, z1, pata) = Alcance(c, r, v);
        if (z1 - z0 < 100) return [];
        var b = new List<JuegoBarras>();
        for (var i = 0; i < n; i++)
        {
            var g = 2 * Math.PI * i / n;
            var fuera = new P3(Math.Cos(g), Math.Sin(g), 0);
            var p = Radio(c, r, d, de) * fuera;
            List<P3> puntos = [p with { Z = z0 }, p with { Z = z1 }];
            if (pata > 0) puntos.Insert(0, puntos[0] + pata * fuera);
            b.Add(new(d, puntos, new(-fuera.Y, fuera.X, 0)));
        }
        foreach (var t in CalculoArmado.Tramos(c.Largo, v["sx"] * 10, v["sc"] * 10, Largo(v["lx"], c.Largo)))
            b.Add(new(de, [new(0, 0, t.Inicio)], new(0, 0, 1), t.Cantidad, t.Fin - t.Inicio) { Radio = c.Ancho / 2 - r.Recubrimiento - de / 2, Ganchos = true });
        return b;
    }

    public override string Resumen(CuerpoArmado c, Valores v) => $"{v.N("n")} Ø{v["d"]:0.#} ({v["n"] * ArmadoColumna.Area(v["d"]) / Seccion(c):P1})";
}
