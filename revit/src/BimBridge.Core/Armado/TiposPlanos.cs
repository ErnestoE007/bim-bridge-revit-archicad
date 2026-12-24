namespace BimBridge.Core;

/// <summary>Zapata aislada o corrida: malla abajo en las dos direcciones, malla arriba si se pide, y patas hacia dentro.</summary>
public sealed class TipoZapata : TipoArmado
{
    public override string Clave => "zapata";
    public override string Titulo => "Zapatas";
    public override bool MuestraLargo => false;
    public override ReglasArmado ReglasIniciales => new() { Recubrimiento = 75 };
    public override string Medidas(CuerpoArmado c) => $"{c.Ancho / 10:0.#} × {c.Alto / 10:0.#} × {c.Largo / 10:0.#} cm";

    public override IReadOnlyList<Campo> Campos { get; } =
    [
        new("dx", "Abajo, en X Ø (mm)", ClaseCampo.Diametro, 6, 40, "Varillas paralelas al lado X.", Principal: true),
        new("sx", "Abajo, en X cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("dy", "Abajo, en Y Ø (mm)", ClaseCampo.Diametro, 6, 40, "Varillas paralelas al lado Y.", Principal: true),
        new("sy", "Abajo, en Y cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("pt", "Pata (cm)", ClaseCampo.Centimetros, 5, 150, "Doblez de 90° en las puntas. 0 = varilla recta.", Cero: true, Principal: true),
        new("da", "Arriba Ø (mm)", ClaseCampo.Diametro, 6, 40, "Malla de arriba en las dos direcciones. 0 = sin malla.", Cero: true),
        new("sa", "Arriba cada (cm)", ClaseCampo.Centimetros, 5, 60),
    ];

    private static double Maxima(CuerpoArmado c) => Math.Min(300, 2 * c.Largo);

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        if (Math.Min(c.Ancho, c.Alto) < 2 * r.Recubrimiento + 100 || c.Largo < 2 * r.Recubrimiento + 40) return (null, "Es demasiado pequeña para el recubrimiento.");
        var x = Malla(1.8 * c.Largo, Maxima(c), 12, diametros, Quiza(e, "dx"));
        var y = Malla(1.8 * c.Largo, Maxima(c), 12, diametros, Quiza(e, "dy"));
        return (new Valores(("dx", x.D), ("sx", x.S), ("dy", y.D), ("sy", y.S), ("da", 0), ("sa", 20),
            ("pt", Math.Min(Cm(12 * Math.Max(x.D, y.D)), Math.Max(5, CmAbajo(c.Largo - 2 * r.Recubrimiento, 1))))).Con(e), null);
    }

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var avisos = new List<string>();
        foreach (var (eje, d, s) in new[] { ("X", v["dx"], v["sx"]), ("Y", v["dy"], v["sy"]) })
        {
            if (d <= 0 || s <= 0) return ["Faltan varillas."];
            var arriba = v["da"] > 0 ? ArmadoColumna.Area(v["da"]) / (v["sa"] * 10) : 0;
            var hay = (ArmadoColumna.Area(d) / (s * 10) + arriba) * 10;
            if (hay < 0.018 * c.Largo - 0.05) avisos.Add($"Poco acero en {eje}: {hay:0.0} cm² por metro; el mínimo es {0.018 * c.Largo:0.0}.");
            if (s * 10 > Maxima(c) + 0.5) avisos.Add($"Varillas en {eje} muy separadas: el máximo es {Maxima(c) / 10:0.#} cm.");
        }
        if (c.Largo - r.Recubrimiento - (v["dx"] + v["dy"]) / 2 < 150) avisos.Add("Zapata delgada: el acero de abajo necesita al menos 15 cm de peralte útil.");
        if (r.Recubrimiento < 74.5) avisos.Add("Recubrimiento menor de 7,5 cm: solo vale si se funde sobre un replantillo.");
        return avisos;
    }

