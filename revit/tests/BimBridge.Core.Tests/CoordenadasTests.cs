using System.Security.Cryptography;
using System.Text.Json.Nodes;
using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class CoordenadasTests
{
    private const double Tol = 1e-9;

    [Fact]
    public void ElOrigenInternoNoCambiaNada()
    {
        var p = MarcoOrigen.Identidad.Punto(new Punto3(1.5, -2, 3));
        Assert.Equal(new Punto3(1.5, -2, 3), p);
    }

    [Fact]
    public void ElPuntoBaseSeResta()
    {
        var marco = new MarcoOrigen(new Punto3(10, 20, 1.5), 0);
        var p = marco.Punto(new Punto3(12, 23, 4.7));
        Assert.Equal(2, p.X, Tol);
        Assert.Equal(3, p.Y, Tol);
        Assert.Equal(3.2, p.Z, Tol);
        Assert.Equal(-1.5, marco.Cota(0), Tol);
    }

    [Fact]
    public void ConGiroDe90GradosElEjeYInternoPasaASerX()
    {
        // Ejes del origen elegido girados 90° antihorario: su +X es el +Y interno.
        var marco = new MarcoOrigen(new Punto3(0, 0, 0), Math.PI / 2);
        var p = marco.Punto(new Punto3(0, 5, 0));
        Assert.Equal(5, p.X, Tol);
        Assert.Equal(0, p.Y, Tol);
        var v = marco.Vector(new Punto3(1, 0, 0));
        Assert.Equal(0, v.X, Tol);
        Assert.Equal(-1, v.Y, Tol);
    }

    [Fact]
    public void GiroYTraslacionJuntos()
    {
        var marco = new MarcoOrigen(new Punto3(100, 0, 0), Math.PI);
        var p = marco.Punto(new Punto3(103, 4, 0));
        Assert.Equal(-3, p.X, Tol);
        Assert.Equal(-4, p.Y, Tol);
    }

    [Fact]
    public void AvisaPasados10Km()
    {
        Assert.False(MarcoOrigen.EstaLejos(new Punto3(9_999, 0, 0)));
        Assert.True(MarcoOrigen.EstaLejos(new Punto3(8_000, 7_000, 0)));
    }

    [Theory]
    [InlineData(0.0, 1.0, 0.0)]
    [InlineData(-1.0, 0.0, 90.0)]   // norte real hacia −X: girado 90° antihorario
    [InlineData(1.0, 0.0, -90.0)]
    [InlineData(0.0, -1.0, 180.0)]
    public void NorteReal(double x, double y, double grados)
    {
        Assert.Equal(grados, Angulos.Grados(Angulos.NorteReal(x, y)), 1e-9);
    }

    [Fact]
    public void NorteRealDelCasoPatron()
    {
        // 12° antihorario: el norte real apunta a (−sen 12°, cos 12°).
        var a = Angulos.NorteReal(-Math.Sin(12 * Math.PI / 180), Math.Cos(12 * Math.PI / 180));
        Assert.Equal(0.20943951, a, 1e-8);
    }

    [Fact]
    public void NormalizarQuedaEnMenosPiPi()
    {
        Assert.Equal(Math.PI, Angulos.Normalizar(-Math.PI), Tol);
        Assert.Equal(-Math.PI / 2, Angulos.Normalizar(3 * Math.PI / 2), Tol);
    }
}

public class PisosTests
{
    [Fact]
    public void OrdenaPorCotaYAvisaRepetidos()
    {
        var (niveles, avisos) = Pisos.Preparar(new[]
        {
            new NivelExportado("b", "Planta 1", 3.2, true),
            new NivelExportado("a", "Planta baja", 0, true),
            new NivelExportado("c", "planta 1", 6.4, true),
            new NivelExportado("d", "Ref. alero", 6.4, false),
        });
        Assert.Equal(new[] { "a", "b", "d", "c" }, niveles.Select(n => n.UniqueId));
        Assert.Single(avisos);
        Assert.Contains("Planta 1", avisos[0]);
    }

    [Fact]
    public void ElNivelDeReferenciaNoCuentaParaLaMismaCota()
    {
        var (_, avisos) = Pisos.Preparar(new[]
        {
            new NivelExportado("a", "Planta 2", 6.4, true),
            new NivelExportado("b", "Ref", 6.4, false),
        });
        Assert.Empty(avisos);
    }

    [Fact]
    public void SinPlantasDeEdificioAvisa()
    {
        var (_, avisos) = Pisos.Preparar(new[] { new NivelExportado("a", "Ref", 0, false) });
        Assert.Single(avisos);
    }
}

public class EscritorPaqueteTests
{
    [Fact]
    public void EscribeArchivosYManifiestoConHuella()
    {
        var carpeta = Path.Combine(Path.GetTempPath(), "bimbridge-" + Guid.NewGuid().ToString("N"));
        try
        {
            var escritor = new EscritorPaquete(carpeta);
            escritor.Escribir("model.json", "model", new JsonObject { ["name"] = "Vivienda Ñandú" });
            var manifiesto = escritor.Terminar(new JsonObject { ["schemaVersion"] = Contrato.VersionEsquema });

            var texto = File.ReadAllText(Path.Combine(carpeta, "model.json"));
            Assert.Contains("Vivienda Ñandú", texto);
            Assert.DoesNotContain("\n", texto);
            var bytes = File.ReadAllBytes(Path.Combine(carpeta, "model.json"));
            var huella = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
            var leido = JsonNode.Parse(File.ReadAllText(manifiesto))!;
            Assert.Equal(huella, (string)leido["contents"]![0]!["sha256"]!);
            Assert.Equal("model", (string)leido["contents"]![0]!["kind"]!);
        }
        finally
        {
            Directory.Delete(carpeta, true);
        }
    }
}

public class TextosDeEjemploTests
{
    [Theory]
    [InlineData("Fecha de emisión", "Fecha de emisión", "")]
    [InlineData("Introduzca la dirección aquí", "Dirección del proyecto", "")]
    [InlineData("Estado X", "Estado X", "")]
    [InlineData("2026-10-16", "Fecha de emisión", "2026-10-16")]
    [InlineData("Caso Patrón", "Nombre del proyecto", "Caso Patrón")]
    public void Quita_solo_los_textos_de_ejemplo(string valor, string parametro, string esperado) =>
        Xunit.Assert.Equal(esperado, BimBridge.Core.TextosDeEjemplo.Limpiar(valor, parametro));
}
