using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class TopografiaTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    public static TopografiaExportada Terreno() => new()
    {
        UniqueId = Id + "-0000a001", Categoria = "OST_Toposolid", NombreTipo = "Genérico - 1000 mm", NivelUniqueId = Id + "-00000137",
        Contorno = [new Punto3(-10, -10, -0.5), new Punto3(30, -10, -0.2), new Punto3(30, 20, 0.3), new Punto3(-10, 20, 0)],
        Puntos = [new Punto3(5, 5, -0.1), new Punto3(15, 10, 0.4)], Espesor = 1.0,
    };

    [Fact]
    public void ElModeloLlevaElContornoLosPuntosYElEspesor()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with { Topografia = [Terreno()] };
        var t = PaqueteProyecto.Modelo(datos)["elements"]!["topography"]![0]!;
        Assert.Equal("OST_Toposolid", (string)t["category"]!);
        Assert.Equal(4, t["boundary"]!.AsArray().Count);
        Assert.Equal(0.4, (double)t["points"]![1]!["z"]!);
        Assert.Equal(1.0, (double)t["thickness"]!);
        Assert.Null(t["subdivisionOfUniqueId"]);
    }
}