    public override IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var (rec, dx, dy, da) = (r.Recubrimiento, v["dx"], v["dy"], v["da"]);
        if (dx <= 0 || dy <= 0 || v["sx"] < 3 || v["sy"] < 3 || (da > 0 && v["sa"] < 3) || c.Largo < 2 * rec + dx + dy + 2 * da) return [];
        if (Math.Min(c.Ancho, c.Alto) < 2 * rec + 100) return [];
        var b = new List<JuegoBarras>();
        void Capa(bool enX, double d, double s, double z, int haciaDentro, double retiro)
        {
            var (largo, ancho) = enX ? (c.Ancho, c.Alto) : (c.Alto, c.Ancho);
            var (n, tramo) = Filas(ancho - 2 * rec - d - 2 * retiro, s);
            if (n < 1) return;
            var pata = Math.Min(v["pt"] * 10, haciaDentro > 0 ? c.Largo - rec - z : z - rec);
            // Eje de la barra a lo largo de X o de Y; el resto se reparte en la otra dirección.
            P3 En(double t, double alto) => enX ? new(t, -tramo / 2, alto) : new(-tramo / 2, t, alto);
            var m = largo / 2 - rec - d / 2 - retiro;
            List<P3> p = [En(-m, z), En(m, z)];
            if (v["pt"] > 0 && pata >= 5 * d) p = [En(-m, z + haciaDentro * pata), .. p, En(m, z + haciaDentro * pata)];
            b.Add(new(d, p, enX ? new(0, 1, 0) : new(1, 0, 0), n, tramo));
        }
        Capa(true, dx, v["sx"], rec + dx / 2, 1, 0);
        Capa(false, dy, v["sy"], rec + dx + dy / 2, 1, 0);
        if (da <= 0) return b;
        var retirada = Math.Max(dx, dy) + 5;
        Capa(true, da, v["sa"], c.Largo - rec - da / 2, -1, retirada);
        Capa(false, da, v["sa"], c.Largo - rec - 1.5 * da, -1, retirada);
        return b;
    }

    public override string Resumen(CuerpoArmado c, Valores v) => $"X: Ø{v["dx"]:0.#} c/{v["sx"]:0.#}, Y: Ø{v["dy"]:0.#} c/{v["sy"]:0.#}";
}

public enum ClaseMalla { Losa, Cimentacion }

/// <summary>Losa maciza o losa de cimentación: cuatro capas de malla que siguen el contorno y los huecos.</summary>
public sealed class TipoMalla(ClaseMalla clase) : TipoArmado
{
    private readonly bool _cimentacion = clase == ClaseMalla.Cimentacion;
    public override string Clave => _cimentacion ? "losa de cimentación" : "losa";
    public override string Titulo => _cimentacion ? "Losas de cimentación" : "Losas macizas";
    public override bool MuestraLargo => false;
    public override ReglasArmado ReglasIniciales => new() { Recubrimiento = _cimentacion ? 75 : 20 };
    public override string Medidas(CuerpoArmado c) => $"{c.Alto / 10:0.#} cm de espesor, {c.Area:0.#} m²";

