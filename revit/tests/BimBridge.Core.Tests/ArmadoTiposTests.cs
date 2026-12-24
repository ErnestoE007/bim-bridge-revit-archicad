using Xunit;

namespace BimBridge.Core.Tests;

public class ArmadoTiposTests
{
    private static readonly IReadOnlyList<double> Diametros = CalculoArmado.DiametrosComerciales;
    private static readonly Dictionary<string, double> Nada = [];
    private static TipoArmado T(string clave) => TipoArmado.Todos.Single(t => t.Clave == clave);

    internal static CuerpoArmado Cuerpo(TipoArmado t) => t.Clave switch
    {
        "columna" => new(300, 300, 3000) { Zapata = 250, LargoArriba = 3000 },
        "columna redonda" => new(450, 450, 3000) { Redondo = true, Zapata = 400 },
        "viga" => new(300, 400, 18850) { Apoyos = [new(0, 300), new(5000, 5300), new(10000, 10300), new(17000, 17300)] },
        "nervio" => new(100, 200, 4200),
        "zapata" => new(1200, 1500, 250),
        "losa" => new(4000, 150, 5000) { Area = 20 },
        "losa de cimentación" => new(8000, 400, 8000) { Area = 64 },
        "muro" => new(4000, 200, 2500) { Area = 10, Zapata = 300 },
        "escalera" => new(1200, 150, 4000),
        _ => throw new ArgumentOutOfRangeException(t.Clave),
    };

    public static TheoryData<string> Claves => [.. TipoArmado.Todos.Select(t => t.Clave)];

    [Theory]
    [MemberData(nameof(Claves))]
    public void La_propuesta_cumple_y_todas_las_barras_quedan_bien_puestas(string clave)
    {
        var t = T(clave);
        var (c, r) = (Cuerpo(t), t.ReglasIniciales);
        var (v, motivo) = t.Proponer(c, r, Diametros, Nada);
        Assert.Null(motivo);
        var avisos = t.Revisar(c, r, v!);
        Assert.All(avisos, a => Assert.StartsWith("Sin acero arriba", a));
        Assert.True(t.SePuedeDibujar(c, r, v!));
        Assert.True(t.Peso(c, r, v!) > 0);
        foreach (var b in t.Barras(c, r, v!)) Comprobar(t, c, b);
    }

    /// <summary>El reparto es unitario y perpendicular a la barra, y nada sale del hormigón salvo empalmes y arranques.</summary>
    private static void Comprobar(TipoArmado t, CuerpoArmado c, JuegoBarras b)
    {
        Assert.True(b.Cantidad >= 1 && (b.Cantidad == 1 || b.Tramo > 0));
        Assert.Equal(1, b.Reparto.Norma, 6);
        foreach (var (p, q) in b.Puntos.Zip(b.Puntos.Skip(1)))
        {
            var d = q - p;
            Assert.True(d.Norma > 40, $"tramo de {d.Norma} mm");
            Assert.Equal(0, (d.X * b.Reparto.X + d.Y * b.Reparto.Y + d.Z * b.Reparto.Z) / d.Norma, 6);
        }
        var (x, y, z0) = t is TipoZapata ? (c.Ancho / 2, c.Alto / 2, 0.0) : (c.Ancho / 2, c.Alto / 2, -c.Zapata);
        foreach (var p in b.Puntos.Concat(b.Puntos.Select(p => p + b.Tramo * b.Reparto)))
        {
            // Las patas de los arranques salen hacia los lados dentro de la zapata.
            if (p.Z > 0) Assert.True(Math.Abs(p.X) <= x - b.Diametro / 2 && Math.Abs(p.Y) <= y - b.Diametro / 2, $"{t.Clave}: {p}");
            Assert.True(p.Z > z0 && (c.LargoArriba > 0 || p.Z < c.Largo), $"{t.Clave}: {p}");
        }
    }

    [Theory]
    [MemberData(nameof(Claves))]
    public void Todo_campo_se_puede_elegir_y_ninguno_se_cambia_solo(string clave)
    {
        var t = T(clave);
        var (c, r) = (Cuerpo(t), t.ReglasIniciales);
        foreach (var campo in t.Campos)
        {
            var valor = campo.Clase switch { ClaseCampo.Diametro => 12.0, ClaseCampo.Entero => Math.Clamp(3, campo.Minimo, campo.Maximo), _ => Math.Clamp(17.5, campo.Minimo, campo.Maximo) };
            foreach (var x in campo.Cero ? [valor, 0] : new[] { valor })
            {
                var (v, motivo) = t.Proponer(c, r, Diametros, new Dictionary<string, double> { [campo.Clave] = x });
                Assert.True(v is not null, $"{campo.Clave} = {x}: {motivo}");
                Assert.Equal(x, v![campo.Clave]);
                foreach (var b in t.Barras(c, r, v)) Comprobar(t, c, b);
            }
        }
    }

