using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class EstructuraTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";
    private const string PlantaBaja = Id + "-00000137";
    private const string Planta1 = Id + "-00000135";

    [Fact]
    public void LaSeccionSaleDeSuAreaNoDelNombre()
    {
        Assert.Equal(new SeccionExportada("rectangular", 0.3, 0.5), GeometriaEstructura.Seccion(0.3, 0.5, 0.15));
        // Un círculo de Ø40 llena π/4 de su caja.
        Assert.Equal(new SeccionExportada("circular", 0.4, 0.4), GeometriaEstructura.Seccion(0.4, 0.4, Math.PI * 0.04));
        // Una doble T de 20 × 10 con alas y alma finas no es ni rectángulo ni círculo.
        Assert.Null(GeometriaEstructura.Seccion(0.1, 0.2, 0.0028));
    }

    [Fact]
    public void LaJustificacionUsaLosNombresDelContrato()
    {
        Assert.Equal(["Top", "Center", "Origin", "Bottom"], Enumerable.Range(0, 4).Select(GeometriaEstructura.JustificacionZ));
        Assert.Equal(["Left", "Center", "Origin", "Right"], Enumerable.Range(0, 4).Select(GeometriaEstructura.JustificacionY));
    }

    public static TipoExportado TipoPilar() => new(Id + "-00001040", "OST_StructuralColumns", "Pilar hormigón", "30 x 30", "System", null, []);
    public static TipoExportado TipoViga() => new(Id + "-00001041", "OST_StructuralFraming", "Viga hormigón", "25 x 50", "System", null, []);
    public static TipoExportado TipoZapata() => new(Id + "-00001042", "OST_StructuralFoundation", "Zapata", "120 x 120", "System", null, []);

    public static ColumnaExportada PilarInclinado() => new()
    {
        UniqueId = Id + "-00005001", Categoria = "OST_StructuralColumns", TipoUniqueId = TipoPilar().UniqueId,
        NivelUniqueId = PlantaBaja, Ubicacion = new Punto3(3, 6, 0), Giro = 0, Seccion = new SeccionExportada("rectangular", 0.3, 0.3),
        DesfaseBase = 0, Altura = 3, NivelSuperiorUniqueId = Planta1, DesfaseSuperior = 0,
        Inclinado = new Curva3(new Punto3(3, 6, 0), new Punto3(3.8, 6, 3)), Estructural = true,
        MaterialUniqueId = Id + "-00001006", Caja = new CajaExportada(new Punto3(2.85, 5.85, 0), new Punto3(3.95, 6.15, 3)),
    };

    public static VigaExportada Viga() => new()
    {
        UniqueId = Id + "-00005002", TipoUniqueId = TipoViga().UniqueId, NivelUniqueId = Planta1,
        Eje = new Curva3(new Punto3(3, 2, 3), new Punto3(9, 2, 3)), Seccion = new SeccionExportada("rectangular", 0.25, 0.5),
        Giro = 0, JustificacionZ = "Top", JustificacionY = "Center",
    };

    public static CimentacionExportada Zapata() => new()
    {
        UniqueId = Id + "-00005003", TipoUniqueId = TipoZapata().UniqueId, NivelUniqueId = PlantaBaja, Clase = "isolated",
        Espesor = 0.5, CotaSuperior = 0, Ubicacion = new Punto3(9, 2, 0), Ancho = 1.2, Largo = 1.2,
    };

    [Fact]
    public void ElModeloLlevaPilaresVigasYCimentaciones()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with
        {
            Columnas = [PilarInclinado(), PilarInclinado() with
            {
                UniqueId = Id + "-00005004", Inclinado = null, Seccion = new SeccionExportada("circular", 0.4, 0.4),
            }],
            Vigas = [Viga()], Cimentaciones = [Zapata()],
        };
        var elementos = PaqueteProyecto.Modelo(datos)["elements"]!;
        var pilar = elementos["columns"]![0]!;
        Assert.Equal("line", (string)pilar["slanted"]!["type"]!);
        Assert.Equal(3.8, (double)pilar["slanted"]!["end"]!["x"]!);
        Assert.Equal("rectangular", (string)pilar["section"]!["shape"]!);
        Assert.Equal(0.4, (double)elementos["columns"]![1]!["section"]!["diameter"]!);
        Assert.Equal("Top", (string)elementos["beams"]![0]!["zJustification"]!);
        Assert.Equal(3.0, (double)elementos["beams"]![0]!["axis"]!["start"]!["z"]!);
        Assert.Equal(0.0, (double)elementos["foundations"]![0]!["topElevation"]!);
        Assert.Equal(0.0, (double)elementos["foundations"]![0]!["rotation"]!);
    }
}
