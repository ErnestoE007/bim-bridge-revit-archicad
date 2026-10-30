using System.Text.Json.Nodes;
using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class IfcTests
{
    [Fact]
    public void ElGlobalIdEsElGuidComprimidoEn22Caracteres()
    {
        Assert.Equal("0000000000000000000000", Ifc.GlobalId(Guid.Empty));
        Assert.Equal("3$$$$$$$$$$$$$$$$$$$$$", Ifc.GlobalId(Guid.Parse("ffffffff-ffff-ffff-ffff-ffffffffffff")));
        Assert.Equal("0000000000000000000001", Ifc.GlobalId(Guid.Parse("00000000-0000-0000-0000-000000000001")));
        Assert.Equal("1000000000000000000000", Ifc.GlobalId(Guid.Parse("40000000-0000-0000-0000-000000000000")));
    }

    [Fact]
    public void LosElementosIfcVanEnSuListaConSuGlobalId()
    {
        var modelo = new JsonObject { ["elements"] = new JsonObject() };
        Ifc.Anadir(modelo, [new ElementoIfc("u1", "OST_StairsRailing", "Barandilla 900", "2Gx0K$0XX0XxS3zM8aq0W7")]);
        Assert.Equal(Ifc.Archivo, modelo["ifcFile"]!.GetValue<string>());
        var e = modelo["elements"]!["ifc"]![0]!;
        Assert.Equal("H", e["route"]!.GetValue<string>());
        Assert.Equal("2Gx0K$0XX0XxS3zM8aq0W7", e["ifcGuid"]!.GetValue<string>());
    }
}
