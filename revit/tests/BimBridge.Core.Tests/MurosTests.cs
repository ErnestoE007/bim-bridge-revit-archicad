using System.Text.Json.Nodes;
using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class MurosTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    [Theory]
    [InlineData(0, "WallCenterline")]
    [InlineData(1, "CoreCenterline")]
    [InlineData(2, "FinishFaceExterior")]
    [InlineData(3, "FinishFaceInterior")]
    [InlineData(4, "CoreFaceExterior")]
    [InlineData(5, "CoreFaceInterior")]
    public void LasSeisLineasDeUbicacion(int revit, string contrato) =>
        Assert.Equal(contrato, GeometriaMuros.LineaUbicacion(revit));

    [Fact]
    public void ArcoConNormalHaciaAbajoEsHorario()
    {
        var c = new Punto2(6, 8);
        var antihorario = GeometriaMuros.Arco(c, 3, new Punto2(9, 8), new Punto2(6, 11), Math.PI / 2, 1);
        var horario = GeometriaMuros.Arco(c, 3, new Punto2(3, 8), new Punto2(6, 11), Math.PI / 2, -1);
        Assert.Equal(Math.PI / 2, antihorario.Angulo!.Value, 9);
        Assert.Equal(-Math.PI / 2, horario.Angulo!.Value, 9);
    }

    [Theory]
    // Revit puede dar la normal en el inicio, en el medio o al final: el lado es el mismo.
    [InlineData(1.0, 0.0, 1)]
    [InlineData(0.7071, 0.7071, 1)]
    [InlineData(0.0, 1.0, 1)]
    [InlineData(-1.0, 0.0, -1)]
    public void NormalDeUnCurvoEnElPuntoMedio(double x, double y, int signo)
    {
        var arco = GeometriaMuros.Arco(new Punto2(6, 8), 3, new Punto2(9, 8), new Punto2(6, 11), Math.PI / 2, 1);
        var n = GeometriaMuros.OrientacionArco(arco, new Punto2(x, y));
        Assert.Equal(signo * Math.Sqrt(0.5), n.X, 6);
        Assert.Equal(signo * Math.Sqrt(0.5), n.Y, 6);
    }

    [Fact]
    public void AlturaSegunRestricciones()
    {
        Assert.Equal((3.2, "topConstraint"), Redondo(GeometriaMuros.Altura(0, 0, 3.2, 0, 4, false, null)));
        Assert.Equal((3.0, "topConstraint"), Redondo(GeometriaMuros.Altura(0, 0.5, 3.2, 0.3, 4, false, null)));
        Assert.Equal((4.0, "unconnected"), Redondo(GeometriaMuros.Altura(0, 0, null, 0, 4, false, null)));
        Assert.Equal((2.85, "geometry"), Redondo(GeometriaMuros.Altura(6.4, 0, null, 0, 3, true, 9.25)));
    }

    private static (double, string) Redondo((double Altura, string Fuente) a) => (Math.Round(a.Altura, 6), a.Fuente);

    public static MuroExportado MuroSur() => new()
    {
        UniqueId = Id + "-00002001", ElementId = 8193, Clase = "Basic", TipoUniqueId = Id + "-0000100e",
        Familia = "Muro básico", NombreTipo = "Ladrillo 25", NivelUniqueId = Id + "-00000137",
        Curva = new Curva2(new Punto2(0, 0), new Punto2(12, 0)), LineaUbicacion = "WallCenterline", Ancho = 0.25,
        Orientacion = new Punto2(0, -1), Volteado = false, DesfaseBase = 0, Altura = 3.0,
        NivelSuperiorUniqueId = Id + "-00000135", FuenteAltura = "topConstraint", Marca = "M1",
    };

    [Fact]
    public void ElModeloLlevaMurosCortinaYOmitidos()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with
        {
            Muros =
            [
                MuroSur(),
                MuroSur() with
                {
                    UniqueId = Id + "-00002002", Clase = "Curtain", Ruta = "G", ClaveGeometria = "muro-" + Id + "-00002002",
                    Curva = GeometriaMuros.Arco(new Punto2(6, 8), 3, new Punto2(9, 8), new Punto2(6, 11), Math.PI / 2, 1),
                    Marca = null,
                },
            ],
            Geometrias = new Dictionary<string, MallaExportada>
            {
                ["muro-" + Id + "-00002002"] = new(
                    [new(0, 0, 0), new(1, 0, 0), new(0, 1, 0), new(0, 0, 1)],
                    [[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]], true),
            },
            Omitidos = [new OmitidoExportado(Id + "-00002003", "OST_Walls", "Curva elíptica: no se traslada.")],
        };
        var modelo = PaqueteProyecto.Modelo(datos);
        var muros = modelo["elements"]!["walls"]!.AsArray();
        Assert.Equal("line", (string)muros[0]!["locationCurve"]!["type"]!);
        Assert.Equal("M1", (string)muros[0]!["mark"]!);
        Assert.Equal(1.570796327, (double)muros[1]!["locationCurve"]!["arcAngle"]!, 9);
        Assert.Equal("G", (string)muros[1]!["route"]!);
        Assert.Equal(4, modelo["geometries"]!["muro-" + Id + "-00002002"]!["faces"]!.AsArray().Count);
        Assert.Single(modelo["elements"]!["skipped"]!.AsArray());
    }
}
