using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class FasesTests
{
    private static readonly string[] Proyecto = ["Existente", "Nueva construcción"];

    [Theory]
    [InlineData(0, null, "Existente")]
    [InlineData(1, null, "Nuevo")]
    [InlineData(0, 1, "Derribo")]
    [InlineData(0, 0, "Derribo")]
    public void ElEstadoDeReformaSeMideContraLaUltimaFase(int creada, int? derribada, string estado) =>
        Assert.Equal(estado, Fases.EstadoReforma(creada, derribada, ultima: 1));

    [Fact]
    public void LaFaseDeDerriboSoloVaSiElElementoSeDerriba()
    {
        var nuevo = Fases.Valores(Proyecto, 1, null);
        Assert.Equal("Nueva construcción", nuevo[Fases.Creacion]);
        Assert.Equal("Nuevo", nuevo[Fases.Estado]);
        Assert.False(nuevo.ContainsKey(Fases.Derribo));

        var derribado = Fases.Valores(Proyecto, 0, 1);
        Assert.Equal("Nueva construcción", derribado[Fases.Derribo]);
        Assert.Equal("Derribo", derribado[Fases.Estado]);
    }

    [Fact]
    public void LasDefinicionesSonTextoDeEjemplar()
    {
        var defs = Fases.Definiciones(conDerribo: true);
        Assert.Equal([Fases.Creacion, Fases.Estado, Fases.Derribo], defs.Select(d => d.Nombre));
        Assert.All(defs, d => Assert.True(d.EsEjemplar && d.Almacenamiento == "String"));
        Assert.Equal(2, Fases.Definiciones(conDerribo: false).Count);
    }

    [Fact]
    public void ElModeloLlevaLasFasesEnOrden()
    {
        var modelo = new System.Text.Json.Nodes.JsonObject();
        Fases.Anadir(modelo, Proyecto);
        Assert.Equal("""[{"name":"Existente","sequence":0},{"name":"Nueva construcción","sequence":1}]""",
            modelo["phases"]!.ToJsonString(new System.Text.Json.JsonSerializerOptions { Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
    }
}
