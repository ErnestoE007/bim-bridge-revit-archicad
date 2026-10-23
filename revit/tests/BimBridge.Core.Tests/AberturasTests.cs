using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class AberturasTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    public static AberturaExportada Puerta() => new()
    {
        UniqueId = Id + "-00003001", ElementId = 12289, Categoria = "OST_Doors", TipoUniqueId = Id + "-00001020",
        Familia = "Puerta simple", NombreTipo = "90 x 210", NivelUniqueId = Id + "-00000137",
        AnfitrionUniqueId = Id + "-00002001", Ubicacion = new Punto3(3, 0, 0), DistanciaAnfitrion = 3,
        Ancho = 0.9, Alto = 2.1, FuenteAncho = "typeParameter", FuenteAlto = "typeParameter", Alfeizar = 0,
        CaraVolteada = true, ManoVolteada = false, Cara = new Punto2(0, -1), Mano = new Punto2(1, 0), Marca = "P1",
    };

    public static HuecoExportado HuecoEnMuro() => new()
    {
        UniqueId = Id + "-00003010", Categoria = "OST_SWallRectOpening", AnfitrionUniqueId = Id + "-00002001",
        NivelUniqueId = Id + "-00000137",
        Contorno = [new(5, 0.5), new(6, 0.5), new(6, 2.5), new(5, 2.5)], EsRectangular = true, CotaInferior = 0.5, CotaSuperior = 2.5,
    };

    public static TipoExportado TipoPuerta() => new(Id + "-00001020", "OST_Doors", "Puerta simple", "90 x 210", "Family", null, []);

    [Theory]
    [InlineData(0.9, 1.0, 1.1, 0.9, "instanceParameter")]
    [InlineData(null, 1.0, 1.1, 1.0, "typeParameter")]
    [InlineData(0.0, null, 1.5, 1.5, "geometry")]
    public void LaMedidaSaleDelPrimerOrigenConValor(double? ejemplar, double? tipo, double? geometria, double valor, string fuente)
    {
        var medida = MedidasAbertura.Elegir(ejemplar, tipo, geometria);
        Assert.NotNull(medida);
        Assert.Equal(valor, medida.Value.Valor);
        Assert.Equal(fuente, medida.Value.Fuente);
    }

    [Fact]
    public void SinNingunaMedidaNoSeInventaNada() => Assert.Null(MedidasAbertura.Elegir(null, 0, null));

    [Fact]
    public void ElModeloLlevaPuertasVentanasYHuecos()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with
        {
            Tipos = [.. PaqueteProyectoTests.CasoPatron().Tipos, TipoPuerta()],
            Muros = [MurosTests.MuroSur()],
            Puertas = [Puerta()],
            Ventanas = [Puerta() with { UniqueId = Id + "-00003002", Categoria = "OST_Windows", Alfeizar = 0.9, FuenteAncho = "geometry" }],
            Huecos = [HuecoEnMuro()],
        };
        var elementos = PaqueteProyecto.Modelo(datos)["elements"]!;
        var puerta = elementos["doors"]![0]!;
        Assert.Equal(Id + "-00002001", (string)puerta["hostUniqueId"]!);
        Assert.Equal(-1.0, (double)puerta["facingOrientation"]!["y"]!);
        Assert.Equal(1.0, (double)puerta["handOrientation"]!["x"]!);
        Assert.True((bool)puerta["facingFlipped"]!);
        Assert.Equal("P1", (string)puerta["mark"]!);
        Assert.Equal("geometry", (string)elementos["windows"]![0]!["widthSource"]!);
        var hueco = elementos["openings"]![0]!;
        Assert.Equal(4, hueco["boundary"]!["points"]!.AsArray().Count);
        Assert.Equal(2.5, (double)hueco["topElevation"]!);
    }
}
