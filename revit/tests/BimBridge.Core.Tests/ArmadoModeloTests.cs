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
}
