using System.Text.Json;
using System.Text.Json.Serialization;

namespace BimBridge.Core.Interfaz;

/// <summary>Un perfil de exportación guardado por el usuario: qué casillas del paso 1 marca y dos opciones del paso 3.</summary>
public sealed record PerfilGuardado
{
    public required string Nombre { get; init; }
    /// <summary>Claves del catálogo marcadas (OST_…, VISTAS…).</summary>
    public IReadOnlyList<string> Marcadas { get; init; } = [];
    public OrigenCoordenadas Origen { get; init; } = OrigenCoordenadas.ProjectBasePoint;
    public bool PorIfc { get; init; }
}

/// <summary>
/// Perfiles de exportación de la oficina (%AppData%\BimBridge\perfiles.json). Se comparten exportándolos a un archivo
/// e importándolo en los demás equipos: los de igual nombre se sustituyen.
/// </summary>
public sealed class PerfilesOficina
{
    public const int Version = 1;
    private readonly List<PerfilGuardado> _perfiles = [];

    public IReadOnlyList<PerfilGuardado> Perfiles => _perfiles;

    private static readonly JsonSerializerOptions Opciones = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        Converters = { new JsonStringEnumConverter() },
    };

    private sealed record Archivo(int Version, IReadOnlyList<PerfilGuardado> Perfiles);

    public static string RutaPorDefecto => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "BimBridge", "perfiles.json");

    public PerfilGuardado? Buscar(string nombre) =>
        _perfiles.FirstOrDefault(p => string.Equals(p.Nombre, nombre, StringComparison.CurrentCultureIgnoreCase));

    /// <summary>Añade o sustituye (por nombre). El nombre no puede ser el de un perfil de fábrica.</summary>
    public void Poner(PerfilGuardado perfil)
    {
        var nombre = perfil.Nombre.Trim();
        if (nombre.Length == 0) throw new ArgumentException("Escribe un nombre para el perfil.");
        if (Catalogo.Perfiles.Keys.Any(k => string.Equals(k, nombre, StringComparison.CurrentCultureIgnoreCase)))
            throw new ArgumentException($"«{nombre}» es un perfil de fábrica: elige otro nombre.");
        var i = _perfiles.FindIndex(p => string.Equals(p.Nombre, nombre, StringComparison.CurrentCultureIgnoreCase));
        perfil = perfil with { Nombre = nombre };
        if (i >= 0) _perfiles[i] = perfil;
        else _perfiles.Add(perfil);
    }

    public bool Quitar(string nombre) =>
        _perfiles.RemoveAll(p => string.Equals(p.Nombre, nombre, StringComparison.CurrentCultureIgnoreCase)) > 0;

    public string Exportar() => JsonSerializer.Serialize(new Archivo(Version, _perfiles), Opciones);

    /// <summary>Añade los perfiles de un archivo exportado. Devuelve cuántos. Lanza FormatException si no es válido.</summary>
    public int Importar(string json)
    {
        Archivo? archivo;
        try
        {
            archivo = JsonSerializer.Deserialize<Archivo>(json, Opciones);
        }
        catch (JsonException ex)
        {
            throw new FormatException($"No es un archivo de perfiles de BIM Bridge: {ex.Message}", ex);
        }
        if (archivo?.Perfiles is null) throw new FormatException("No es un archivo de perfiles de BIM Bridge.");
        var n = 0;
        foreach (var p in archivo.Perfiles.Where(p => !string.IsNullOrWhiteSpace(p.Nombre)))
        {
            try
            {
                Poner(p with { Marcadas = p.Marcadas ?? [] });
                n++;
            }
            catch (ArgumentException)
            {
                // Uno con el nombre de un perfil de fábrica no se importa.
            }
        }
        return n;
    }

    /// <summary>Lee los perfiles; si el archivo no existe o está dañado, devuelve ninguno y el motivo.</summary>
    public static (PerfilesOficina Perfiles, string? Problema) Cargar(string ruta)
    {
        var perfiles = new PerfilesOficina();
        if (!File.Exists(ruta)) return (perfiles, null);
        try
        {
            perfiles.Importar(File.ReadAllText(ruta));
            return (perfiles, null);
        }
        catch (FormatException ex)
        {
            return (new PerfilesOficina(), $"Perfiles dañados en {ruta}; no se usan ({ex.Message}).");
        }
    }

    public void Guardar(string ruta)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(ruta)!);
        File.WriteAllText(ruta, Exportar());
    }
}
