using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class EscalerasTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";
    private const string PlantaBaja = Id + "-00000137";
    private const string Planta1 = Id + "-00000135";

    [Fact]
    public void ElEjeEsElCentroDelAnchoEnElSentidoDeSubida()
    {
        var huella = new[] { new Punto2(19.5, 0.5), new Punto2(20.5, 0.5), new Punto2(20.5, 4.98), new Punto2(19.5, 4.98) };
        var (inicio, fin, ancho) = GeometriaEscaleras.Eje(huella, new Punto2(0, 2));
        Assert.Equal(20, inicio.X, 9);
        Assert.Equal(0.5, inicio.Y, 9);
        Assert.Equal(20, fin.X, 9);
        Assert.Equal(4.98, fin.Y, 9);
        Assert.Equal(1, ancho, 9);
        // Bajando al revés, el eje se invierte.
        var (arriba, abajo, _) = GeometriaEscaleras.Eje(huella, new Punto2(0, -1));
        Assert.Equal(4.98, arriba.Y, 9);
        Assert.Equal(0.5, abajo.Y, 9);
    }

    public static TipoExportado TipoEscalera() => new(Id + "-00001050", "OST_Stairs", "Escalera ensamblada", "Hormigón 18/28", "System", null, []);
    public static TipoExportado TipoBarandilla() => new(Id + "-00001051", "OST_StairsRailing", "Barandilla", "900 mm", "System", null, []);

    private static Curva2 L(double x0, double y0, double x1, double y1) => new(new Punto2(x0, y0), new Punto2(x1, y1));

    public static EscaleraExportada EscaleraU() => new()
    {
        UniqueId = Id + "-00006001", TipoUniqueId = TipoEscalera().UniqueId, NivelUniqueId = PlantaBaja, NivelSuperiorUniqueId = Planta1,
        CotaBase = 0, CotaSuperior = 3.2, Contrahuella = 3.2 / 18, Huella = 0.28,
        Tramos =
        [
            new TramoExportado(Id + "-00006002", new Punto2(20, 0.5), new Punto2(20, 2.74), 1, 9, 0, 1.6),
            new TramoExportado(Id + "-00006003", new Punto2(22, 2.74), new Punto2(22, 0.5), 1, 9, 1.6, 3.2),
        ],
        Descansos = [new DescansoExportado(Id + "-00006004",
            GeometriaLosas.Bucle([L(19.5, 2.74, 22.5, 2.74), L(22.5, 2.74, 22.5, 3.74), L(22.5, 3.74, 19.5, 3.74), L(19.5, 3.74, 19.5, 2.74)]),
            1.6, 0.2)],
        Caja = new CajaExportada(new Punto3(19.5, 0.5, 0), new Punto3(22.5, 3.74, 3.2)),
    };

    public static BarandillaExportada Barandilla() => new()
    {
        UniqueId = Id + "-00006005", TipoUniqueId = TipoBarandilla().UniqueId, NivelUniqueId = PlantaBaja,
        Camino = [new Curva3(new Punto3(19.55, 0.5, 0), new Punto3(19.55, 2.74, 1.6))], Altura = 0.9,
        AnfitrionUniqueId = EscaleraU().UniqueId, ClaveGeometria = "barandilla-" + Id + "-00006005",
        Caja = new CajaExportada(new Punto3(19.5, 0.5, 0), new Punto3(19.6, 2.74, 2.5)),
    };

    [Fact]
    public void ElModeloLlevaTramosDescansosYBarandillas()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with { Escaleras = [EscaleraU()], Barandillas = [Barandilla()] };
        var elementos = PaqueteProyecto.Modelo(datos)["elements"]!;
        var escalera = elementos["stairs"]![0]!;
        Assert.Equal("N", (string)escalera["route"]!);
        Assert.Equal(2, escalera["runs"]!.AsArray().Count);
        Assert.Equal(9, (int)escalera["runs"]![1]!["riserCount"]!);
        Assert.Equal(22.0, (double)escalera["runs"]![1]!["path"]![0]!["x"]!);
        Assert.Equal(1.6, (double)escalera["landings"]![0]!["elevation"]!);
        var barandilla = elementos["railings"]![0]!;
        Assert.Equal("G", (string)barandilla["route"]!);
        Assert.Equal(EscaleraU().UniqueId, (string)barandilla["hostUniqueId"]!);
        Assert.Equal(0.9, (double)barandilla["height"]!);
    }

    [Fact]
    public void UnaEscaleraComoFormaNoLlevaTramos()
    {
        var forma = EscaleraU() with { Tramos = [], Descansos = [], Ruta = "G", ClaveGeometria = "escalera-x" };
        var escalera = PaqueteProyecto.Modelo(PaqueteProyectoTests.CasoPatron() with { Escaleras = [forma] })["elements"]!["stairs"]![0]!;
        Assert.Null(escalera["runs"]);
        Assert.Equal("escalera-x", (string)escalera["geometryKey"]!);
    }
}
