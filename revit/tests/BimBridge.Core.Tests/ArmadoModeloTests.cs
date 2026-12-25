using BimBridge.Core.Interfaz;
using Xunit;

namespace BimBridge.Core.Tests;

public class ArmadoModeloTests
{
    private static readonly TipoArmado Columna = TipoArmado.Todos[0];
    private static readonly TipoArmado Viga = TipoArmado.Todos.Single(t => t.Clave == "viga");

    private static ArmadoModelo Modelo(params ElementoLeido[] e) => new(e, CalculoArmado.DiametrosComerciales, []);
    private static ElementoLeido Col(long id, double b, double h, double largo) => new(id, Columna, "C", new(b, h, largo));

    [Fact]
    public void Agrupa_los_iguales_y_no_marca_los_armados_a_mano()
    {
        var m = Modelo(Col(1, 400, 400, 3000), Col(2, 400, 400, 3001), Col(3, 400, 400, 4000), Col(4, 400, 400, 3000) with { Ajena = true },
            new(5, Viga, "V", new(300, 400, 5000)), new(6, Viga, "V", new(300, 400, 8000)));
        Assert.Equal(2, m.Grupos.Count);
        Assert.Equal(3, m.Grupos[0].Filas.Count);
        // Las vigas de distinto largo van juntas: el armado se da por sección.
        Assert.Equal("30 × 40 cm, 5.00 a 8.00 m", m.Grupos[1].Filas.Single().Medidas.Replace(',', '.').Replace("cm.", "cm,"));
        var ajena = m.Grupos[0].Filas.Single(f => f.Ajena);
        Assert.False(ajena.Marcada);
        m.Grupos[0].MarcarTodas();
        m.Grupos[0].MarcarTodas();
        Assert.False(ajena.Marcada);
        Assert.Equal(0, m.Reemplazos);
        ajena.Marcada = true;
        Assert.Equal(1, m.Reemplazos);
        Assert.StartsWith("Se borrará el acero", ajena.Estado);
    }

    [Fact]
    public void Lo_escrito_a_mano_sobrevive_a_cambiar_el_hormigon_y_se_repone_al_proponer()
    {
        var m = Modelo(Col(1, 400, 400, 3000));
        var f = m.Grupos[0].Filas[0];
        Assert.False(f.Falta);
        f["nx"] = "5";
        m.Fc = 28;
        Assert.Equal("5", f["nx"]);
        m.Grupos[0].Proponer();
        Assert.NotEqual("5", f["nx"]);
        Assert.False(f.Falta);
        Assert.Throws<ArgumentException>(() => m.Fc = -1);
        Assert.Throws<ArgumentException>(() => f["sc"] = "0");
    }

    [Fact]
    public void Lo_elegido_arriba_pasa_a_las_filas_marcadas_y_solo_recalcula_lo_demas()
    {
        var m = Modelo(Col(1, 300, 450, 3200));
        var g = m.Grupos[0];
        var f = g.Filas[0];
        CampoElegible C(string k) => g.Elegibles.Single(c => c.Campo.Clave == k);
        C("d").Texto = "20";
        Assert.Equal("20", f["d"]);
        f["nx"] = "3";
        C("sx").Texto = "10";
        C("sc").Texto = "20";
        C("lx").Texto = "1/3";
        Assert.Equal(("3", "10", "20", "1/3"), (f["nx"], f["sx"], f["sc"], f["lx"]));
        // Pasa de lo que pide ACI: avisa, pero deja armar.
        Assert.True(f.Falta);
        Assert.True(m.PuedeArmar);
        C("de").Texto = "8";
        Assert.Equal(("20", "8", "10", "20", "1/3"), (f["d"], f["de"], f["sx"], f["sc"], f["lx"]));
        C("sc").Texto = Campo.Automatico;
        Assert.True(f.Valores!["sc"] <= 15);
        Assert.Throws<ArgumentException>(() => C("sc").Texto = "mucho");
        Assert.Throws<ArgumentException>(() => C("sc").Texto = "1/3");
        f.Marcada = false;
        C("sc").Texto = "12,5";
        Assert.NotEqual(12.5, f.Valores!["sc"]);
    }

