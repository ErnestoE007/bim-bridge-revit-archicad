using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class TramasTests
{
    [Fact]
    public void LaTramaViajaConSusFamiliasDeLineasEnMetros()
    {
        var trama = new TramaExportada("Ladrillo", true, false,
        [
            new LineaTrama(0, 0, 0, 0.075, 0, []),
            new LineaTrama(Math.PI / 2, 0, 0, 0.12, 0.075, [0.075, 0.075]),
        ]);
        var json = Tramas.Json(trama);
        Assert.Equal("model", (string)json["target"]!);
        var llaga = json["grids"]![1]!;
        Assert.Equal(Math.Round(Math.PI / 2, 9), (double)llaga["angle"]!);
        Assert.Equal(0.075, (double)llaga["shift"]!);
        Assert.Equal(2, llaga["segments"]!.AsArray().Count);
        Assert.Empty(json["grids"]![0]!["segments"]!.AsArray());
    }

    [Fact]
    public void LaMismaImagenViajaUnaVezYLasHomonimasNoSePisan()
    {
        var asignadas = new Dictionary<string, string>();
        var a = Tramas.RutaTextura(@"C:\Texturas\Ladrillo rojo.JPG", asignadas);
        Assert.Equal("textures/Ladrillo_rojo.jpg", a);
        Assert.Equal(a, Tramas.RutaTextura(@"c:\texturas\ladrillo rojo.jpg", asignadas));
        Assert.Equal("textures/Ladrillo_rojo_2.jpg", Tramas.RutaTextura(@"D:\Otra\Ladrillo rojo.jpg", asignadas));
        Assert.Equal("textures/Roble_ba_o.png", Tramas.RutaTextura(@"C:\x\Roble baño.png", asignadas));
    }
}
