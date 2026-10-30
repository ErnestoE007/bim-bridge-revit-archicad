using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class VistasTests
{
    private const string Doc = "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01";

    internal static VistaExportada Seccion() => new()
    {
        UniqueId = Doc + "-00031001", Nombre = "A-A", Tipo = "Section", Escala = 50, Plantilla = "",
        Origen = new Punto3(6, 2, 3), Direccion = new Punto3(0, -1, 0), Arriba = new Punto3(0, 0, 1),
        CajaMin = new Punto3(-8, -7, 0), CajaMax = new Punto3(8, 7, 10), CajaActiva = true, Profundidad = 10,
    };

    [Fact]
    public void LaSeccionLlevaSuMarcoYSuCajaDeRecorte()
    {
        var e = PaqueteVistas.Vista(Seccion());
        Assert.Equal("Section", (string)e["viewType"]!);
        Assert.Equal("N", (string)e["route"]!);
        Assert.Equal(-1.0, (double)e["viewDirection"]!["y"]!);
        Assert.Equal(-8.0, (double)e["cropBox"]!["min"]!["x"]!);
        Assert.True((bool)e["cropBox"]!["active"]!);
        Assert.Equal(10.0, (double)e["farClipOffset"]!);
        Assert.Null(e["templateName"]);
    }

    [Fact]
    public void LaPlantaLlevaSuNivelYLasHojasDeDibujoVanComo2D()
    {
        var planta = PaqueteVistas.Vista(new VistaExportada
        {
            UniqueId = Doc + "-00031002", Nombre = "Planta baja", Tipo = "FloorPlan", Escala = 100, NivelUniqueId = Doc + "-00000311",
        });
        Assert.Equal(Doc + "-00000311", (string)planta["levelUniqueId"]!);
        Assert.Null(planta["origin"]);
        var dibujo = PaqueteVistas.Vista(new VistaExportada { UniqueId = Doc + "-00031003", Nombre = "Carpintería", Tipo = "DraftingView", Escala = 10 });
        Assert.Equal("2D", (string)dibujo["route"]!);
        var tres = PaqueteVistas.Vista(new VistaExportada { UniqueId = Doc + "-00031004", Nombre = "{3D}", Tipo = "ThreeD", Escala = 0 });
        Assert.Equal("X", (string)tres["route"]!);
        Assert.Equal(1, (int)tres["scale"]!);
    }

    [Fact]
    public void ElDocumentoTieneVersionYLista()
    {
        var d = PaqueteVistas.Documento([Seccion()]);
        Assert.Equal("4.0.0", (string)d["schemaVersion"]!);
        Assert.Single(d["views"]!.AsArray());
    }

    [Fact]
    public void LasVistas3DVanComoPdfYLasDeCotasComoDwg()
    {
        var tresD = new VistaExportada { UniqueId = Doc + "-00031009", Nombre = "{3D}", Tipo = "ThreeD", Escala = 100 };
        var conCotas = new VistaExportada
        {
            UniqueId = Doc + "-00031010", Nombre = "Planta baja", Tipo = "FloorPlan", Escala = 100,
            Anotaciones = [new CotaExportada(Doc + "-00001066", "linear", [new Punto2(0, 0), new Punto2(4, 0)], "4.00")],
        };
        Assert.Equal("pdf", tresD.FormatoExterno);
        Assert.Equal("dwg", conCotas.FormatoExterno);
        Assert.Null(Seccion().FormatoExterno);

        var usados = new HashSet<string>();
        Assert.Equal("_3D_", PaqueteVistas.NombreExterno(tresD, usados));
        Assert.Equal("_3D_ (2)", PaqueteVistas.NombreExterno(tresD, usados));
        var nodo = PaqueteVistas.Vista(conCotas with { ArchivoExterno = "external/Planta baja.dwg" });
        Assert.Equal("external/Planta baja.dwg", nodo["externalFile"]!.GetValue<string>());
    }
}