    public override IReadOnlyList<Campo> Campos { get; } =
    [
        new("d1", "Abajo, dirección 1 Ø (mm)", ClaseCampo.Diametro, 6, 40, "La dirección 1 es la del tramo de la losa.", Principal: true),
        new("s1", "Abajo, dirección 1 cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("d2", "Abajo, dirección 2 Ø (mm)", ClaseCampo.Diametro, 6, 40, Principal: true),
        new("s2", "Abajo, dirección 2 cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("d3", "Arriba, dirección 1 Ø (mm)", ClaseCampo.Diametro, 6, 40, "0 = sin malla arriba.", Cero: true, Principal: true),
        new("s3", "Arriba, dirección 1 cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("d4", "Arriba, dirección 2 Ø (mm)", ClaseCampo.Diametro, 6, 40, "0 = sin malla arriba.", Cero: true, Principal: true),
        new("s4", "Arriba, dirección 2 cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("g", "Gancho en los bordes (1 = sí, 0 = no)", ClaseCampo.Entero, 1, 1, "Gancho de 90° en el borde de la losa.", Cero: true),
    ];

    private static double Maxima(CuerpoArmado c) => Math.Min(300, 2 * c.Alto);

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        if (c.Alto < 2 * r.Recubrimiento + 25) return (null, "Es demasiado delgada para el recubrimiento.");
        var (fino, area) = (_cimentacion ? 12 : 10, (_cimentacion ? 0.9 : 1.8) * c.Alto);
        var m = new[] { "d1", "d2", "d3", "d4" }.Select(k => Malla(area, Maxima(c), fino, diametros, Quiza(e, k) is > 0 and var d ? d : null)).ToArray();
        return (new Valores(("d1", m[0].D), ("s1", m[0].S), ("d2", m[1].D), ("s2", m[1].S), ("d3", _cimentacion ? m[2].D : 0), ("s3", m[2].S),
            ("d4", _cimentacion ? m[3].D : 0), ("s4", m[3].S), ("g", _cimentacion ? 1 : 0)).Con(e), null);
    }

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var avisos = new List<string>();
        var capas = Mallas(c, r, v);
        if (capas.Count == 0) return ["Faltan varillas o no caben."];
        foreach (var principal in new[] { true, false })
        {
            var hay = capas.Where(m => m.Principal == principal).Sum(m => ArmadoColumna.Area(m.Diametro) / m.Separacion) * 10;
            if (hay < 0.018 * c.Alto - 0.05) avisos.Add($"Poco acero en la dirección {(principal ? 1 : 2)}: {hay:0.0} cm² por metro; el mínimo es {0.018 * c.Alto:0.0}.");
        }
        if (capas.Any(m => m.Separacion > Maxima(c) + 0.5)) avisos.Add($"Varillas muy separadas: el máximo es {Maxima(c) / 10:0.#} cm.");
        if (!_cimentacion && v["d3"] == 0 && v["d4"] == 0) avisos.Add("Sin acero arriba: revisa si hace falta sobre los apoyos.");
        return avisos;
    }

    public override IReadOnlyList<CapaMalla> Mallas(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        CapaMalla[] m = [new(false, true, v["d1"], v["s1"] * 10), new(false, false, v["d2"], v["s2"] * 10), new(true, true, v["d3"], v["s3"] * 10), new(true, false, v["d4"], v["s4"] * 10)];
        var puestas = m.Where(x => x.Diametro > 0).ToList();
        return puestas.Any(x => x.Separacion < 30) || c.Alto < 2 * r.Recubrimiento + puestas.Sum(x => x.Diametro) ? [] : puestas;
    }

    public override string Resumen(CuerpoArmado c, Valores v) => $"Abajo Ø{v["d1"]:0.#} c/{v["s1"]:0.#}" + (v["d3"] > 0 ? $", arriba Ø{v["d3"]:0.#} c/{v["s3"]:0.#}" : "");
}

/// <summary>Muro: malla vertical y horizontal en una o dos caras y arranques en la zapata.</summary>
public sealed class TipoMuro : TipoArmado
{
    public override string Clave => "muro";
    public override string Titulo => "Muros y cisternas";
    public override bool MuestraLargo => false;
    public override ReglasArmado ReglasIniciales => new() { Recubrimiento = 40 };
    public override string Medidas(CuerpoArmado c) => $"{c.Alto / 10:0.#} cm de espesor, {c.Ancho / 1000:0.00} × {c.Largo / 1000:0.00} m";

    public override IReadOnlyList<Campo> Campos { get; } =
    [
        new("dv", "Vertical Ø (mm)", ClaseCampo.Diametro, 6, 40, Principal: true),
        new("sv", "Vertical cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("dh", "Horizontal Ø (mm)", ClaseCampo.Diametro, 6, 40, Principal: true),
        new("sh", "Horizontal cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("cp", "Mallas (1 o 2)", ClaseCampo.Entero, 1, 2, "2 = una en cada cara; 1 = una en el centro.", Principal: true),
        new("tr", "Arranques: alto sobre la zapata (cm)", ClaseCampo.Centimetros, 20, 300, "Varillas que salen de la zapata y se traslapan con las verticales. 0 = sin arranques.", Cero: true),
        new("pz", "Arranques: pata en la zapata (cm)", ClaseCampo.Centimetros, 5, 150),
    ];

    private static double Maxima(CuerpoArmado c) => Math.Min(450, 3 * c.Alto);

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        if (c.Alto < 2 * r.Recubrimiento + 20) return (null, "Es demasiado delgado para el recubrimiento.");
        var capas = Dato(e, "cp", c.Alto > 249.5 || c.Alto > 2 * r.Recubrimiento + 100 ? 2 : 1);
        var v = Malla(2.5 * c.Alto / capas, Math.Min(300, Maxima(c)), 10, diametros, Quiza(e, "dv"));
        var h = Malla(2.5 * c.Alto / capas, Math.Min(300, Maxima(c)), 10, diametros, Quiza(e, "dh"));
        return (new Valores(("dv", v.D), ("sv", v.S), ("dh", h.D), ("sh", h.S), ("cp", capas), ("tr", Traslapo(r, v.D)), ("pz", Cm(12 * v.D))).Con(e), null);
    }

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        if (Mallas(c, r, v).Count == 0) return ["Faltan varillas o no caben."];
        var avisos = new List<string>();
        foreach (var (nombre, d, s) in new[] { ("vertical", v["dv"], v["sv"]), ("horizontal", v["dh"], v["sh"]) })
        {
            var hay = v["cp"] * ArmadoColumna.Area(d) / s;
            if (hay < 0.025 * c.Alto - 0.05) avisos.Add($"Poco acero {nombre}: {hay:0.0} cm² por metro; el mínimo es {0.025 * c.Alto:0.0}.");
            if (s * 10 > Maxima(c) + 0.5) avisos.Add($"Acero {nombre} muy separado: el máximo es {Maxima(c) / 10:0.#} cm.");
        }
        if (c.Alto > 250.5 && v["cp"] < 2) avisos.Add("Con más de 25 cm de espesor hacen falta dos mallas.");
        if (c.Zapata > 0 && v["tr"] + 1 < Traslapo(r, v["dv"])) avisos.Add(v["tr"] == 0 ? "Sin arranques en la zapata." : $"Arranques cortos: el mínimo es {Traslapo(r, v["dv"]):0} cm.");
        return avisos;
    }

    public override IReadOnlyList<CapaMalla> Mallas(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        if (v["dv"] <= 0 || v["dh"] <= 0 || v["sv"] < 3 || v["sh"] < 3 || c.Alto < 2 * r.Recubrimiento + v["cp"] * (v["dv"] + v["dh"])) return [];
        CapaMalla[] fuera = [new(true, true, v["dv"], v["sv"] * 10), new(true, false, v["dh"], v["sh"] * 10)];
        return v["cp"] < 2 ? fuera : [.. fuera, .. fuera.Select(m => m with { Arriba = false })];
    }

    public override IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        if (c.Zapata <= 160 || v["tr"] <= 0 || v["dv"] <= 0 || c.Ancho < 2 * r.Recubrimiento + 50) return [];
        var d = v["dv"];
        var (n, tramo) = Filas(c.Ancho - 2 * r.Recubrimiento - d, v["sv"]);
        var y = v["cp"] < 2 ? 0 : c.Alto / 2 - r.Recubrimiento - v["dh"] - d / 2;
        var fondo = -c.Zapata + 115;
        return [.. (v["cp"] < 2 ? new[] { 1 } : [1, -1]).Select(s => new JuegoBarras(d,
            [new(-tramo / 2, s * (y + v["pz"] * 10), fondo), new(-tramo / 2, s * y, fondo), new(-tramo / 2, s * y, v["tr"] * 10)], new(1, 0, 0), n, tramo))];
    }

    public override string Resumen(CuerpoArmado c, Valores v) => $"{v.N("cp")} malla(s): V Ø{v["dv"]:0.#} c/{v["sv"]:0.#}, H Ø{v["dh"]:0.#} c/{v["sh"]:0.#}";
}

/// <summary>Tramo recto de escalera de hormigón: varillas a lo largo por abajo, reparto a lo ancho y refuerzo arriba en las puntas.</summary>
public sealed class TipoEscalera : TipoArmado
{
    public override string Clave => "escalera";
    public override string Titulo => "Escaleras";
    public override ReglasArmado ReglasIniciales => new() { Recubrimiento = 20 };
    public override string Medidas(CuerpoArmado c) => $"{c.Ancho / 10:0.#} cm de ancho, losa de {c.Alto / 10:0.#} cm";

