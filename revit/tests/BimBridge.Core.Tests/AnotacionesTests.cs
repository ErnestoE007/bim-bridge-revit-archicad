using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class AnotacionesTests
{
    private const string Doc = "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01";

    [Fact]
    public void EnUnaSeccionLaXVaPorLaDerechaDesdeElOrigenDelModeloYLaYEsLaCota()
    {
        // Sección que mira hacia −y (el observador está en +y): la derecha de la vista es −x, como la A-A (P17).
        var p = ProyectorVista.Corte(MarcoOrigen.Identidad, new Punto3(-1, 0, 0), new Punto3(0, 1, 0));
        Assert.Equal(new Punto2(-3, 2.5), p.Punto(new Punto3(3, 7, 2.5)));
        Assert.Equal(new Punto2(0, 0), p.Punto(new Punto3(0, 2, 0)));
    }

    [Fact]
    public void LaPlantaUsaElMarcoDelModelo()
    {
        var marco = new MarcoOrigen(new Punto3(10, 0, 1), 0);
        var p = ProyectorVista.Planta(marco);
        Assert.Equal(new Punto2(1, 9), p.Punto(new Punto3(11, 9, 5)));
        Assert.Equal(Math.PI / 2, p.Angulo(new Punto3(0, 1, 0)), 9);
    }

    [Fact]
    public void UnArcoQueMiraAlObservadorConservaSuSentido()
    {
        var p = ProyectorVista.Dibujo();
        var arco = p.Arco(new Punto3(0, 0, 0), 0.9, new Punto3(0.9, 0, 0), new Punto3(0, 0.9, 0), Math.PI / 2, new Punto3(0, 0, 1));
        Assert.Equal(Math.PI / 2, arco.Angulo!.Value, 9);
        var alReves = p.Arco(new Punto3(0, 0, 0), 0.9, new Punto3(0.9, 0, 0), new Punto3(0, -0.9, 0), Math.PI / 2, new Punto3(0, 0, -1));
        Assert.Equal(-Math.PI / 2, alReves.Angulo!.Value, 9);
    }

    [Fact]
    public void CadaAnotacionSaleConSuTipo()
    {
        var vista = new VistaExportada
        {
            UniqueId = Doc + "-00031002", Nombre = "Planta baja", Tipo = "FloorPlan", Escala = 100, NivelUniqueId = Doc + "-00000311",
            Anotaciones =
            [
                new TextoExportado(Doc + "-00001064", new Punto2(1, 9), "VIVIENDA", 0.0035, 0, "Left"),
                new EtiquetaExportada(Doc + "-00001065", new Punto2(3, -0.8), Doc + "-00001031", "P1", false),
                new CotaExportada(Doc + "-00001066", "linear", [new Punto2(0, 0), new Punto2(4, 0)], "4.00"),
                new LineaDetalleExportada(Doc + "-00001067", new Curva2(new Punto2(0, 0), new Punto2(1, 0)), "Líneas finas"),
                new RegionExportada(Doc + "-00001068",
                    [new BucleExportado([new Punto2(0, 0), new Punto2(1, 0), new Punto2(1, 1)], [])], "Ladrillo", null),
                new NubeExportada(Doc + "-00001069", [new Curva2(new Punto2(0, 0), new Punto2(2, 0)),
                    new Curva2(new Punto2(2, 0), new Punto2(2, 1))], "3", 0.0127),
            ],
        };
        var e = PaqueteVistas.Vista(vista);
        var anotaciones = e["annotations"]!.AsArray();
        Assert.Equal(["text", "tag", "dimension", "detailCurve", "filledRegion", "revisionCloud"], anotaciones.Select(a => (string)a!["kind"]!));
        Assert.Equal(0.0035, (double)anotaciones[0]!["height"]!);
        Assert.Equal(Doc + "-00001031", (string)anotaciones[1]!["taggedUniqueId"]!);
        Assert.Equal("line", (string)anotaciones[3]!["curve"]!["type"]!);
        Assert.Equal(3, anotaciones[4]!["outline"]![0]!["points"]!.AsArray().Count);
        Assert.Equal(2, anotaciones[5]!["curves"]!.AsArray().Count);
        Assert.Equal("3", (string)anotaciones[5]!["revisionNumber"]!);
        Assert.Equal(0.0127, (double)anotaciones[5]!["arcLength"]!);
        Assert.Null(PaqueteVistas.Vista(vista with { Anotaciones = [] })["annotations"]);
    }
}
