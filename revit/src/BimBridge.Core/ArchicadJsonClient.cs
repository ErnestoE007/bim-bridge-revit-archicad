using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Cliente mínimo de la API JSON de Archicad (http://localhost:19723).
/// Lo usa la prueba P6 para saber si Revit puede hablar directo con Archicad.
/// </summary>
public sealed class ArchicadJsonClient : IDisposable
{
    public const int PuertoPorDefecto = 19723;

    private readonly HttpClient _http;
    private readonly Uri _uri;

    public ArchicadJsonClient(int puerto = PuertoPorDefecto, TimeSpan? timeout = null, HttpMessageHandler? handler = null)
    {
        _http = handler is null ? new HttpClient() : new HttpClient(handler);
        _http.Timeout = timeout ?? TimeSpan.FromSeconds(3);
        _uri = new Uri($"http://127.0.0.1:{puerto}");
    }

    /// <summary>Envía un comando de la API oficial (p. ej. "API.IsAlive").</summary>
    public async Task<JsonNode> EjecutarAsync(string comando, JsonObject? parametros = null, CancellationToken ct = default)
    {
        var cuerpo = new JsonObject { ["command"] = comando };
        if (parametros is not null) cuerpo["parameters"] = parametros;

        using var contenido = new StringContent(cuerpo.ToJsonString(), Encoding.UTF8, "application/json");
        using var respuesta = await _http.PostAsync(_uri, contenido, ct).ConfigureAwait(false);
        respuesta.EnsureSuccessStatusCode();
        var texto = await respuesta.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        var json = JsonNode.Parse(texto) ?? throw new InvalidOperationException("Respuesta vacía de Archicad.");
        if (json["succeeded"]?.GetValue<bool>() != true)
        {
            var mensaje = json["error"]?["message"]?.GetValue<string>() ?? texto;
            throw new InvalidOperationException($"Archicad rechazó '{comando}': {mensaje}");
        }
        return json["result"] ?? new JsonObject();
    }

    /// <summary>Envía un comando de Tapir a través de API.ExecuteAddOnCommand.</summary>
    public async Task<JsonNode> EjecutarTapirAsync(string comando, JsonObject? parametros = null, CancellationToken ct = default)
    {
        var p = new JsonObject
        {
            ["addOnCommandId"] = new JsonObject
            {
                ["commandNamespace"] = "TapirCommand",
                ["commandName"] = comando,
            },
            ["addOnCommandParameters"] = parametros ?? new JsonObject(),
        };
        var resultado = await EjecutarAsync("API.ExecuteAddOnCommand", p, ct).ConfigureAwait(false);
        return resultado["addOnCommandResponse"] ?? new JsonObject();
    }

    /// <summary>Resultado de la prueba de conexión P6.</summary>
    public sealed record EstadoConexion(bool Vivo, string? VersionArchicad, string? VersionTapir, string? Error);

    public async Task<EstadoConexion> ProbarConexionAsync(CancellationToken ct = default)
    {
        try
        {
            var vivo = await EjecutarAsync("API.IsAlive", null, ct).ConfigureAwait(false);
            if (vivo["isAlive"]?.GetValue<bool>() != true)
                return new EstadoConexion(false, null, null, "Archicad respondió pero no está listo.");

            string? versionAc = null;
            var info = await EjecutarAsync("API.GetProductInfo", null, ct).ConfigureAwait(false);
            if (info["version"] is JsonNode v)
                versionAc = $"{v} build {info["buildNumber"]} ({info["languageCode"]})";

            string? versionTapir = null;
            string? error = null;
            try
            {
                var t = await EjecutarTapirAsync("GetAddOnVersion", null, ct).ConfigureAwait(false);
                versionTapir = t["version"]?.GetValue<string>();
            }
            catch (InvalidOperationException ex)
            {
                error = "Archicad responde, pero Tapir no: " + ex.Message;
            }
            return new EstadoConexion(true, versionAc, versionTapir, error);
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or JsonException or InvalidOperationException)
        {
            return new EstadoConexion(false, null, null, ex.Message);
        }
    }

    public void Dispose() => _http.Dispose();
}
