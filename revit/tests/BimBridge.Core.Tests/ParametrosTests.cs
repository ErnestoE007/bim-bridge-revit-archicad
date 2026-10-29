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

    [Fact]
    public void LosCalculadosSeJuntanConLosParametros()
    {
        var a = new ParametrosExportados(
            new Dictionary<string, IReadOnlyDictionary<string, object?>> { ["u1"] = new Dictionary<string, object?> { ["Marca"] = "P1" } },
            [new DefinicionParametro("Marca", "x", "String", "", true)]);
        var b = new ParametrosExportados(
            new Dictionary<string, IReadOnlyDictionary<string, object?>>
            {
                ["u1"] = new Dictionary<string, object?> { ["Superficie de paso"] = 1.89 },
                ["u2"] = new Dictionary<string, object?> { ["Superficie de paso"] = 2.0 },
            },
            [new DefinicionParametro("Superficie de paso", "autodesk.spec.aec:area-2.0.0", "Double", "m2", true)]);
        var c = a.Con(b);
        Assert.Equal("P1", c.Valores["u1"]["Marca"]);
        Assert.Equal(1.89, c.Valores["u1"]["Superficie de paso"]);
        Assert.Equal(2.0, c.Valores["u2"]["Superficie de paso"]);
        Assert.Equal(["Marca", "Superficie de paso"], c.Definiciones.Select(d => d.Nombre));
    }

    [Fact]
    public void LasOpcionesDeDisenoVanAlModeloYASusElementos()
    {
        var modelo = new System.Text.Json.Nodes.JsonObject
        {
            ["elements"] = new System.Text.Json.Nodes.JsonObject
            {
                ["furniture"] = new System.Text.Json.Nodes.JsonArray(
                    new System.Text.Json.Nodes.JsonObject { ["uniqueId"] = "cama", ["category"] = "OST_Furniture" },
                    new System.Text.Json.Nodes.JsonObject { ["uniqueId"] = "mesa", ["category"] = "OST_Furniture" }),
            },
        };
        PaqueteOpciones.Anadir(modelo, new OpcionesExportadas(
            [new OpcionDiseno("opA", "Dormitorio", "A - Cama al norte", true), new OpcionDiseno("opB", "Dormitorio", "B - Cama al este", false)],
            new Dictionary<string, string> { ["cama"] = "opA" }));
        Assert.Equal(2, modelo["designOptions"]!.AsArray().Count);
        Assert.Equal("opA", (string?)modelo["elements"]!["furniture"]![0]!["designOptionUniqueId"]);
        Assert.Null(modelo["elements"]!["furniture"]![1]!["designOptionUniqueId"]);
    }
}
