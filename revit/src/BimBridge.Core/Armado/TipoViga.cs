namespace BimBridge.Core;

/// <summary>
/// Vigas, riostras y nervios de losa: varillas corridas arriba y abajo con pata de 90° en las puntas, refuerzos sobre los
/// apoyos y en el centro de cada luz, varillas de piel y estribos por zonas en cada luz.
/// </summary>
public sealed class TipoViga(bool nervio) : TipoArmado
{
    public override string Clave => nervio ? "nervio" : "viga";
    public override string Titulo => nervio ? "Nervios de losa" : "Vigas y riostras";
    public override ReglasArmado ReglasIniciales => new() { Recubrimiento = nervio ? 20 : 40 };

    public override IReadOnlyList<Campo> Campos { get; } =
    [
        new("ns", "Arriba: varillas", ClaseCampo.Entero, 1, 12, "Varillas que corren por arriba de punta a punta.", Principal: true),
        new("ds", "Arriba Ø (mm)", ClaseCampo.Diametro, 6, 40, Principal: true),
        new("ni", "Abajo: varillas", ClaseCampo.Entero, 1, 12, "Varillas que corren por abajo de punta a punta.", Principal: true),
        new("di", "Abajo Ø (mm)", ClaseCampo.Diametro, 6, 40, Principal: true),
        new("de", "Estribo Ø (mm)", ClaseCampo.Diametro, 5, 25, "0 = sin estribos (solo nervios).", Cero: nervio, Principal: true),
        new("sx", "Extremos, cada (cm)", ClaseCampo.Centimetros, 3, 60, "Separación de los estribos junto a los apoyos.", Principal: true),
        new("sc", "Centro, cada (cm)", ClaseCampo.Centimetros, 3, 60, "Separación de los estribos en el medio de la luz.", Principal: true),
        new("lx", "Largo de cada extremo (cm)", ClaseCampo.Centimetros, 1, 2000, "1/3 reparte cada luz en tres partes iguales.", Cero: true, Fraccion: true, Principal: true),
        new("nr", "Ramas del estribo", ClaseCampo.Entero, 1, 8, "2 = un estribo cerrado; más de 2 añade ganchos por dentro; 1 = solo un gancho en el centro."),
        new("nas", "Refuerzo en apoyos: varillas", ClaseCampo.Entero, 1, 12, "Varillas de más arriba, sobre cada apoyo. 0 = ninguna.", Cero: true),
        new("das", "Refuerzo en apoyos Ø (mm)", ClaseCampo.Diametro, 6, 40),
        new("las", "Refuerzo en apoyos: largo a cada lado (cm)", ClaseCampo.Centimetros, 10, 1000, "1/3 = un tercio de la luz libre.", Fraccion: true),
        new("nai", "Refuerzo en el centro: varillas", ClaseCampo.Entero, 1, 12, "Varillas de más abajo, en el centro de cada luz. 0 = ninguna.", Cero: true),
        new("dai", "Refuerzo en el centro Ø (mm)", ClaseCampo.Diametro, 6, 40),
        new("xai", "Refuerzo en el centro: empieza a (cm) del apoyo", ClaseCampo.Centimetros, 5, 1000, "1/6 = un sexto de la luz libre.", Cero: true, Fraccion: true),
        new("np", "Varillas de piel por cara", ClaseCampo.Entero, 1, 8, "Varillas a media altura en vigas altas. 0 = ninguna.", Cero: true),
        new("dp", "Piel Ø (mm)", ClaseCampo.Diametro, 6, 25),
        new("pt", "Pata en las puntas (cm)", ClaseCampo.Centimetros, 5, 150, "Doblez de 90° en las dos puntas. 0 = varilla recta.", Cero: true),
        new("tr", "Traslapo (cm)", ClaseCampo.Centimetros, 20, 300, "Solo se usa si la viga es más larga que la varilla."),
    ];

