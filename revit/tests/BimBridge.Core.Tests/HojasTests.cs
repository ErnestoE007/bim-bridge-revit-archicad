using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class HojasTests
{
    private const string Doc = "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01";

    [Fact]
    public void ElOrigenDeUnaPlantaA1en100CaeDondeLoLlevaLaProyeccion()
    {
        // Planta a 1:100: el punto (0, 0) del modelo cae en (0,11; 0,11) de la hoja y (12, 8) en (0,23; 0,19) (P18).
        (Punto2, Punto2) Par(double x, double y) => (new Punto2(x, y), new Punto2(0.11 + x / 100, 0.11 + y / 100));
        var (origen, giro, escala) = AjusteHoja.Resolver(Par(3, 4), Par(4, 4), Par(3, 5));
        Assert.Equal(0.11, origen.X, 9);
        Assert.Equal(0.11, origen.Y, 9);
        Assert.Equal(0.0, giro, 9);
        Assert.Equal(0.01, escala, 9);
    }

    [Fact]
    public void UnaVistaGiradaDevuelveSuGiro()
    {
        // Girada 90° antihorario: el eje x de la vista va hacia +y de la hoja.
        (Punto2, Punto2) Par(double x, double y) => (new Punto2(x, y), new Punto2(0.3 - y / 50, 0.2 + x / 50));
        var (origen, giro, escala) = AjusteHoja.Resolver(Par(0, 0), Par(1, 0), Par(0, 1));
        Assert.Equal(new Punto2(0.3, 0.2), origen);
        Assert.Equal(Math.PI / 2, giro, 9);
        Assert.Equal(0.02, escala, 9);
    }

    [Fact]
    public void TresPuntosAlineadosNoSirven()
    {
        var a = (new Punto2(0, 0), new Punto2(0, 0));
        Assert.Throws<ArgumentException>(() => AjusteHoja.Resolver(a, (new Punto2(1, 1), new Punto2(1, 1)), (new Punto2(2, 2), new Punto2(2, 2))));
    }

    [Fact]
    public void LaHojaSaleConSuCajetinSusVistasYSusDatos()
    {
        var hoja = new HojaExportada
        {
            UniqueId = Doc + "-00040001", Numero = "A-101", Nombre = "Plantas", Carpetas = ["Arquitectura"],
            Cajetin = new CajetinExportado("A1 métrico", "A1", 0.841, 0.594),
            Parametros = new Dictionary<string, object?> { ["Comprobado por"] = "JE" },
            Vistas = [new VistaColocada(Doc + "-00040002", Doc + "-00031002", new Punto2(0.25, 0.3), new Punto2(0.1, 0.2),
                new Punto2(0.4, 0.4), "None", "1", "Planta baja", new Punto2(0.11, 0.21), 0)],
            Tablas = [new TablaColocada(Doc + "-00040003", Doc + "-00050001", new Punto2(0.6, 0.5))],
            Revisiones = [new RevisionExportada(1, "A", "29/10/2026", "Emisión", "JE", null)],
            TablaRevisiones = new TablaColocada(Doc + "-00040004", "", new Punto2(0.7, 0.2), new Punto2(0.7, 0.15), new Punto2(0.8, 0.2)),
        };
        var e = PaqueteHojas.Hoja(hoja);
        Assert.Equal("A-101", (string)e["number"]!);
        Assert.Equal(0.841, (double)e["titleBlock"]!["width"]!);
        Assert.Equal("Arquitectura", (string)e["browserFolders"]![0]!);
        Assert.Equal("JE", (string)e["parameters"]!["Comprobado por"]!);
        var v = e["viewports"]![0]!;
        Assert.Equal(0.11, (double)v["viewOrigin"]!["x"]!);
        Assert.Equal("Planta baja", (string)v["title"]!);
        Assert.Equal(0.1, (double)v["outline"]!["min"]!["x"]!);
        Assert.Equal(Doc + "-00050001", (string)e["schedules"]![0]!["scheduleUniqueId"]!);
        Assert.Null(e["revisions"]![0]!["issuedTo"]);
        Assert.Equal(0.7, (double)e["revisionSchedule"]!["point"]!["x"]!);
        Assert.Equal(0.15, (double)e["revisionSchedule"]!["outline"]!["min"]!["y"]!);
    }

    [Fact]
    public void ElDocumentoCumpleElContrato()
    {
        var doc = PaqueteHojas.Documento([new HojaExportada { UniqueId = Doc + "-00040001", Numero = "A-101", Nombre = "" }]);
        Assert.Equal("4.0.0", (string)doc["schemaVersion"]!);
        Assert.Equal("A-101", (string)doc["sheets"]![0]!["name"]!);
        Assert.Null(doc["sheets"]![0]!["titleBlock"]);
    }
}
