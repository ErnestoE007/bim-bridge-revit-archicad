using System.Text.RegularExpressions;

namespace BimBridge.Core;

/// <summary>Reglas sobre la lista de .rvt de «Exportar varios archivos»: cuáles valen y cómo se llama su paquete.</summary>
public static partial class ListaArchivos
{
    /// <summary>Las copias de seguridad de Revit: «Casa.0003.rvt».</summary>
    [GeneratedRegex(@"\.\d{4}\.rvt$", RegexOptions.IgnoreCase)]
    private static partial Regex CopiaDeSeguridad();

    // Sin Path.*: las pruebas corren en Linux, donde «\» no separa carpetas.
    private static readonly char[] Separadores = ['/', '\\'];

    public static string Archivo(string ruta) => ruta[(ruta.LastIndexOfAny(Separadores) + 1)..];

    public static string Carpeta(string ruta)
    {
        var corte = ruta.LastIndexOfAny(Separadores);
        return corte < 0 ? "" : ruta[..corte];
    }

    /// <summary>Nombre del archivo sin «.rvt»: es el título que Revit da al proyecto cuando se abre normalmente.</summary>
    public static string Titulo(string ruta)
    {
        var archivo = Archivo(ruta);
        return archivo.EndsWith(".rvt", StringComparison.OrdinalIgnoreCase) ? archivo[..^4] : archivo;
    }

    /// <summary>Si es un proyecto de Revit y no una copia de seguridad (ni está dentro de una carpeta de ellas).</summary>
    public static bool EsProyecto(string ruta) =>
        ruta.EndsWith(".rvt", StringComparison.OrdinalIgnoreCase)
        && !CopiaDeSeguridad().IsMatch(ruta)
        && !Carpeta(ruta).Split(Separadores).Any(c =>
            c.EndsWith("_backup", StringComparison.OrdinalIgnoreCase) || c.Equals("Revit_temp", StringComparison.OrdinalIgnoreCase));

    /// <summary>Los proyectos de una carpeta y sus subcarpetas, en orden; lo que no se puede leer se salta.</summary>
    public static IReadOnlyList<string> Buscar(string carpeta) =>
        Directory.EnumerateFiles(carpeta, "*.rvt", new EnumerationOptions
            {
                RecurseSubdirectories = true, IgnoreInaccessible = true, MatchCasing = MatchCasing.CaseInsensitive,
            })
            .Where(r => EsProyecto(Path.GetRelativePath(carpeta, r)))
            .Order(StringComparer.CurrentCultureIgnoreCase)
            .ToList();

    /// <summary>
    /// Título de paquete de cada archivo. Dos archivos con el mismo nombre en carpetas distintas escribirían el mismo
    /// paquete y el segundo borraría el primero: esos llevan detrás el nombre de su carpeta.
    /// </summary>
    public static IReadOnlyDictionary<string, string> Titulos(IEnumerable<string> rutas)
    {
        var salida = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var usados = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        // Orden fijo: el nombre no depende de en qué orden se añadieron a la lista.
        var grupos = rutas.Distinct(StringComparer.OrdinalIgnoreCase)
            .GroupBy(Titulo, StringComparer.OrdinalIgnoreCase)
            .OrderBy(g => g.Count()).ThenBy(g => g.Key, StringComparer.OrdinalIgnoreCase);
        foreach (var grupo in grupos)
        {
            foreach (var ruta in grupo.Order(StringComparer.OrdinalIgnoreCase))
            {
                var titulo = Titulo(ruta);
                if (grupo.Count() > 1) titulo += $" ({Archivo(Carpeta(ruta))})";
                var libre = titulo;
                for (var i = 2; !usados.Add(PaqueteProyecto.NombreCarpeta(libre)); i++) libre = $"{titulo} {i}";
                salida[ruta] = libre;
            }
        }
        return salida;
    }
}