    public override IReadOnlyList<Campo> Campos { get; } =
    [
        new("dl", "A lo largo Ø (mm)", ClaseCampo.Diametro, 6, 40, "Varillas principales, por abajo.", Principal: true),
        new("sl", "A lo largo cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("dt", "A lo ancho Ø (mm)", ClaseCampo.Diametro, 6, 40, "Varillas de reparto.", Principal: true),
        new("st", "A lo ancho cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("da", "Arriba en las puntas Ø (mm)", ClaseCampo.Diametro, 6, 40, "0 = sin refuerzo arriba.", Cero: true, Principal: true),
        new("sa", "Arriba en las puntas cada (cm)", ClaseCampo.Centimetros, 5, 60, Principal: true),
        new("la", "Arriba en las puntas: largo (cm)", ClaseCampo.Centimetros, 10, 1000, "1/4 = un cuarto del tramo.", Fraccion: true, Principal: true),
    ];

    private static double Maxima(CuerpoArmado c) => Math.Min(300, 3 * c.Alto);

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        if (c.Alto < 2 * r.Recubrimiento + 30) return (null, "La losa de la escalera es demasiado delgada para el recubrimiento.");
        var l = Malla(1.8 * c.Alto, Math.Min(200, Maxima(c)), 12, diametros, Quiza(e, "dl"));
        var t = Malla(1.8 * c.Alto, Math.Min(250, Maxima(c)), 10, diametros, Quiza(e, "dt"));
        return (new Valores(("dl", l.D), ("sl", l.S), ("dt", t.D), ("st", t.S), ("da", l.D), ("sa", l.S), ("la", -0.25)).Con(e), null);
    }

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        if (Barras(c, r, v).Count == 0) return ["Faltan varillas o no caben."];
        var avisos = new List<string>();
        foreach (var (nombre, d, s) in new[] { ("a lo largo", v["dl"], v["sl"]), ("a lo ancho", v["dt"], v["st"]) })
        {
            if (ArmadoColumna.Area(d) / s < 0.018 * c.Alto - 0.05) avisos.Add($"Poco acero {nombre}: el mínimo es {0.018 * c.Alto:0.0} cm² por metro.");
            if (s * 10 > Maxima(c) + 0.5) avisos.Add($"Varillas {nombre} muy separadas: el máximo es {Maxima(c) / 10:0.#} cm.");
        }
        return avisos;
    }