    [Fact]
    public void Viga_calculada_a_mano()
    {
        var t = T("viga");
        var (c, r) = (Cuerpo(t), t.ReglasIniciales);
        var v = t.Proponer(c, r, Diametros, new Dictionary<string, double> { ["ds"] = 14, ["di"] = 14 }).Valores!;
        // As mínimo = 1,4/420·300·(400−40−10−6) = 344 mm² → 3 Ø14 (462); d/4 = 343/4 = 85,8 → 7,5 cm; d/2 = 171 → 15 cm; 2h = 80 cm.
        Assert.Equal((3, 3, 7.5, 15, 80), (v.N("ns"), v.N("ni"), v["sx"], v["sc"], v["lx"]));
        var barras = t.Barras(c, r, v);
        // 18,77 m con varillas de 12 m: dos piezas arriba y dos abajo, montadas el traslapo.
        var largas = barras.Where(b => !b.Ganchos).ToList();
        Assert.Equal(4, largas.Count);
        Assert.Equal(largas[0].Puntos[^1].Z - largas[1].Puntos[0].Z, v["tr"] * 10, 3);
        // El corte de arriba cae en el centro de una luz: (5300 + 10000)/2 = 7650.
        Assert.Equal(7650, (largas[0].Puntos[^1].Z + largas[1].Puntos[0].Z) / 2, 3);
        // Ningún estribo dentro de una columna.
        foreach (var e in barras.Where(b => b.Ganchos))
        for (var i = 0; i < e.Cantidad; i++)
        {
            var z = e.Puntos[0].Z + (e.Cantidad > 1 ? i * e.Tramo / (e.Cantidad - 1) : 0);
            Assert.DoesNotContain(c.Apoyos, a => z > a.Inicio && z < a.Fin);
        }
    }

    [Fact]
    public void Los_refuerzos_de_viga_llegan_a_la_fraccion_de_la_luz()
    {
        var t = T("viga");
        var (c, r) = (Cuerpo(t) with { Largo = 10300, Apoyos = [new(0, 300), new(5000, 5300), new(10000, 10300)] }, t.ReglasIniciales);
        var v = t.Proponer(c, r, Diametros, new Dictionary<string, double> { ["nas"] = 2, ["nai"] = 1, ["las"] = -1.0 / 3, ["xai"] = 50 }).Valores!;
        var b = t.Barras(c, r, v).Where(x => !x.Ganchos).ToList();
        // Luces libres de 4,70 m: sobre el apoyo del medio, 4700/3 a cada lado.
        var medio = b.Single(x => x.Cantidad == 2 && Math.Abs(x.Puntos[0].Z - (5000 - 4700 / 3.0)) < 0.1);
        Assert.Equal(5300 + 4700 / 3.0, medio.Puntos[^1].Z, 3);
        Assert.Contains(b, x => x.Cantidad == 1 && Math.Abs(x.Puntos[0].Z - 800) < 0.1 && Math.Abs(x.Puntos[^1].Z - 4500) < 0.1);
    }

    [Fact]
    public void Las_varillas_de_columna_empalman_con_las_del_piso_siguiente()
    {
        var t = T("columna");
        var (abajo, arriba) = (new CuerpoArmado(300, 300, 1250) { Zapata = 250, LargoArriba = 3000 }, new CuerpoArmado(300, 300, 3000) { SigueAbajo = true });
        var v = t.Proponer(abajo, new(), Diametros, Nada).Valores!;
        var fin = t.Barras(abajo, new(), v)[0].Puntos[^1].Z - abajo.Largo;
        var inicio = t.Barras(arriba, new(), v)[0].Puntos[0].Z;
        Assert.Equal(750, inicio, 3);
        Assert.Equal(v["tr"] * 10, fin - inicio, 3);
        // La pata queda encima de la malla de la zapata.
        Assert.Equal(-135, t.Barras(abajo, new(), v)[0].Puntos[0].Z, 3);
    }

    [Fact]
    public void Zapata_de_Casa_Larrea()
    {
        var t = T("zapata");
        var c = new CuerpoArmado(1200, 1200, 250);
        var v = t.Proponer(c, t.ReglasIniciales, Diametros, new Dictionary<string, double> { ["dx"] = 14, ["dy"] = 14, ["sx"] = 15, ["sy"] = 15 }).Valores!;
        var b = t.Barras(c, t.ReglasIniciales, v);
        // 1200 − 150 − 14 = 1036 entre ejes extremos: 7 huecos de 148 → 8 varillas en cada dirección.
        Assert.Equal([8, 8], b.Select(x => x.Cantidad));
        Assert.All(b, x => Assert.Equal(4, x.Puntos.Count));
        Assert.Empty(t.Revisar(c, t.ReglasIniciales, v));
    }

    [Fact]
    public void Lo_que_no_cabe_no_se_dibuja_y_se_explica()
    {
        foreach (var t in TipoArmado.Todos)
        {
            var (v, motivo) = t.Proponer(new(40, 40, 40), t.ReglasIniciales, Diametros, Nada);
            Assert.True(v is null && motivo is { Length: > 10 }, t.Clave);
        }
    }

    [Fact]
    public void En_una_viga_corta_los_refuerzos_de_los_apoyos_no_se_repiten()
    {
        var t = T("viga");
        var c = new CuerpoArmado(300, 400, 1500) { Apoyos = [new(0, 300), new(1200, 1500)] };
        IReadOnlyList<JuegoBarras> Con(double refuerzo) => t.Barras(c, t.ReglasIniciales,
            t.Proponer(c, t.ReglasIniciales, Diametros, new Dictionary<string, double> { ["nas"] = refuerzo, ["las"] = 100 }).Valores!);
        Assert.Equal(Con(0).Count + 1, Con(2).Count);
    }

    [Fact]
    public void Ninguna_varilla_de_viga_pasa_del_largo_comercial()
    {
        var t = T("viga");
        var (c, r) = (Cuerpo(t), t.ReglasIniciales);
        var v = t.Proponer(c, r, Diametros, new Dictionary<string, double> { ["np"] = 1, ["dp"] = 10 }).Valores!;
        Assert.All(t.Barras(c, r, v).Where(b => !b.Cerrado), b => Assert.True(b.Puntos.Zip(b.Puntos.Skip(1)).Sum(x => (x.Second - x.First).Norma) <= r.LargoVarilla + 1));
    }
}
