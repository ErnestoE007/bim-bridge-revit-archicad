using System.Text.Json;
using System.Text.Json.Serialization;

namespace BimBridge.Core.Interfaz;

/// <summary>Lo que el asistente recuerda entre una exportación y la siguiente (%AppData%\BimBridge\preferencias.json).</summary>
public sealed record Preferencias
{
    public string Perfil { get; init; } = Catalogo.PerfilPorDefecto;
    /// <summary>Claves desmarcadas a mano. Lo que no está aquí sigue al perfil.</summary>
    public IReadOnlyList<string> Desmarcadas { get; init; } = [];
    public OrigenCoordenadas Origen { get; init; } = OrigenCoordenadas.ProjectBasePoint;
    public string? Carpeta { get; init; }
    public bool AbrirEnArchicad { get; init; } = true;
    public bool PorIfc { get; init; }

    private static readonly JsonSerializerOptions Opciones = new()
    {
        WriteIndented = true,
        Converters = { new JsonStringEnumConverter() },
    };

    public static string RutaPorDefecto => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "BimBridge", "preferencias.json");

    /// <summary>Lee las preferencias; si no existen o están dañadas, devuelve las de fábrica y el motivo.</summary>
    public static (Preferencias Preferencias, string? Problema) Cargar(string ruta)
    {
        if (!File.Exists(ruta)) return (new Preferencias(), null);
        try
        {
            return (JsonSerializer.Deserialize<Preferencias>(File.ReadAllText(ruta), Opciones) ?? new Preferencias(), null);
        }
        catch (JsonException ex)
        {
            return (new Preferencias(), $"Preferencias dañadas en {ruta}; se usan las de fábrica ({ex.Message}).");
        }
    }

    public void Guardar(string ruta)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(ruta)!);
        File.WriteAllText(ruta, JsonSerializer.Serialize(this, Opciones));
    }
}

/// <summary>
/// Dónde están config/ y archicad/ de BIM Bridge. Hay dos casos:
/// <list type="bullet">
/// <item>Equipo de desarrollo: la compilación deja repositorio.txt junto al add-in con la ruta del repositorio,
/// y se usa el Python instalado en Windows.</item>
/// <item>Instalador: el add-in vive en «BIM Bridge\revit\&lt;versión&gt;» y en la carpeta «BIM Bridge» están
/// instalado.json, archicad\, config\ (los mapeos de fábrica) y python\. Esa carpeta es de solo lectura para el
/// usuario, así que sus mapeos se guardan en %AppData%\BimBridge\config.</item>
/// </list>
/// </summary>
public sealed record Instalacion(string? Repositorio, bool DelInstalador = false, string? ConfigUsuario = null)
{
    /// <summary>Lo pone el instalador en la carpeta «BIM Bridge» (el lado Python busca el mismo archivo).</summary>
    public const string Marca = "instalado.json";


    public const string Archivo = "repositorio.txt";

    public static Instalacion Leer(string carpetaAddin)
    {
        var ruta = Path.Combine(carpetaAddin, Archivo);
        if (!File.Exists(ruta))
        {
            var raiz = Path.GetFullPath(Path.Combine(carpetaAddin, "..", ".."));
            return File.Exists(Path.Combine(raiz, Marca))
                ? new Instalacion(raiz, true, ConfigUsuarioPorDefecto)
                : new Instalacion((string?)null);
        }
        var texto = File.ReadAllText(ruta).Trim();
        return new Instalacion(texto.Length > 0 && Directory.Exists(texto) ? texto : null);
    }

    public static string ConfigUsuarioPorDefecto =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "BimBridge", "config");

    public string? CarpetaConfig => ConfigUsuario ?? (Repositorio is null ? null : Path.Combine(Repositorio, "config"));

    /// <summary>El instalador lleva el guion ya compilado (.pyc).</summary>
    public string? GuionImportacion =>
        Repositorio is null ? null : Path.Combine(Repositorio, "archicad", "importar_desde_revit" + (DelInstalador ? ".pyc" : ".py"));

    public string Python => DelInstalador ? Path.Combine(Repositorio!, "python", "python.exe") : "py";

    public string ArgumentosPython => DelInstalador ? "" : "-3.11 ";

    /// <summary>
    /// Copia a la carpeta del usuario los mapeos de fábrica que le falten, sin tocar los que ya tiene.
    /// Devuelve el problema en una frase, o null.
    /// </summary>
    public string? PrepararConfig()
    {
        if (ConfigUsuario is null || Repositorio is null) return null;
        try
        {
            Directory.CreateDirectory(ConfigUsuario);
            foreach (var origen in Directory.EnumerateFiles(Path.Combine(Repositorio, "config"), "*.json"))
            {
                var destino = Path.Combine(ConfigUsuario, Path.GetFileName(origen));
                if (!File.Exists(destino)) File.Copy(origen, destino);
            }
            return null;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            return $"No se pudieron preparar tus mapeos en {ConfigUsuario}: {ex.Message}";
        }
    }
}
