using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class MobiliarioTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    public static readonly MallaExportada Cubo = new(
        [new Punto3(0, 0, 0), new Punto3(1, 0, 0), new Punto3(0, 1, 0), new Punto3(0, 0, 1)],
        [[0, 1, 2], [0, 1, 3], [1, 2, 3], [0, 2, 3]], true);

    public static EjemplarFamiliaExportado Sofa() => new()
    {
        UniqueId = Id + "-00008001", Categoria = "OST_Furniture", Familia = "Sofá 3 plazas", NombreTipo = "210",
        TipoUniqueId = Id + "-0000801f", NivelUniqueId = Id + "-00000137", Ubicacion = new Punto3(1.5, 7.2, 0),
        Giro = Math.PI / 4, Espejado = false, Tamano = new Punto3(2.1, 0.9, 0.8), ClaveGeometria = "familia-" + Id + "-00008001",
    };

    public static FormaGenericaExportada Jardinera() => new()
    {
        UniqueId = Id + "-00008002", Categoria = "OST_GenericModel", Familia = "Jardinera", NivelUniqueId = Id + "-00000137",
        ClaveGeometria = "forma-" + Id + "-00008002",
    };

    [Fact]
    public void ElModeloLlevaLosEjemplaresConSuCuerpoYLasFormasInSitu()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with { Familias = [Sofa()], FormasGenericas = [Jardinera()] };
        var elementos = PaqueteProyecto.Modelo(datos)["elements"]!;
        var f = elementos["familyInstances"]![0]!;
        Assert.Equal("Sofá 3 plazas", (string)f["familyName"]!);
        Assert.Equal(0.785398163, (double)f["rotation"]!);
        Assert.Equal(2.1, (double)f["size"]!["x"]!);
        Assert.Equal("familia-" + Id + "-00008001", (string)f["geometryKey"]!);
        var g = elementos["genericForms"]![0]!;
        Assert.True((bool)g["isInPlace"]!);
        Assert.Equal(1.0, (double)g["transform"]!["basisX"]!["x"]!);
    }
}
