using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class TablasTests
{
    private const string Doc = "2b1e7c55-0f4c-4a1b-9e7a-5d1c3e8f9a01";

    private static TablaExportada Puertas(string nombre = "Tabla de puertas") => new()
    {
        UniqueId = Doc + "-00060001",
        Nombre = nombre,
        Categoria = "OST_Doors",
        Campos = [new CampoTabla("Marca", "Marca", "Marca", "ALL_MODEL_MARK", false, null, false, "none"),
                  new CampoTabla("Ancho", "Ancho", "Ancho", "DOOR_WIDTH", false, null, false, "total")],
        Filtros = [new FiltroTabla("Ancho", "GreaterThan", 0.5)],
        Orden = [new OrdenTabla("Marca", "Ascending", false, true)],
        TotalGeneral = true,
        Cabecera = [["Tabla de puertas", ""]],
        Cuerpo = [["Marca", "Ancho"], ["P1", "0,90"], ["Total: 1", "0,90"]],
        AnchosColumna = [0.025, 0.03],
        AltosCabecera = [0.008],
        AltosCuerpo = [0.006, 0.005, 0.005],
    };

    [Fact]
    public void LaTablaSaleConSuDefinicionYSusCeldas()
    {
        var doc = PaqueteTablas.Documento(Puertas());
        Assert.Equal("OST_Doors", (string?)doc["category"]);
        Assert.Equal("total", (string?)doc["fields"]![1]!["totals"]);
        Assert.Equal("GreaterThan", (string?)doc["filters"]![0]!["operator"]);
        Assert.True((bool)doc["sortGroup"]![0]!["showFooter"]!);
        var tabla = doc["table"]!;
        Assert.Equal("P1", (string?)tabla["body"]![1]![0]);
        Assert.Equal(0.03, (double)tabla["columnWidths"]![1]!);
        Assert.Equal(3, tabla["bodyRowHeights"]!.AsArray().Count);
    }

    [Fact]
    public void LaRutaQuitaLoQueWindowsNoAdmiteYNoRepite()
    {
        var usadas = new HashSet<string>();
        Assert.Equal("schedules/Tabla de puertas.json", PaqueteTablas.Ruta(Puertas(), usadas));
        Assert.Equal("schedules/Tabla de PUERTAS (2).json", PaqueteTablas.Ruta(Puertas("Tabla de PUERTAS"), usadas));
        Assert.Equal("schedules/Puertas_ventanas.json", PaqueteTablas.Ruta(Puertas("Puertas/ventanas"), usadas));
    }
}
