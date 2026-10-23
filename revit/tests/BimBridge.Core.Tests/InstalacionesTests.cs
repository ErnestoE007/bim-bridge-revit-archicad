using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class InstalacionesTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    public static InstalacionExportada Tuberia() => new()
    {
        UniqueId = Id + "-00009001", Categoria = "OST_PipeCurves", Sistema = "pipe", Familia = "Tuberías", NombreTipo = "Cobre",
        NivelUniqueId = Id + "-00000137", Eje = new Curva3(new Punto3(6.5, 0.5, 0.4), new Punto3(6.5, 3.5, 0.4)),
        Seccion = new SeccionExportada("circular", 0.028, 0.028), NombreSistema = "Agua fría doméstica 1",
        ClaveGeometria = "mep-" + Id + "-00009001",
    };

    public static InstalacionExportada Conducto() => new()
    {
        UniqueId = Id + "-00009002", Categoria = "OST_DuctCurves", Sistema = "duct", NivelUniqueId = Id + "-00000137",
        Eje = new Curva3(new Punto3(1, 6, 2.6), new Punto3(5, 6, 2.6)), Seccion = new SeccionExportada("rectangular", 0.4, 0.3),
        ClaveGeometria = "mep-" + Id + "-00009002",
    };

    [Fact]
    public void ElModeloLlevaLasInstalacionesConSuEjeSuSeccionYSuCuerpo()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with { Instalaciones = [Tuberia(), Conducto()] };
        var mep = PaqueteProyecto.Modelo(datos)["elements"]!["mep"]!;
        Assert.Equal("pipe", (string)mep[0]!["system"]!);
        Assert.Equal("G", (string)mep[0]!["route"]!);
        Assert.Equal(0.028, (double)mep[0]!["section"]!["diameter"]!);
        Assert.Equal("Agua fría doméstica 1", (string)mep[0]!["systemName"]!);
        Assert.Equal(3.5, (double)mep[0]!["axis"]!["end"]!["y"]!);
        Assert.Equal(0.3, (double)mep[1]!["section"]!["depth"]!);
        Assert.Null(mep[1]!["systemName"]);
        Assert.Equal("mep-" + Id + "-00009002", (string)mep[1]!["geometryKey"]!);
    }
}
