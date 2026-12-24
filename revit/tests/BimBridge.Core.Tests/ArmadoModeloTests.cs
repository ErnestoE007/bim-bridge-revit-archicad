using BimBridge.Core.Interfaz;
using Xunit;

namespace BimBridge.Core.Tests;

public class ArmadoModeloTests
{
    private static ArmadoModelo Modelo(params ColumnaLeida[] c) => new(c, CalculoArmado.DiametrosComerciales, []);

    [Fact]
    public void Agrupa_las_columnas_iguales_y_no_toca_las_armadas_a_mano()
    {
        var m = Modelo(new(1, "C40", 400, 400, 3000), new(2, "C40", 400, 400, 3001), new(3, "C40", 400, 400, 4000),
            new(4, "C40", 400, 400, 3000, true));
        Assert.Equal(2, m.Filas.Count);
        Assert.Equal([1L, 2L], m.Filas[0].Columnas);
        Assert.Contains("1 columna(s) ya tienen armadura", m.TextoOmitidas);
    }

    [Fact]
    public void Lo_escrito_a_mano_sobrevive_a_cambiar_el_hormigon_y_se_repone_al_proponer()
    {
        var m = Modelo(new ColumnaLeida(1, "C40", 400, 400, 3000));
        var f = m.Filas[0];
        Assert.False(f.Falta);
        f.VarillasX = 5;
        m.Fc = 28;
        Assert.Equal(5, f.VarillasX);
        m.Proponer();
        Assert.NotEqual(5, f.VarillasX);
        Assert.False(f.Falta);
    }

    [Fact]
    public void Solo_se_arman_las_marcadas_que_se_pueden_dibujar()
    {
        var m = Modelo(new ColumnaLeida(1, "A", 400, 400, 3000), new ColumnaLeida(2, "B", 300, 300, 3000));
        m.Filas[0].Marcada = false;
        m.Filas[1].SeparacionCentral = 0;
        Assert.False(m.PuedeArmar);
        Assert.True(m.Filas[1].Falta);
        Assert.Throws<ArgumentException>(() => m.Fc = -1);
    }

    [Fact]
    public void Lo_elegido_arriba_pasa_a_las_filas_y_solo_recalcula_lo_demas()
    {
        var m = Modelo(new ColumnaLeida(1, "C", 300, 450, 3200));
        var f = m.Filas[0];
        m.EligeDiametro = "20";
        Assert.Equal(20, f.Diametro);
        Assert.True(f.VarillasX >= 2 && f.VarillasY >= 2);
        f.VarillasX = 3;
        m.EligeExtremos = "10";
        m.EligeCentro = "20";
        m.EligeLargo = ArmadoModelo.UnTercio;
        Assert.Equal((3, 10d, 20d, 107d), (f.VarillasX, f.SeparacionConfinada, f.SeparacionCentral, f.LongitudConfinada));
        // Pasa de lo que pide ACI: avisa, pero deja armar.
        Assert.True(f.Falta);
        Assert.True(m.PuedeArmar);
        m.EligeEstribo = "8";
        Assert.Equal((20d, 8d, 10d, 20d, 107d), (f.Diametro, f.DiametroEstribo, f.SeparacionConfinada, f.SeparacionCentral, f.LongitudConfinada));
        m.EligeCentro = ArmadoModelo.Automatico;
        Assert.True(f.SeparacionCentral <= 15);
        Assert.Throws<ArgumentException>(() => m.EligeCentro = "mucho");
    }

    [Fact]
    public void Una_columna_ya_armada_se_abre_con_sus_valores_y_solo_se_rehace_si_se_cambia()
    {
        var a = new ArmadoColumna(20, 3, 4, 10, 125, 200, 1070);
        var m = Modelo(new(1, "C", 300, 450, 3200, false, a, new ReglasArmado { Recubrimiento = 30 }), new(2, "C", 300, 450, 3200),
            new(3, "C", 300, 450, 3200, false, a, new ReglasArmado { Recubrimiento = 30 }, true));
        Assert.Equal(3, m.Filas.Count);
        Assert.Equal(3, m.Recubrimiento);
        var f = m.Filas.Single(x => x.Armada && !x.Cambiada);
        Assert.Equal(a, f.Armado);
        Assert.StartsWith("Ya armada. ", f.Estado);
        Assert.Contains("no coincide", m.Filas.Single(x => x.Cambiada).Estado);
        m.EligeCentro = "15";
        Assert.Equal(20, f.SeparacionCentral);
        Assert.Equal([2L], m.Elegidas.SelectMany(x => x.Columnas));
        f.SeparacionCentral = 15;
        Assert.Contains(f, m.Elegidas);
    }

    [Fact]
    public void El_armado_se_guarda_y_se_lee_igual_y_se_nota_si_cambiaron_las_barras()
    {
        var a = new ArmadoColumna(15.9, 3, 4, 9.5, 125, 200, 1070);
        var r = new ReglasArmado { Recubrimiento = 25, Fc = 24.5 };
        Assert.Equal((a, r), TextoArmado.Leer("BIM Bridge · armado de columna · " + TextoArmado.Escribir(a, r)));
        Assert.Null(TextoArmado.Leer("BIM Bridge · armado de columna"));

        var s = new SeccionColumna(300, 450, 3200);
        var niveles = CalculoArmado.Tramos(s.Largo, a).Sum(t => t.Cantidad);
        Assert.True(CalculoArmado.Coincide(s, a, [(15.9, 6), (15.9, 4), (9.5, niveles * 4)]));
        Assert.False(CalculoArmado.Coincide(s, a, [(20, 6), (15.9, 4), (9.5, niveles * 4)]));
        Assert.False(CalculoArmado.Coincide(s, a, [(15.9, 10), (9.5, niveles * 4 - 1)]));
    }
}