    private const double Junto = 25;
    private double EstriboMinimo(ReglasArmado r) => nervio ? 6 : r.DiametroEstriboMinimo;
    private static double Util(CuerpoArmado c, ReglasArmado r, double d, double de) => c.Alto - r.Recubrimiento - de - d / 2;
    private static double Interior(CuerpoArmado c, ReglasArmado r, double de) => c.Ancho - 2 * (r.Recubrimiento + de);
    private static double Minima(CuerpoArmado c, ReglasArmado r, double d, double de) =>
        Math.Max(0.25 * Math.Sqrt(r.Fc), 1.4) / r.Fy * c.Ancho * Util(c, r, d, de);

    private (double Extremos, double Centro, double Largo) Estribado(CuerpoArmado c, ReglasArmado r, double d, double de)
    {
        var util = Util(c, r, d, de);
        return nervio ? (Math.Min(util / 2, 600), Math.Min(util / 2, 600), 0) : (Math.Min(util / 4, Math.Min(6 * d, 150)), Math.Min(util / 2, 600), 2 * c.Alto);
    }

    public override (Valores?, string?) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> e)
    {
        var de = Dato(e, "de", nervio ? 0 : diametros.Where(x => x >= EstriboMinimo(r) - 0.5).DefaultIfEmpty(EstriboMinimo(r)).Min());
        var (interior, minimo, fino) = (Interior(c, r, de), nervio ? 1 : 2, nervio ? 10 : 12);
        var area = Minima(c, r, fino, de);
        if (interior < fino) return (null, "Es demasiado estrecha para el recubrimiento.");
        var arriba = Varillas(area, minimo, interior, diametros, fino, Quiza(e, "ns"), Quiza(e, "ds"));
        var abajo = Varillas(area, minimo, interior, diametros, fino, Quiza(e, "ni"), Quiza(e, "di"));
        if (arriba is not { } s || abajo is not { } i) return (null, "Ninguna combinación de las varillas disponibles cabe: revisa sección y recubrimiento.");
        var (sx, sc, lx) = Estribado(c, r, Math.Min(s.D, i.D), de);
        var piel = c.Alto > 900 ? Math.Ceiling((c.Alto - 200) / 300) - 1 : 0;
        return (new Valores(("ns", s.N), ("ds", s.D), ("ni", i.N), ("di", i.D), ("de", de), ("sx", Math.Max(5, CmAbajo(sx, 2.5))),
            ("sc", Math.Max(5, CmAbajo(sc, 2.5))), ("lx", Cm(lx)), ("nr", nervio && interior < 70 ? 1 : 2), ("nas", 0), ("das", s.D), ("las", -1.0 / 3),
            ("nai", 0), ("dai", i.D), ("xai", -1.0 / 6), ("np", piel), ("dp", 10), ("pt", Cm(12 * Math.Max(s.D, i.D))), ("tr", Traslapo(r, Math.Max(s.D, i.D)))).Con(e), null);
    }

    public override IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var avisos = new List<string>();
        var de = v["de"];
        var interior = Interior(c, r, de);
        foreach (var (lado, n, d, nMas, dMas) in new[] { ("arriba", v.N("ns"), v["ds"], v.N("nas"), v["das"]), ("abajo", v.N("ni"), v["di"], v.N("nai"), v["dai"]) })
        {
            if (n < 1 || d <= 0) return ["Faltan varillas."];
            var util = Util(c, r, d, de);
            if (util <= 0 || interior < d) return ["Es demasiado pequeña para el recubrimiento."];
            var (area, minima) = (n * ArmadoColumna.Area(d), Minima(c, r, d, de));
            var total = area + nMas * ArmadoColumna.Area(dMas);
            if (!nervio && n < 2) avisos.Add($"Hacen falta al menos 2 varillas {lado}.");
            if (area < minima - 1) avisos.Add($"Poco acero {lado}: {area / 100:0.0} cm²; el mínimo es {minima / 100:0.0}.");
            if (total > 0.025 * c.Ancho * util) avisos.Add($"Demasiado acero {lado}: {total / (c.Ancho * util):P1}; el máximo es {0.025:P1}.");
            if (n > 1 && (interior - n * d) / (n - 1) < Math.Max(Junto, d) - 0.5) avisos.Add($"Las varillas de {lado} no caben en una capa.");
        }
        var fina = Math.Min(v["ds"], v["di"]);
        if (de > 0)
        {
            var (sx, sc, lx) = Estribado(c, r, fina, de);
            if (de < EstriboMinimo(r) - 0.5) avisos.Add($"Estribo fino: el mínimo es {EstriboMinimo(r):0} mm.");
            if (v["sx"] * 10 > sx + 0.5) avisos.Add($"Estribos de los extremos muy separados: el máximo es {sx / 10:0.#} cm.");
            if (v["sc"] * 10 > sc + 0.5) avisos.Add($"Estribos del centro muy separados: el máximo es {sc / 10:0.#} cm.");
            if (lx > 0 && Luces(c).Any(l => Largo(v["lx"], l.Fin - l.Inicio) < Math.Min(lx, (l.Fin - l.Inicio) / 2) - 1))
                avisos.Add($"Zona de estribos juntos corta: el mínimo es {lx / 10:0.#} cm junto a cada apoyo.");
        }
        if (!nervio && (c.Ancho < 249.5 || c.Ancho < 0.3 * c.Alto - 0.5)) avisos.Add("Muy estrecha: el mínimo sismorresistente es 25 cm y 0,3 veces la altura.");
        if (nervio && (c.Ancho < 99.5 || c.Alto > 3.5 * c.Ancho + 0.5)) avisos.Add("Un nervio debe tener al menos 10 cm de ancho y no más de 3,5 veces esa altura.");
        if (v["pt"] > 0 && v["pt"] * 10 < 12 * Math.Max(v["ds"], v["di"]) - 1) avisos.Add($"Pata corta: el mínimo es {Cm(12 * Math.Max(v["ds"], v["di"]), 1):0} cm.");
        if (c.Largo - 2 * r.Recubrimiento > r.LargoVarilla && v["tr"] + 1 < Traslapo(r, Math.Max(v["ds"], v["di"])))
            avisos.Add($"Traslapo corto: el mínimo es {Traslapo(r, Math.Max(v["ds"], v["di"])):0} cm.");
        if (c.Alto > 900 && v["np"] == 0) avisos.Add("Con más de 90 cm de altura hacen falta varillas de piel.");
        return avisos;
    }

    private sealed record Luz(double Inicio, double Fin, bool Volado);

    private static IReadOnlyList<Apoyo> Apoyos(CuerpoArmado c) => c.Apoyos.Count > 0 ? c.Apoyos : [new(0, 0), new(c.Largo, c.Largo)];

    /// <summary>Luces libres entre apoyos; las de los extremos sin apoyo son volados.</summary>
    private static IReadOnlyList<Luz> Luces(CuerpoArmado c)
    {
        var a = Apoyos(c);
        var l = new List<Luz> { new(0, a[0].Inicio, true) };
        l.AddRange(a.Zip(a.Skip(1), (p, q) => new Luz(p.Fin, q.Inicio, false)));
        l.Add(new(a[^1].Fin, c.Largo, true));
        return [.. l.Where(x => x.Fin - x.Inicio > 2 * CalculoArmado.PrimerEstribo)];
    }

    /// <summary>Parte una varilla más larga que la comercial; cada corte cae en el último sitio bueno que alcance.</summary>
    internal static IReadOnlyList<(double Inicio, double Fin)> Partir(double inicio, double fin, double comercial, double traslapo, IReadOnlyList<double> buenos)
    {
        var tramos = new List<(double, double)>();
        while (fin - inicio > comercial && comercial > 2 * traslapo)
        {
            var hasta = inicio + comercial;
            var corte = buenos.Where(x => x + traslapo / 2 <= hasta && x - traslapo / 2 > inicio + traslapo).Select(x => x + traslapo / 2).DefaultIfEmpty(hasta).Max();
            tramos.Add((inicio, corte));
            inicio = corte - traslapo;
        }
        tramos.Add((inicio, fin));
        return tramos;
    }

    public override IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v)
    {
        var (de, rec) = (v["de"], r.Recubrimiento);
        var interior = Interior(c, r, de);
        double[] usados = [v["ds"], v["di"], .. v["nas"] > 0 ? [v["das"]] : Array.Empty<double>(), .. v["nai"] > 0 ? [v["dai"]] : Array.Empty<double>()];
        if (v.N("ns") < 1 || v.N("ni") < 1 || usados.Any(d => d <= 0 || d > interior || 2 * d > c.Alto - 2 * (rec + de)) || (de > 0 && (v["sx"] < 3 || v["sc"] < 3))) return [];
        if (c.Largo < 2 * rec + 100) return [];
        var x1 = new P3(1, 0, 0);
        var b = new List<JuegoBarras>();
        var luces = Luces(c);
        var traslapo = v["tr"] * 10;

        // signo: +1 cara de arriba, −1 cara de abajo. La pata siempre va hacia dentro de la viga.
        void Fila(int signo, double d, int n, double ancho, double z0, double z1, bool pata0, bool pata1, double profundidad, double corrida = 0)
        {
            if (n < 1 || z1 - z0 < 100) return;
            var y = signo * (c.Alto / 2 - rec - de - d / 2 - profundidad);
            var disponible = c.Alto - 2 * (rec + de) - d - profundidad;
            var largo = Math.Min(v["pt"] * 10, disponible);
            var dobla = v["pt"] > 0 && largo >= 5 * d;
            // Las de abajo doblan un poco antes para no chocar con las patas de arriba.
            var retiro = signo < 0 ? v["ds"] + 5 : 0;
            var p = new List<P3>();
            var xs = Reparto(ancho - d, n);
            P3 En(double alto, double z) => new(xs[0] + corrida, alto, z);
            var (a0, a1) = (pata0 && dobla ? z0 + retiro : z0, pata1 && dobla ? z1 - retiro : z1);
            if (pata0 && dobla) p.Add(En(y - signo * largo, a0));
            p.AddRange([En(y, a0), En(y, a1)]);
            if (pata1 && dobla) p.Add(En(y - signo * largo, a1));
            b.Add(new(d, p, x1, n, xs[^1] - xs[0]));
        }

        void Corridas(int signo, double d, int n, IReadOnlyList<double> buenos)
        {
            var tramos = Partir(rec, c.Largo - rec, r.LargoVarilla, traslapo, buenos);
            // Las piezas alternas se corren un diámetro hacia dentro para que las traslapadas queden una junto a otra.
            for (var i = 0; i < tramos.Count; i++)
                Fila(signo, d, n, i % 2 == 0 || n < 2 ? interior : interior - 2 * d, tramos[i].Inicio, tramos[i].Fin, i == 0, i == tramos.Count - 1, 0, n < 2 && i % 2 == 1 ? d : 0);
        }

        Corridas(1, v["ds"], v.N("ns"), [.. luces.Where(l => !l.Volado).Select(l => (l.Inicio + l.Fin) / 2)]);
        // Abajo, fuera de la zona de dos alturas junto al apoyo y lejos del centro de la luz.
        Corridas(-1, v["di"], v.N("ni"), [.. luces.Where(l => !l.Volado).Select(l => Math.Min(l.Inicio + 2 * c.Alto + traslapo / 2, (l.Inicio + l.Fin) / 2))]);

        // Refuerzos: en una segunda capa, para que las corridas no se muevan.
        var libre = Math.Max(Junto, v["ds"]);
        if (v["nas"] > 0)
        {
            var refuerzos = new List<(double Z0, double Z1)>();
            foreach (var a in Apoyos(c))
            {
                var izquierda = luces.LastOrDefault(l => l.Fin <= a.Inicio + 1);
                var derecha = luces.FirstOrDefault(l => l.Inicio >= a.Fin - 1);
                var z0 = izquierda is null || izquierda.Volado ? rec : Math.Max(rec, a.Inicio - Largo(v["las"], izquierda.Fin - izquierda.Inicio));
                var z1 = derecha is null || derecha.Volado ? c.Largo - rec : Math.Min(c.Largo - rec, a.Fin + Largo(v["las"], derecha.Fin - derecha.Inicio));
                // En luces cortas los refuerzos de dos apoyos se pisan: va una sola varilla de lado a lado.
                if (refuerzos.Count > 0 && z0 <= refuerzos[^1].Z1) refuerzos[^1] = (refuerzos[^1].Z0, Math.Max(z1, refuerzos[^1].Z1));
                else refuerzos.Add((z0, z1));
            }
            foreach (var (z0, z1) in refuerzos)
                Fila(1, v["das"], v.N("nas"), interior, z0 + (z0 <= rec ? v["ds"] + 5 : 0), z1 - (z1 >= c.Largo - rec ? v["ds"] + 5 : 0), z0 <= rec, z1 >= c.Largo - rec, v["ds"] + libre);
        }
        if (v["nai"] > 0)
            foreach (var l in luces.Where(l => !l.Volado))
            {
                var x = Largo(v["xai"], l.Fin - l.Inicio);
                Fila(-1, v["dai"], v.N("nai"), interior, l.Inicio + x, l.Fin - x, false, false, v["di"] + libre);
            }
        if (v["np"] > 0 && v["dp"] > 0)
        {
            var tramos = Partir(rec, c.Largo - rec, r.LargoVarilla, traslapo, [.. luces.Where(l => !l.Volado).Select(l => (l.Inicio + l.Fin) / 2)]);
            foreach (var y in Reparto(c.Alto - 2 * (rec + de) - v["ds"], v.N("np") + 2).Skip(1).SkipLast(1))
            for (var i = 0; i < tramos.Count; i++)
            {
                var ancho = interior - v["dp"] - (i % 2 == 0 ? 0 : 2 * v["dp"]);
                b.Add(new(v["dp"], [new(-ancho / 2, y, tramos[i].Inicio), new(-ancho / 2, y, tramos[i].Fin)], x1, 2, ancho));
            }
        }

        if (de <= 0) return b;
        var (mx, my) = (c.Ancho / 2 - rec - de / 2, c.Alto / 2 - rec - de / 2);
        var ramas = Math.Max(1, v.N("nr"));
        foreach (var l in luces)
        foreach (var t in CalculoArmado.Tramos(l.Fin - l.Inicio, v["sx"] * 10, v["sc"] * 10, Largo(v["lx"], l.Fin - l.Inicio)))
        {
            var (z, tramo, eje) = (l.Inicio + t.Inicio, t.Fin - t.Inicio, new P3(0, 0, 1));
            if (ramas > 1) b.Add(new(de, [new(-mx, my, z), new(-mx, -my, z), new(mx, -my, z), new(mx, my, z)], eje, t.Cantidad, tramo) { Cerrado = true, Ganchos = true });
            foreach (var x in ramas == 1 ? [0] : Reparto(2 * mx, ramas).Skip(1).SkipLast(1))
                b.Add(new(de, [new(x, -my, z + de), new(x, my, z + de)], eje, t.Cantidad, tramo) { Ganchos = true });
        }
        return b;
    }

    public override string Resumen(CuerpoArmado c, Valores v) => $"{v.N("ns")} Ø{v["ds"]:0.#} arriba, {v.N("ni")} Ø{v["di"]:0.#} abajo";
}
