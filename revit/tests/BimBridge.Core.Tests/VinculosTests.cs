using System.Text.Json.Nodes;
using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class VinculosTests
{
    [Fact]
    public void ElMarcoDelVinculoEsElDelAnfitrionDespuesDeLaTransformacion()
    {
        var anfitrion = new MarcoOrigen(new Punto3(5, -3, 1.5), 0.4);
        var traslacion = new Punto3(20, 10, -0.5);
        var giro = Math.PI / 6;
        var vinculo = anfitrion.DeVinculo(traslacion, giro);
        foreach (var p in new[] { new Punto3(0, 0, 0), new Punto3(3, 4, 2), new Punto3(-7, 1, 9) })
        {
            var (s, c) = Math.SinCos(giro);
            var enAnfitrion = new Punto3(p.X * c - p.Y * s + traslacion.X, p.X * s + p.Y * c + traslacion.Y, p.Z + traslacion.Z);
            var esperado = anfitrion.Punto(enAnfitrion);
            var obtenido = vinculo.Punto(p);
            Assert.Equal(esperado.X, obtenido.X, 9);
            Assert.Equal(esperado.Y, obtenido.Y, 9);
            Assert.Equal(esperado.Z, obtenido.Z, 9);
        }
        Assert.Equal(anfitrion.Cota(3 + traslacion.Z), vinculo.Cota(3), 9);
    }

    [Fact]
    public void CadaVinculoTieneSuRutaSinRepetir()
    {
        var usadas = new HashSet<string>();
        Assert.Equal("links/Caso Patron - Estructura vecina.bimbridge", Vinculos.Ruta("Caso Patron - Estructura vecina.rvt", usadas));
        Assert.Equal("links/caso patron - estructura vecina (2).bimbridge", Vinculos.Ruta("caso patron - estructura vecina.rvt", usadas));
        Assert.Equal("links/a_b.bimbridge", Vinculos.Ruta("a:b.rvt", usadas));
    }

    [Fact]
    public void ElModeloLlevaLosVinculosConSuTransformacion()
    {
        var modelo = new JsonObject();
        Vinculos.Anadir(modelo, [new VinculoExportado("v1", "Vecina.rvt", new Punto3(20, 10, 0), new Punto3(0, 1, 0), "links/Vecina.bimbridge")]);
        var v = modelo["links"]![0]!;
        Assert.Equal("Vecina.rvt", v["fileName"]!.GetValue<string>());
        Assert.Equal("links/Vecina.bimbridge", v["bimbridgeFile"]!.GetValue<string>());
        Assert.Equal(-1, v["transform"]!["basisY"]!["x"]!.GetValue<double>(), 9);
        Assert.Equal(20, v["transform"]!["origin"]!["x"]!.GetValue<double>(), 9);
    }

    [Fact]
    public void UnAnfitrionSinElementosPropiosExportaSusVinculosConTodo()
    {
        // Casa Larrea MEP: el anfitrión solo tiene vistas y planos; su arquitectura vinculada llegaba vacía.
        var elegidas = new HashSet<string> { "VISTAS", "OST_Sheets", Vinculos.Clave };
        var delVinculo = Vinculos.CategoriasDelVinculo(elegidas, new Dictionary<string, int> { ["VISTAS"] = 30 });
        Assert.Contains("OST_Walls", delVinculo);
        Assert.Contains("OST_LightingFixtures", delVinculo);
        Assert.DoesNotContain("VISTAS", delVinculo);
        Assert.DoesNotContain(Vinculos.Clave, delVinculo);
    }

    [Fact]
    public void LoQueElUsuarioDesmarcoEnElAnfitrionTampocoViajaEnSusVinculos()
    {
        var conteos = new Dictionary<string, int> { ["OST_Walls"] = 10, ["OST_Furniture"] = 5 };
        var delVinculo = Vinculos.CategoriasDelVinculo(new HashSet<string> { "OST_Walls" }, conteos);
        Assert.Contains("OST_Walls", delVinculo);
        Assert.DoesNotContain("OST_Furniture", delVinculo);
        Assert.Contains("OST_Doors", delVinculo);   // el anfitrión no tiene puertas: no se pudo desmarcar
    }
}
