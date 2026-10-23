using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class LosasTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    private static Curva2 L(double x0, double y0, double x1, double y1) => new(new Punto2(x0, y0), new Punto2(x1, y1));

    [Fact]
    public void ElBucleEnlazaCurvasDesordenadasYDeSentidoContrario()
    {
        // Como un boceto de Revit: el orden y el sentido de cada línea no están garantizados.
        var bucle = GeometriaLosas.Bucle([L(0, 0, 4, 0), L(0, 3, 4, 3), L(4, 0, 4, 3), L(0, 3, 0, 0)]);
        Assert.Equal([new Punto2(0, 0), new Punto2(4, 0), new Punto2(4, 3), new Punto2(0, 3)], bucle.Puntos);
        Assert.Equal(12.0, GeometriaLosas.AreaFirmada(bucle), 9);
    }

    [Fact]
    public void UnContornoQueNoCierraSeRechaza() =>
        Assert.Throws<ArgumentException>(() => GeometriaLosas.Bucle([L(0, 0, 4, 0), L(4, 0, 4, 3), L(4, 3, 1, 3)]));

    [Fact]
    public void ElArcoSumaSuSegmentoAlArea()
    {
        // Losa de Planta 1 del Caso Patrón: lado norte en arco de 60° de (12,8) a (0,8), hacia fuera.
        var arco = GeometriaMuros.Arco(new Punto2(6, 8 - 12 * Math.Cos(Math.PI / 6)), 12, new Punto2(12, 8), new Punto2(0, 8), Math.PI / 3, 1);
        var bucle = GeometriaLosas.Bucle([L(0, 0, 12, 0), L(12, 0, 12, 8), arco, L(0, 8, 0, 0)]);
        Assert.Equal([new ArcoBucle(2, 3, Math.PI / 3)], bucle.Arcos);
        var segmento = 144.0 / 2 * (Math.PI / 3 - Math.Sin(Math.PI / 3));
        Assert.Equal(96 + segmento, GeometriaLosas.AreaFirmada(bucle), 6);
        // Recorrido al revés, el área cambia de signo pero no de tamaño.
        var inverso = GeometriaLosas.Bucle([L(0, 0, 0, 8), GeometriaLosas.Invertir(arco), L(12, 0, 12, 8), L(0, 0, 12, 0)]);
        Assert.Equal(-(96 + segmento), GeometriaLosas.AreaFirmada(inverso), 6);
    }

    [Fact]
    public void ElExteriorVaPrimero()
    {
        var hueco = GeometriaLosas.Bucle([L(8, 5, 9, 5), L(9, 5, 9, 6), L(9, 6, 8, 6), L(8, 6, 8, 5)]);
        var exterior = GeometriaLosas.Bucle([L(0, 0, 12, 0), L(12, 0, 12, 8), L(12, 8, 0, 8), L(0, 8, 0, 0)]);
        Assert.Same(exterior, GeometriaLosas.Contorno([hueco, exterior])[0]);
    }

    private static BordeCubierta B(double x0, double y0, double x1, double y1, double? pendiente, double alero = 0, double desfase = 0) =>
        new(L(x0, y0, x1, y1), pendiente is not null, pendiente, alero, desfase);

    [Fact]
    public void CuatroAguasIgualesEsNativa() =>
        Assert.Equal("N", GeometriaLosas.RutaCubierta([B(0, 0, 4, 0, 0.5), B(4, 0, 4, 3, 0.5), B(4, 3, 0, 3, 0.5), B(0, 3, 0, 0, 0.5)]));

    [Fact]
    public void UnaSolaAguaEsNativa() =>
        Assert.Equal("N", GeometriaLosas.RutaCubierta([B(0, 0, 4, 0, 0.26), B(4, 0, 4, 3, null), B(4, 3, 0, 3, null), B(0, 3, 0, 0, null)]));

    [Theory]
    [InlineData(0.5, 0.6, 0.0, 0.0)]   // dos pendientes distintas
    [InlineData(0.5, 0.5, 0.3, 0.0)]   // aleros distintos
    [InlineData(0.5, 0.5, 0.0, 0.2)]   // un borde con desfase
    public void LoDemasVaComoForma(double p1, double p2, double alero, double desfase) =>
        Assert.Equal("G", GeometriaLosas.RutaCubierta([B(0, 0, 4, 0, p1), B(4, 0, 4, 3, p2, alero), B(4, 3, 0, 3, p1, 0, desfase), B(0, 3, 0, 0, p1)]));

    [Fact]
    public void DosAguasConPinonesVaComoForma() =>
        Assert.Equal("G", GeometriaLosas.RutaCubierta([B(0, 0, 4, 0, 0.5), B(4, 0, 4, 3, null), B(4, 3, 0, 3, 0.5), B(0, 3, 0, 0, null)]));

    public static TipoExportado TipoLosa() => new(Id + "-00001030", "OST_Floors", "Suelo", "Losa HA 20", "System", 0.2, []);
    public static TipoExportado TipoCubierta() => new(Id + "-00001031", "OST_Roofs", "Cubierta básica", "Teja 25", "System", 0.25, []);

    public static LosaExportada Losa() => new()
    {
        UniqueId = Id + "-00004001", Categoria = "OST_Floors", TipoUniqueId = TipoLosa().UniqueId, NivelUniqueId = Id + "-00000137",
        Contorno = [GeometriaLosas.Bucle([L(0, 0, 12, 0), L(12, 0, 12, 8), L(12, 8, 0, 8), L(0, 8, 0, 0)])],
        Desfase = 0, CaraReferencia = "top", Espesor = 0.2, FormaEditada = false, Area = 96,
        Caja = new CajaExportada(new Punto3(0, 0, -0.2), new Punto3(12, 8, 0)),
    };

    public static CubiertaExportada Cubierta() => new()
    {
        UniqueId = Id + "-00004002", TipoUniqueId = TipoCubierta().UniqueId, NivelUniqueId = Id + "-00000137", Clase = "footprint",
        DesfaseBase = 3, Espesor = 0.25,
        Bordes = [B(0, 0, 12, 0, 0.52), B(12, 0, 12, 8, 0.52), B(12, 8, 0, 8, 0.52), B(0, 8, 0, 0, 0.52)],
    };

    [Fact]
    public void ElModeloLlevaLosasYCubiertas()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with
        {
            Suelos = [Losa()], Techos = [Losa() with { UniqueId = Id + "-00004003", Categoria = "OST_Ceilings", CaraReferencia = "bottom" }],
            Cubiertas = [Cubierta()],
        };
        var elementos = PaqueteProyecto.Modelo(datos)["elements"]!;
        Assert.Equal(96.0, (double)elementos["floors"]![0]!["area"]!);
        Assert.Equal(-0.2, (double)elementos["floors"]![0]!["boundingBox"]!["min"]!["z"]!);
        Assert.Equal("bottom", (string)elementos["ceilings"]![0]!["referenceFace"]!);
        Assert.Equal(4, elementos["roofs"]![0]!["edges"]!.AsArray().Count);
        Assert.Equal("N", (string)elementos["roofs"]![0]!["route"]!);
    }
}