    [Fact]
    public void Lo_ya_armado_se_abre_con_sus_valores_y_solo_se_rehace_si_se_cambia()
    {
        var v = Columna.Proponer(new(300, 450, 3200), new(), [10, 20], new Dictionary<string, double> { ["sc"] = 20 }).Valores!;
        var r = new ReglasArmado { Recubrimiento = 30 };
        var m = Modelo(Col(1, 300, 450, 3200) with { Valores = v, Reglas = r }, Col(2, 300, 450, 3200), Col(3, 300, 450, 3200) with { Valores = v, Reglas = r, Cambiada = true });
        var g = m.Grupos[0];
        Assert.Equal(3, g.Filas.Count);
        Assert.Equal(3, g.Recubrimiento);
        var f = g.Filas.Single(x => x.Armada && !x.Cambiada);
        Assert.Equal("20", f["sc"]);
        Assert.StartsWith("Ya armada. ", f.Estado);
        Assert.Contains("no coincide", g.Filas.Single(x => x.Cambiada).Estado);
        g.Elegibles.Single(c => c.Campo.Clave == "sc").Texto = "15";
        Assert.Equal("20", f["sc"]);
        Assert.Equal([2L], m.Elegidas.SelectMany(x => x.Fila.Elementos).Select(e => e.Id));
        f["sc"] = "15";
        Assert.Contains(f, m.Elegidas.Select(x => x.Fila));
    }

    [Fact]
    public void El_armado_se_guarda_y_se_lee_igual_y_se_nota_si_cambiaron_las_barras()
    {
        foreach (var t in TipoArmado.Todos)
        {
            var c = ArmadoTiposTests.Cuerpo(t);
            var r = t.ReglasIniciales with { Fc = 24.5 };
            var v = t.Proponer(c, r, [9.5, 12, 15.9, 20], new Dictionary<string, double>()).Valores!;
            Assert.Equal((v, r), TextoArmado.Leer(t, TextoArmado.Escribir(t, v, r)));
            Assert.Null(TextoArmado.Leer(t, "BIM Bridge · armado de " + t.Clave));
            var barras = t.Barras(c, r, v).Select(b => (b.Diametro, b.Cantidad)).ToList();
            Assert.True(t.Coincide(c, r, v, barras));
            if (barras.Count > 0) Assert.False(t.Coincide(c, r, v, [.. barras.Skip(1), (barras[0].Diametro, barras[0].Cantidad + 1)]));
        }
        // El formato anterior no lleva todos los datos: se trata como cambiada.
        Assert.Null(TextoArmado.Leer(Columna, "BIM Bridge · armado de columna · 2x4 Ø16, estribo Ø10 a 70/90/550, rec 40, fc 21, fy 420"));
        // Una columna redonda no se confunde con una rectangular.
        Assert.Null(TextoArmado.Leer(Columna, TextoArmado.Escribir(TipoArmado.Todos[1], new Valores(), new())));
    }

    [Fact]
    public void Cambiar_el_diametro_de_algo_ya_armado_no_toca_sus_otros_valores()
    {
        var v = Modelo(Col(1, 300, 450, 3200)).Grupos[0].Filas[0].Valores!.Con("sx", 15).Con("sc", 20).Con("nx", 4);
        var g = Modelo(Col(1, 300, 450, 3200) with { Valores = v, Reglas = Columna.ReglasIniciales }).Grupos[0];
        var f = g.Filas[0];
        f.Marcada = true;
        g.Elegibles.Single(c => c.Campo.Clave == "d").Texto = "20";
        Assert.Equal(("20", "4", "15", "20"), (f["d"], f["nx"], f["sx"], f["sc"]));
        g.Proponer();
        Assert.NotEqual("20", f["sc"]);
        Assert.Equal("20", f["d"]);
    }
}
