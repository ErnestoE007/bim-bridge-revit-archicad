using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class ParametrosTests
{
    [Fact]
    public void LaListaBlancaJuntaComunesYLosDeLaCategoriaSinRepetir()
    {
        var lista = ListaBlanca.Leer("""
            {"schemaVersion": "4.0.0", "propertyGroup": "Revit", "includeTypeParameters": false,
             "common": ["Marca", "Comentarios"], "byCategory": {"OST_Walls": ["Función", "Marca"]}}
            """);
        Assert.Equal("Revit", lista.Grupo);
        Assert.False(lista.IncluirTipo);
        Assert.Equal(["Marca", "Comentarios", "Función"], lista.Nombres("OST_Walls"));
        Assert.Equal(["Marca", "Comentarios"], lista.Nombres("OST_Doors"));
    }

    [Fact]
    public void SinArchivoSeUsaLaListaPorDefecto()
    {
        var lista = ListaBlanca.Cargar(Path.Combine(Path.GetTempPath(), "no-existe-" + Guid.NewGuid()));
        Assert.Contains("Código de montaje", lista.Comunes);
    }

    [Fact]
    public void LosParametrosVanEnCadaElementoYLasDefinicionesEnElModelo()
    {
        var datos = PaqueteProyectoTests.CasoPatron() with { Topografia = [TopografiaTests.Terreno()] };
        var modelo = PaqueteProyecto.Modelo(datos);
        var elementos = PaqueteParametros.Elementos(modelo);
        Assert.Contains(elementos, e => e.Categoria == "OST_Toposolid");
        var uid = TopografiaTests.Terreno().UniqueId;
        var p = new ParametrosExportados(
            new Dictionary<string, IReadOnlyDictionary<string, object?>>
            {
                [uid] = new Dictionary<string, object?> { ["Comentarios"] = "Terreno", ["Área"] = 1200.1234567, ["Ninguno"] = null },
            },
            [new DefinicionParametro("Comentarios", "autodesk.spec:spec.string-2.0.0", "String", "", true, "ALL_MODEL_INSTANCE_COMMENTS"),
             new DefinicionParametro("Área", "autodesk.spec.aec:area-2.0.0", "Double", "m2", true)]);
        PaqueteParametros.Anadir(modelo, p);
        var t = modelo["elements"]!["topography"]![0]!;
        Assert.Equal("Terreno", (string)t["parameters"]!["Comentarios"]!);
        Assert.Equal(1200.123457, (double)t["parameters"]!["Área"]!);
        Assert.True(t["parameters"]!.AsObject().ContainsKey("Ninguno"));
        Assert.Null(t["parameters"]!["Ninguno"]);
        Assert.Equal(2, modelo["parameterDefinitions"]!.AsArray().Count);
        Assert.Equal("ALL_MODEL_INSTANCE_COMMENTS", (string)modelo["parameterDefinitions"]![0]!["builtIn"]!);
    }
}
