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
/// Dónde está el repositorio de BIM Bridge (config/ y archicad/). Al instalar, la compilación deja
/// repositorio.txt junto al add-in con esa ruta.
/// </summary>
public sealed record Instalacion(string? Repositorio)
{
    public const string Archivo = "repositorio.txt";

    public static Instalacion Leer(string carpetaAddin)
    {
        var ruta = Path.Combine(carpetaAddin, Archivo);
        if (!File.Exists(ruta)) return new Instalacion((string?)null);
        var texto = File.ReadAllText(ruta).Trim();
        return new Instalacion(texto.Length > 0 && Directory.Exists(texto) ? texto : null);
    }

    public string? CarpetaConfig => Repositorio is null ? null : Path.Combine(Repositorio, "config");

    public string? GuionImportacion =>
        Repositorio is null ? null : Path.Combine(Repositorio, "archicad", "importar_desde_revit.py");
}
