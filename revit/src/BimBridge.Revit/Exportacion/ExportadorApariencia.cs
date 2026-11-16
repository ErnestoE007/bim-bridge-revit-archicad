using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Visual;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Tramas y texturas de los materiales: la geometría de los patrones de relleno (corte y superficie) y la imagen de
/// la apariencia con su tamaño real. Las imágenes se copian al paquete al escribirlo (textures/).
/// </summary>
public static class ExportadorApariencia
{
    private const double Pie = 0.3048;

    /// <summary>Nombres de las propiedades que llevan el color (y su imagen) en cada tipo de apariencia.</summary>
    private static readonly string[] PropiedadesColor =
    [
        "generic_diffuse", "surface_albedo", "opaque_albedo", "masonrycmu_color", "ceramic_color", "concrete_color",
        "wood_color", "stone_color", "plasticvinyl_color", "metallicpaint_base_color", "hardwood_color",
        "solidglass_transmittance_custom_color", "metal_color", "wallpaint_color", "mirror_tintcolor",
    ];

    public static TramaExportada? Trama(Document doc, ElementId id)
    {
        if (id == ElementId.InvalidElementId || doc.GetElement(id) is not FillPatternElement fpe) return null;
        var fp = fpe.GetFillPattern();
        var lineas = fp.IsSolidFill ? new List<LineaTrama>() : fp.GetFillGrids().Select(g => new LineaTrama(
            g.Angle, g.Origin.U * Pie, g.Origin.V * Pie, g.Offset * Pie, g.Shift * Pie,
            g.GetSegments().Select(s => s * Pie).ToList())).ToList();
        return new TramaExportada(fpe.Name, fp.Target == FillPatternTarget.Model, fp.IsSolidFill, lineas);
    }

    /// <summary>La imagen de la apariencia del material, si tiene. `nombre`: el archivo aunque no se encuentre.</summary>
    public static (TexturaExportada? Textura, string? Nombre) Textura(Document doc, Material m, IDictionary<string, string> usadas)
    {
        if (doc.GetElement(m.AppearanceAssetId) is not AppearanceAssetElement ae) return (null, null);
        using var asset = ae.GetRenderingAsset();
        var bitmap = Bitmap(asset);
        if (bitmap is null) return (null, null);
        var texto = (bitmap.FindByName(UnifiedBitmap.UnifiedbitmapBitmap) as AssetPropertyString)?.Value;
        if (string.IsNullOrWhiteSpace(texto)) return (null, null);
        var ruta = texto.Split('|', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries).FirstOrDefault() ?? texto;
        var nombre = ruta[(ruta.LastIndexOfAny(['/', '\\']) + 1)..];
        var origen = Resolver(doc, ruta);
        if (origen is null) return (null, nombre);
        var ancho = Distancia(bitmap, UnifiedBitmap.TextureRealWorldScaleX) ?? 1.0;
        var alto = Distancia(bitmap, UnifiedBitmap.TextureRealWorldScaleY) ?? ancho;
        var giro = (bitmap.FindByName(UnifiedBitmap.TextureWAngle) as AssetPropertyDouble)?.Value ?? 0.0;
        return (new TexturaExportada(origen, Tramas.RutaTextura(origen, usadas), ancho, alto, giro * Math.PI / 180.0), nombre);
    }

    /// <summary>El primer mapa de bits conectado a la propiedad de color de la apariencia.</summary>
    private static Asset? Bitmap(Asset asset)
    {
        var propiedades = Enumerable.Range(0, asset.Size).Select(i => asset.Get(i)).ToList();
        foreach (var p in propiedades.OrderBy(p => Array.IndexOf(PropiedadesColor, p.Name) is var k && k >= 0 ? k : 999))
        {
            for (var i = 0; i < p.NumberOfConnectedProperties; i++)
            {
                if (p.GetConnectedProperty(i) is Asset conectado && conectado.FindByName(UnifiedBitmap.UnifiedbitmapBitmap) is not null)
                    return conectado;
            }
            if (Array.IndexOf(PropiedadesColor, p.Name) < 0) break;   // solo las de color: no confundir con relieve
        }
        return null;
    }

    private static double? Distancia(Asset bitmap, string nombre)
    {
        if (bitmap.FindByName(nombre) is not AssetPropertyDistance d || d.Value <= 0) return null;
        try
        {
            return UnitUtils.Convert(d.Value, d.GetUnitTypeId(), UnitTypeId.Meters);
        }
        catch (Autodesk.Revit.Exceptions.ArgumentException)
        {
            return d.Value * Pie;   // sin unidad reconocible: Revit la guarda en pies
        }
    }

    /// <summary>Ruta real de la imagen: tal cual, junto al .rvt, o en la biblioteca de materiales de Autodesk.</summary>
    private static string? Resolver(Document doc, string ruta)
    {
        if (Path.IsPathRooted(ruta) && File.Exists(ruta)) return ruta;
        var archivo = ruta[(ruta.LastIndexOfAny(['/', '\\']) + 1)..];
        var relativa = ruta.Replace('/', Path.DirectorySeparatorChar).TrimStart(Path.DirectorySeparatorChar);
        var comunes = new[]
        {
            Environment.GetFolderPath(Environment.SpecialFolder.CommonProgramFilesX86),
            Environment.GetFolderPath(Environment.SpecialFolder.CommonProgramFiles),
        }.Where(c => !string.IsNullOrEmpty(c)).Select(c => Path.Combine(c, "Autodesk Shared", "Materials", "Textures")).ToList();
        var carpetas = new List<string>();
        if (!string.IsNullOrEmpty(doc.PathName) && Path.GetDirectoryName(doc.PathName) is { } junto) carpetas.Add(junto);
        foreach (var c in comunes) carpetas.AddRange([c, Path.Combine(c, "1", "Mats"), Path.Combine(c, "2", "Mats"), Path.Combine(c, "3", "Mats")]);
        foreach (var c in carpetas.Where(Directory.Exists))
        {
            foreach (var candidato in new[] { Path.Combine(c, relativa), Path.Combine(c, archivo) })
                if (File.Exists(candidato)) return candidato;
        }
        // Último intento: buscar el archivo por nombre dentro de la biblioteca de Autodesk.
        foreach (var c in comunes.Where(Directory.Exists))
        {
            var hallado = Directory.EnumerateFiles(c, archivo,
                new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true, MatchCasing = MatchCasing.CaseInsensitive })
                .FirstOrDefault();
            if (hallado is not null) return hallado;
        }
        return null;
    }

    /// <summary>Copia las imágenes al paquete. Devuelve avisos de las que no se pudieron copiar.</summary>
    public static List<string> CopiarTexturas(IEnumerable<MaterialExportado> materiales, string carpeta)
    {
        var avisos = new List<string>();
        foreach (var t in materiales.Select(m => m.Textura).OfType<TexturaExportada>())
        {
            try
            {
                var destino = Path.Combine(carpeta, t.Archivo.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(destino)!);
                File.Copy(t.Origen, destino, true);
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                avisos.Add($"La textura «{t.Origen}» no se pudo copiar al paquete: {ex.Message}");
            }
        }
        return avisos;
    }
}
