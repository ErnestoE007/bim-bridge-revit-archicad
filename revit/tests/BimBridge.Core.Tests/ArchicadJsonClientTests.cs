using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json.Nodes;
using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class ArchicadJsonClientTests
{
    /// <summary>Simula Archicad: responde según el comando recibido.</summary>
    private sealed class ArchicadFalso(Func<JsonNode, string> responder) : HttpMessageHandler
    {
        public List<JsonNode> Recibidos { get; } = [];

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            var cuerpo = JsonNode.Parse(await request.Content!.ReadAsStringAsync(ct))!;
            Recibidos.Add(cuerpo);
            return new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(responder(cuerpo), Encoding.UTF8, "application/json"),
            };
        }
    }

    private static string Responder(JsonNode cuerpo) => cuerpo["command"]!.GetValue<string>() switch
    {
        "API.IsAlive" => """{"succeeded":true,"result":{"isAlive":true}}""",
        "API.GetProductInfo" => """{"succeeded":true,"result":{"version":29,"buildNumber":3000,"languageCode":"INT"}}""",
        "API.ExecuteAddOnCommand" => """{"succeeded":true,"result":{"addOnCommandResponse":{"version":"1.7.1"}}}""",
        _ => """{"succeeded":false,"error":{"code":1,"message":"desconocido"}}""",
    };

    [Fact]
    public async Task ProbarConexion_ConArchicadYTapir_DevuelveVersiones()
    {
        var falso = new ArchicadFalso(Responder);
        using var cliente = new ArchicadJsonClient(handler: falso);

        var estado = await cliente.ProbarConexionAsync();

        Assert.True(estado.Vivo);
        Assert.Equal("29 build 3000 (INT)", estado.VersionArchicad);
        Assert.Equal("1.7.1", estado.VersionTapir);
        Assert.Null(estado.Error);
        var tapir = falso.Recibidos.Single(r => r["command"]!.GetValue<string>() == "API.ExecuteAddOnCommand");
        Assert.Equal("TapirCommand", tapir["parameters"]!["addOnCommandId"]!["commandNamespace"]!.GetValue<string>());
        Assert.Equal("GetAddOnVersion", tapir["parameters"]!["addOnCommandId"]!["commandName"]!.GetValue<string>());
    }

    [Fact]
    public async Task ProbarConexion_SinTapir_ReportaElError()
    {
        var falso = new ArchicadFalso(c => c["command"]!.GetValue<string>() == "API.ExecuteAddOnCommand"
            ? """{"succeeded":false,"error":{"code":4011,"message":"Command not found"}}"""
            : Responder(c));
        using var cliente = new ArchicadJsonClient(handler: falso);

        var estado = await cliente.ProbarConexionAsync();

        Assert.True(estado.Vivo);
        Assert.Null(estado.VersionTapir);
        Assert.Contains("Tapir no", estado.Error);
    }

    [Fact]
    public async Task ProbarConexion_SinArchicad_NoLanzaExcepcion()
    {
        // Puerto sin servidor: debe devolver Vivo = false, no reventar.
        using var cliente = new ArchicadJsonClient(puerto: 1, timeout: TimeSpan.FromSeconds(1));
        var estado = await cliente.ProbarConexionAsync();
        Assert.False(estado.Vivo);
        Assert.NotNull(estado.Error);
    }

    [Theory]
    [InlineData("1.7.0", true)]
    [InlineData("1.7.1", true)]
    [InlineData("1.6.9", false)]
    [InlineData(null, false)]
    [InlineData("basura", false)]
    public void VersionTapir_ExigeAlMenos170(string? version, bool esperado) =>
        Assert.Equal(esperado, VersionTapir.EsCompatible(version));
}