    public override IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var (rec, dl, dt, da) = (r.Recubrimiento, v["dl"], v["dt"], v["da"]);
        if (dl <= 0 || dt <= 0 || v["sl"] < 3 || v["st"] < 3 || (da > 0 && v["sa"] < 3) || c.Alto < 2 * rec + dl + dt + da || c.Largo < 4 * rec + 200) return [];
        var b = new List<JuegoBarras>();
        void Largas(double d, double s, double y, double z0, double z1)
        {
            var (n, tramo) = Filas(c.Ancho - 2 * rec - d, s);
            if (n > 0 && z1 - z0 > 100) b.Add(new(d, [new(-tramo / 2, y, z0), new(-tramo / 2, y, z1)], new(1, 0, 0), n, tramo));
        }
        Largas(dl, v["sl"], -c.Alto / 2 + rec + dl / 2, rec, c.Largo - rec);
        var (nt, largo) = Filas(c.Largo - 2 * rec - dt, v["st"]);
        var (yt, mitad) = (-c.Alto / 2 + rec + dl + dt / 2, c.Ancho / 2 - rec);
        b.Add(new(dt, [new(-mitad, yt, rec + dt / 2), new(mitad, yt, rec + dt / 2)], new(0, 0, 1), nt, largo));
        if (da <= 0) return b;
        var punta = Largo(v["la"], c.Largo);
        Largas(da, v["sa"], c.Alto / 2 - rec - da / 2, rec, rec + punta);
        Largas(da, v["sa"], c.Alto / 2 - rec - da / 2, c.Largo - rec - punta, c.Largo - rec);
        return b;
    }

    public override string Resumen(CuerpoArmado c, Valores v) => $"Ø{v["dl"]:0.#} c/{v["sl"]:0.#} a lo largo, Ø{v["dt"]:0.#} c/{v["st"]:0.#} a lo ancho";
}
