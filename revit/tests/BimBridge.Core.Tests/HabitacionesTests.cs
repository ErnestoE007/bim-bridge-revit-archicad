using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class HabitacionesTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    private static Curva2 L(double x0, double y0, double x1, double y1) => new(new Punto2(x0, y0), new Punto2(x1, y1));

    public static HabitacionExportada Estar() => new()
    {
        UniqueId = Id + "-00007001", NivelUniqueId = Id + "-00000137", Nombre = "Estar", Numero = "1", Departamento = "Social",
        Limite = "Finish",
        Contorno = GeometriaLosas.Contorno([
            GeometriaLosas.Bucle([L(2.85, 5.85, 3.15, 5.85), L(3.15, 5.85, 3.15, 6.15), L(3.15, 6.15, 2.85, 6.15), L(2.85, 6.15, 2.85, 5.85)]),
            GeometriaLosas.Bucle([L(0.125, 4.05, 5.95, 4.05), L(5.95, 4.05, 5.95, 7.875), L(5.95, 7.875, 0.125, 7.875), L(0.125, 7.875, 0.125, 4.05)]),
        ]),
        Area = 22.2638, Perimetro = 19.3, LimiteSuperiorUniqueId = Id + "-00000135", AlturaSinLimite = 3.2,
        PuntoEtiqueta = new Punto2(3, 6),
    };

    [Fact]
    public void ElModeloLlevaLasHabitacionesConSuContornoYSuHueco()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with { Habitaciones = [Estar()] };
        var h = PaqueteProyecto.Modelo(datos)["elements"]!["rooms"]![0]!;
        Assert.Equal("Estar", (string)h["name"]!);
        Assert.Equal("1", (string)h["number"]!);
        Assert.Equal("Finish", (string)h["boundaryLocation"]!);
        Assert.Equal(2, h["boundary"]!.AsArray().Count);
        // El exterior va primero aunque Revit lo diera después.
        Assert.Equal(0.125, (double)h["boundary"]![0]!["points"]![0]!["x"]!);
        Assert.Equal(22.2638, (double)h["area"]!);
        Assert.Equal(3.0, (double)h["labelPoint"]!["x"]!);
        Assert.Null(h["volume"]);
    }
}
