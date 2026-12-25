using System.Text.Json.Nodes;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using Xunit;

namespace BimBridge.Core.Tests;

public class ArmadurasTests
{
    private const string Uid = "344299ef-71ac-4ff8-b700-5c068a8ad0aa-00029292";

    private static List<Punto3> Ele(double z, double largo = 1) => [new(0, 0, z), new(largo, 0, z), new(largo, 0.3, z)];

    [Fact]
    public void LosEstribosIgualesSonUnaFormaConVariosSitios()
    {
        var formas = Armaduras.Agrupar(Enumerable.Range(0, 5).Select(i => (IReadOnlyList<Punto3>)Ele(0.15 * i)));
        var f = Assert.Single(formas);
        Assert.Equal(5, f.Desplazamientos.Count);
        Assert.Equal(0.6, f.Desplazamientos[4].Z, 9);
        Assert.Equal(new Punto3(0, 0, 0), f.Desplazamientos[0]);
    }

    [Fact]
    public void LasDeOtroLargoOGiradasSonOtraForma()
    {
        List<Punto3> girada = [new(0, 0, 0), new(0, 1, 0), new(-0.3, 1, 0)];
        Assert.Equal(3, Armaduras.Agrupar([Ele(0), Ele(0.2, 1.1), girada, Ele(0.4)]).Count);
    }

    [Fact]
    public void LimpiarQuitaRepetidosYPuntosEnMediaRecta()
    {
        var p = Armaduras.Limpiar([new(0, 0, 0), new(1, 0, 0), new(1, 0, 0), new(2, 0, 0), new(2, 1, 0)]);
        Assert.Equal([new Punto3(0, 0, 0), new Punto3(2, 0, 0), new Punto3(2, 1, 0)], p);
        Assert.Empty(Armaduras.Limpiar([new(1, 1, 1), new(1, 1, 1)]));
    }

    [Theory]
    [InlineData(Math.PI / 2, 4)]
    [InlineData(-3 * Math.PI / 4, 6)]
    [InlineData(0.1, 2)]
    [InlineData(2 * Math.PI, 16)]
    public void UnDoblezVaEnTramosCortos(double angulo, int tramos) => Assert.Equal(tramos, Armaduras.Tramos(angulo));

    private static ArmaduraExportada Estribos() => new()
    {
        UniqueId = Uid, ElementId = 168594, NombreTipo = "10 mm", EsEstribo = true, Diametro = 0.01, LargoTotal = 100,
        Forma = "T1", ElementoArmado = Uid, NombreElementoArmado = "Pilares estructurales 30 x 30 · C1",
        Varillas = Armaduras.Agrupar([Ele(0), Ele(0.15)]),
    };

    [Fact]
    public void ElElementoLlevaSusEjesYSusDatos()
    {
        var modelo = new JsonObject { ["elements"] = new JsonObject() };
        Armaduras.Anadir(modelo, [Estribos()]);
        PaqueteParametros.Anadir(modelo, Armaduras.Datos([Estribos()]));
        var e = modelo["elements"]!["rebars"]![0]!;
        Assert.Equal("stirrupTie", e["style"]!.GetValue<string>());
        Assert.Equal(0.15, e["bars"]![0]!["offsets"]![1]![2]!.GetValue<double>());
        Assert.Equal(3, e["bars"]![0]!["points"]!.AsArray().Count);
        Assert.Equal((Uid, "OST_Rebar"), Assert.Single(PaqueteParametros.Elementos(modelo)));
        var datos = e["parameters"]!;
        Assert.Equal(10.0, datos["Diámetro de varilla (mm)"]!.GetValue<double>());
        Assert.Equal(2, datos["Cantidad de varillas"]!.GetValue<int>());
        Assert.Equal(61.65, datos["Peso de acero (kg)"]!.GetValue<double>());     // 0,617 kg/m el de 10 mm
    }

    [Fact]
    public void SinArmadurasNoSeAnadeNada()
    {
        var modelo = new JsonObject { ["elements"] = new JsonObject() };
        Armaduras.Anadir(modelo, []);
        Assert.Null(modelo["elements"]!["rebars"]);
        Assert.Empty(Armaduras.Datos([]).Definiciones);
    }

    [Fact]
    public void ElAsistenteOfreceLasArmaduras() => Assert.True(Catalogo.Buscar(Armaduras.Categoria)!.ExportaHoy);
}
