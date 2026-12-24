using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class AjustesImagenTests
{
    private static readonly byte[] Cuatro =      // 2×2 BGRA: rojo, verde / azul, blanco
    [
        0, 0, 255, 255, 0, 255, 0, 255,
        255, 0, 0, 255, 255, 255, 255, 128,
    ];

    [Fact]
    public void SinCambiosEsNeutroYDevuelveLosMismosPixeles()
    {
        Assert.True(new AjustesImagen().Neutro);
        Assert.True(new AjustesImagen(new ColorRgb(1, 1, 1), CorrerX: 2, CorrerY: -1).Neutro);
        Assert.Equal(Cuatro, new AjustesImagen().Aplicar(Cuatro, 2, 2));
    }

    [Fact]
    public void ElTinteMultiplicaCadaCanalYRespetaLaTransparencia()
    {
        var a = new AjustesImagen(new ColorRgb(0.5, 1, 0));
        var p = a.Aplicar(Cuatro, 2, 2);
        Assert.Equal(new byte[] { 0, 0, 128, 255 }, p[..4]);
        Assert.Equal(new byte[] { 0, 255, 128, 128 }, p[12..]);
    }

    [Fact]
    public void LaMezclaACeroDejaSoloElColorDeFondo()
    {
        var p = new AjustesImagen(Mezcla: 0, Fondo: new ColorRgb(0.2, 0.4, 0.6)).Aplicar(Cuatro, 2, 2);
        for (var i = 0; i < 4; i++) Assert.Equal(new byte[] { 153, 102, 51 }, p[(i * 4)..(i * 4 + 3)]);
    }

    [Fact]
    public void ElDesplazamientoCorreLaImagenALaDerechaYHaciaArribaDandoLaVuelta()
    {
        // 4×1: el primer píxel pasa al segundo sitio; 1×4: el último (abajo) sube uno.
        byte[] Fila(params byte[] v) => v.SelectMany(b => new[] { b, b, b, (byte)255 }).ToArray();
        Assert.Equal(Fila(4, 1, 2, 3), new AjustesImagen(CorrerX: 0.25).Aplicar(Fila(1, 2, 3, 4), 4, 1));
        Assert.Equal(Fila(2, 3, 4, 1), new AjustesImagen(CorrerY: 0.25).Aplicar(Fila(1, 2, 3, 4), 1, 4));
        Assert.Equal(Fila(2, 3, 4, 1), new AjustesImagen(CorrerX: -0.25).Aplicar(Fila(1, 2, 3, 4), 4, 1));
    }

    [Fact]
    public void InvertirYBrillo()
    {
        Assert.Equal(new byte[] { 255, 255, 0, 255 }, new AjustesImagen(Invertir: true).Aplicar(Cuatro, 2, 2)[..4]);
        Assert.Equal(0, new AjustesImagen(Brillo: 0).Aplicar(Cuatro, 2, 2)[2]);
    }

    [Theory]    // Medido en la vista realista de Revit 2026: gris de la imagen → color que se ve.
    [InlineData(0.5, 1.0, false, false, 146, 106, 106, 106)]
    [InlineData(1.0, 0.5, false, false, 146, 112, 126, 179)]
    [InlineData(1.0, 1.0, true, false, 182, 165, 90, 54)]
    [InlineData(1.0, 1.0, false, true, 182, 193, 193, 193)]
    [InlineData(0.5, 0.5, true, false, 146, 74, 48, 46)]
    public void ElColorSaleComoEnRevit(double brillo, double mezcla, bool tinte, bool invertir, byte gris, int r, int g, int b)
    {
        var ajustes = new AjustesImagen(tinte ? new ColorRgb(0.9, 0.5, 0.3) : null, mezcla, new ColorRgb(0.2, 0.4, 0.8), brillo, invertir);
        var p = ajustes.Aplicar([gris, gris, gris, 255], 1, 1);
        Assert.InRange(p[2], r - 3, r + 3);
        Assert.InRange(p[1], g - 3, g + 3);
        Assert.InRange(p[0], b - 3, b + 3);
    }

    [Fact]
    public void ConGiroElDesplazamientoSeMideEnLosEjesDeLaCara()
    {
        // Medido en Revit 2026: giro de 30° (horario) y 0,25 m a la derecha.
        var (x, y) = AjustesImagen.Correr(0.25, 0, Math.PI / 6, 1, 2);
        Assert.Equal(0.21650635, x, 6);
        Assert.Equal(0.0625, y, 6);
        Assert.Equal((0.25, 0.5), AjustesImagen.Correr(0.5, 0.5, 0, 2, 1));
    }

    [Fact]
    public void CadaCombinacionTieneSuArchivoYLaMismaLoComparte()
    {
        var asignadas = new Dictionary<string, string>();
        var rojo = new AjustesImagen(new ColorRgb(1, 0, 0));
        var tal = Tramas.RutaTextura(@"C:\t\Ladrillo.jpg", asignadas);
        var a = Tramas.RutaTextura(@"C:\t\Ladrillo.jpg", asignadas, rojo);
        var b = Tramas.RutaTextura(@"C:\t\Ladrillo.jpg", asignadas, new AjustesImagen(new ColorRgb(0, 0, 1)));
        Assert.Equal("textures/Ladrillo.jpg", tal);
        Assert.Equal(3, new[] { tal, a, b }.Distinct().Count());
        Assert.StartsWith("textures/Ladrillo_", a);
        Assert.Equal(a, Tramas.RutaTextura(@"C:\t\Ladrillo.jpg", asignadas, new AjustesImagen(new ColorRgb(1, 0, 0), CorrerX: 1)));
    }
}
