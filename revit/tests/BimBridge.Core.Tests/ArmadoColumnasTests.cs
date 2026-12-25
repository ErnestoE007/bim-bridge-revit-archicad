using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class ArmadoColumnasTests
{
    private static readonly ReglasArmado Reglas = new();
    private static readonly IReadOnlyList<double> Diametros = CalculoArmado.DiametrosComerciales;

    [Theory]
    [InlineData(300, 300, 3000)]
    [InlineData(300, 500, 3000)]
    [InlineData(400, 400, 3000)]
    [InlineData(600, 600, 4500)]
    [InlineData(250, 250, 2800)]
    public void La_propuesta_cumple_sus_propias_reglas(double b, double h, double largo)
    {
        var s = new SeccionColumna(b, h, largo);
        var (a, motivo) = CalculoArmado.Proponer(s, Reglas, Diametros);
        Assert.Null(motivo);
        var avisos = CalculoArmado.Revisar(s, Reglas, a!);
        Assert.All(avisos, x => Assert.StartsWith("El lado menor", x));
        Assert.Equal(b < 300, avisos.Count == 1);
        Assert.True(a!.Acero >= 0.01 * b * h);
    }

    [Fact]
    public void Estribos_de_una_columna_de_40x40_calculados_a_mano()
    {
        // 8 Ø16: mínimo(400/4, 6·16, 100) = 96. Ash: 0,09·21/420 = 0,0045; 0,3·(160000/102400−1)·0,05 = 0,0084375;
        // 3 ramas Ø10 = 235,6 mm²; 235,6/(0,0084375·320) = 87,3 → 80 mm.
        var a = CalculoArmado.ConEstribos(new(400, 400, 3000), Reglas, 16, 3, 3, 10);
        Assert.Equal(8, a.Varillas);
        Assert.Equal(1608.5, a.Acero, 1);
        Assert.Equal(80, a.SeparacionConfinada);
        Assert.Equal(90, a.SeparacionCentral);
        Assert.Equal(500, a.LongitudConfinada);
    }

    [Fact]
    public void Las_varillas_quedan_dentro_del_estribo_y_simetricas()
    {
        // 400/2 − 40 − 10 − 8 = 142.
        Assert.Equal([-142, 0, 142], CalculoArmado.Posiciones(400, 3, 16, 10, Reglas));
    }

    [Fact]
    public void Los_estribos_cubren_la_columna_sin_huecos_ni_repetidos()
    {
        foreach (var largo in new[] { 900.0, 1100, 1200, 2700, 3000, 3333, 6000 })
        {
            var a = new ArmadoColumna(16, 3, 3, 10, 80, 90, 500);
            var z = CalculoArmado.Tramos(largo, a)
                .SelectMany(t => Enumerable.Range(0, t.Cantidad).Select(i => t.Inicio + i * t.Separacion)).ToList();
            Assert.Equal(50, z[0], 6);
            Assert.Equal(largo - 50, z[^1], 6);
            var pasos = z.Zip(z.Skip(1), (p, q) => (p, d: q - p)).ToList();
            Assert.All(pasos, x => Assert.InRange(x.d, 10, 90.001));
            Assert.All(pasos.Where(x => x.p + x.d <= 500.001 || x.p >= largo - 500.001), x => Assert.True(x.d <= 80.001));
        }
    }

    [Fact]
    public void Lo_escrito_a_mano_se_respeta_y_se_avisa_de_lo_que_no_cumple()
    {
        var s = new SeccionColumna(400, 400, 3000);
        var a = new ArmadoColumna(12, 2, 2, 8, 200, 250, 300);
        var avisos = CalculoArmado.Revisar(s, Reglas, a);
        Assert.Contains(avisos, x => x.StartsWith("Poco acero"));
        Assert.Contains(avisos, x => x.StartsWith("Varilla fina"));
        Assert.Contains(avisos, x => x.StartsWith("Estribo fino"));
        Assert.Contains(avisos, x => x.StartsWith("Varillas muy separadas"));
        Assert.Contains(avisos, x => x.StartsWith("Estribos de los extremos"));
        Assert.Contains(avisos, x => x.StartsWith("Zona de estribos juntos corta"));
        Assert.True(CalculoArmado.SePuedeDibujar(s, Reglas, a));
        Assert.False(CalculoArmado.SePuedeDibujar(s, Reglas, a with { VarillasX = 40 }));
        Assert.False(CalculoArmado.SePuedeDibujar(s, Reglas, a with { SeparacionCentral = 0 }));
    }

    [Fact]
    public void Sin_varillas_utiles_dice_el_motivo()
    {
        var (a, motivo) = CalculoArmado.Proponer(new(400, 400, 3000), Reglas, [6, 8]);
        Assert.Null(a);
        Assert.NotNull(motivo);
    }

    [Fact]
    public void Peso_de_varillas_conocido()
    {
        Assert.Equal(1.578, ArmadoColumna.PesoPorMetro(16), 3);
    }
}
