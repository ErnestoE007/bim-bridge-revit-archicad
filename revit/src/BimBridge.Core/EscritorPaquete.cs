using System.Security.Cryptography;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Escribe un paquete .bimbridge como carpeta: los archivos que se le pasen y, al final,
/// manifest.json con la huella SHA-256 de cada uno.
/// </summary>
public sealed class EscritorPaquete
{
    public static readonly JsonSerializerOptions Opciones = new()
    {
        WriteIndented = true,
        // Acentos y eñes tal cual: el archivo lo lee una persona además del inyector.
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    /// <summary>
    /// model.json va sin sangría: en un proyecto real las mallas de las familias son la mayor parte y la sangría
    /// triplicaba el archivo (42 MB en vez de 15 MB en la Casa Larrea), que luego Python tarda en leer.
    /// </summary>
    public static readonly JsonSerializerOptions Compacto = new()
    {
        WriteIndented = false,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    private readonly string _carpeta;
    private readonly JsonArray _contenido = new();

    public EscritorPaquete(string carpeta)
    {
        _carpeta = carpeta;
        Directory.CreateDirectory(carpeta);
    }

    public string Carpeta => _carpeta;

    /// <summary>Escribe <paramref name="documento"/> en <paramref name="rutaRelativa"/> y lo anota en el manifiesto.</summary>
    public void Escribir(string rutaRelativa, string tipo, JsonNode documento)
    {
        var bytes = JsonSerializer.SerializeToUtf8Bytes(documento, tipo == "model" ? Compacto : Opciones);
        var destino = Path.Combine(_carpeta, rutaRelativa.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(Path.GetDirectoryName(destino)!);
        File.WriteAllBytes(destino, bytes);
        _contenido.Add(new JsonObject
        {
            ["path"] = rutaRelativa,
            ["kind"] = tipo,
            ["sha256"] = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant(),
        });
    }

    /// <summary>Completa el manifiesto con la lista de archivos y lo escribe. Devuelve su ruta.</summary>
    public string Terminar(JsonObject manifiesto)
    {
        manifiesto["contents"] = _contenido.DeepClone();
        var ruta = Path.Combine(_carpeta, "manifest.json");
        File.WriteAllBytes(ruta, JsonSerializer.SerializeToUtf8Bytes(manifiesto, Opciones));
        return ruta;
    }
}
