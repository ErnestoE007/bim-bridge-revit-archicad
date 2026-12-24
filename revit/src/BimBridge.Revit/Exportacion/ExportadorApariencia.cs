using System.Windows.Media;
using System.Windows.Media.Imaging;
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

    /// <summary>
    /// La imagen de la apariencia del material, si tiene. `Nombre`: el archivo aunque no se encuentre. `Generado`: el
    /// color sale de un dibujo que calcula Revit (damero, ruido, madera…), sin archivo que copiar.
    /// </summary>
    public static (TexturaExportada? Textura, string? Nombre, string? Generado) Textura(Document doc, Material m, IDictionary<string, string> usadas)
    {
        if (doc.GetElement(m.AppearanceAssetId) is not AppearanceAssetElement ae) return (null, null, null);
        using var asset = ae.GetRenderingAsset();
        var (color, bitmap) = MapaDeColor(asset);
        if (color is null || bitmap is null) return (null, null, null);
        if (bitmap.FindByName(UnifiedBitmap.UnifiedbitmapBitmap) is null) return (null, null, NombreMapa(bitmap));
        var texto = (bitmap.FindByName(UnifiedBitmap.UnifiedbitmapBitmap) as AssetPropertyString)?.Value;
        if (string.IsNullOrWhiteSpace(texto)) return (null, null, null);
        var ruta = texto.Split('|', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries).FirstOrDefault() ?? texto;
        var nombre = ruta[(ruta.LastIndexOfAny(['/', '\\']) + 1)..];
        var origen = Resolver(doc, ruta);
        if (origen is null) return (null, nombre, null);
        var ancho = Distancia(bitmap, UnifiedBitmap.TextureRealWorldScaleX) ?? 1.0;
        var alto = Distancia(bitmap, UnifiedBitmap.TextureRealWorldScaleY) ?? ancho;
        var giro = (bitmap.FindByName(UnifiedBitmap.TextureWAngle) as AssetPropertyDouble)?.Value ?? 0.0;
        var ajustes = Ajustes(asset, color, bitmap, ancho, alto, giro * Math.PI / 180.0);
        return (new TexturaExportada(origen, Tramas.RutaTextura(origen, usadas, ajustes), ancho, alto, giro * Math.PI / 180.0,
            ajustes), nombre, null);
    }

    /// <summary>Tinte, mezcla con el color, brillo, inversión y desplazamiento; null si la imagen se ve tal cual.</summary>
    private static AjustesImagen? Ajustes(Asset asset, AssetProperty color, Asset bitmap, double ancho, double alto, double giro)
    {
        var tinte = Si(asset, "common_Tint_toggle") ? ColorDe(asset.FindByName("common_Tint_color")) : null;
        var mezcla = color.Name == Generic.GenericDiffuse ? Numero(asset, Generic.GenericDiffuseImageFade) ?? 1 : 1;
        var (x, y) = AjustesImagen.Correr(Longitud(bitmap, UnifiedBitmap.TextureRealWorldOffsetX) ?? 0,
            Longitud(bitmap, UnifiedBitmap.TextureRealWorldOffsetY) ?? 0, giro, ancho, alto);
        var ajustes = new AjustesImagen(tinte, mezcla, ColorDe(color) ?? new ColorRgb(1, 1, 1),
            Numero(bitmap, UnifiedBitmap.UnifiedbitmapRGBAmount) ?? 1, Si(bitmap, UnifiedBitmap.UnifiedbitmapInvert), x, y);
        return ajustes.Neutro ? null : ajustes;
    }

    private static bool Si(Asset a, string nombre) => a.FindByName(nombre) is AssetPropertyBoolean { Value: true };

    private static double? Numero(Asset a, string nombre) => a.FindByName(nombre) switch
    {
        AssetPropertyDouble d => d.Value,
        AssetPropertyFloat f => f.Value,
        _ => null,
    };

    private static ColorRgb? ColorDe(AssetProperty? p) =>
        p is AssetPropertyDoubleArray4d c && c.GetValueAsDoubles() is { Count: >= 3 } v ? new ColorRgb(v[0], v[1], v[2]) : null;

    /// <summary>La propiedad de color de la apariencia y el mapa que tiene conectado (imagen o dibujo generado).</summary>
    private static (AssetProperty? Color, Asset? Mapa) MapaDeColor(Asset asset)
    {
        var propiedades = Enumerable.Range(0, asset.Size).Select(i => asset.Get(i))
            .Where(p => Array.IndexOf(PropiedadesColor, p.Name) >= 0)      // solo las de color: no confundir con relieve
            .OrderBy(p => Array.IndexOf(PropiedadesColor, p.Name));
        (AssetProperty?, Asset?) generado = (null, null);
        foreach (var p in propiedades)
        {
            for (var i = 0; i < p.NumberOfConnectedProperties; i++)
            {
                if (p.GetConnectedProperty(i) is not Asset conectado) continue;
                if (conectado.FindByName(UnifiedBitmap.UnifiedbitmapBitmap) is not null) return (p, conectado);
                if (generado.Item1 is null) generado = (p, conectado);
            }
        }
        return generado;
    }

    /// <summary>Nombre en español del dibujo que genera Revit, por su esquema (CheckerSchema, NoiseSchema…).</summary>
    private static string NombreMapa(Asset mapa)
    {
        var esquema = (mapa.FindByName("BaseSchema") as AssetPropertyString)?.Value ?? mapa.Name;
        return esquema.Replace("Schema", "") switch
        {
            "Checker" => "damero", "Gradient" => "degradado", "Marble" => "mármol", "Noise" => "ruido", "Speckle" => "moteado",
            "Tile" => "mosaico", "Wave" => "ondas", "Wood" => "madera", var otro => otro,
        };
    }

    private static double? Distancia(Asset bitmap, string nombre)
    {
        return Longitud(bitmap, nombre) is { } v and > 0 ? v : null;
    }

    private static double? Longitud(Asset bitmap, string nombre)
    {
        if (bitmap.FindByName(nombre) is not AssetPropertyDistance d) return null;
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
                if (t.Ajustes is null) File.Copy(t.Origen, destino, true);
                else if (!File.Exists(destino)) GuardarAjustada(t.Origen, destino, t.Ajustes);
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or NotSupportedException or FileFormatException
                                           or OverflowException)
            {
                avisos.Add($"La textura «{t.Origen}» no se pudo copiar al paquete: {ex.Message}");
            }
        }
        return avisos;
    }

    /// <summary>Escribe la copia de la imagen con los ajustes aplicados, en el mismo formato. El original no se toca.</summary>
    private static void GuardarAjustada(string origen, string destino, AjustesImagen ajustes)
    {
        BitmapSource imagen;
        using (var entrada = File.OpenRead(origen))
            imagen = BitmapFrame.Create(entrada, BitmapCreateOptions.PreservePixelFormat | BitmapCreateOptions.IgnoreColorProfile,
                BitmapCacheOption.OnLoad);
        var bgra = new FormatConvertedBitmap(imagen, PixelFormats.Bgra32, null, 0);
        var paso = checked(bgra.PixelWidth * 4);
        var pixeles = new byte[checked(paso * bgra.PixelHeight)];
        bgra.CopyPixels(pixeles, paso, 0);
        var nueva = BitmapSource.Create(bgra.PixelWidth, bgra.PixelHeight, 96, 96, PixelFormats.Bgra32, null,
            ajustes.Aplicar(pixeles, bgra.PixelWidth, bgra.PixelHeight), paso);
        BitmapEncoder codificador = Path.GetExtension(destino).ToLowerInvariant() switch
        {
            ".jpg" or ".jpeg" => new JpegBitmapEncoder { QualityLevel = 95 },
            ".bmp" => new BmpBitmapEncoder(),
            ".tif" or ".tiff" => new TiffBitmapEncoder(),
            ".png" => new PngBitmapEncoder(),
            var otra => throw new NotSupportedException($"no sé escribir imágenes {otra}"),
        };
        codificador.Frames.Add(BitmapFrame.Create(nueva));
        using var salida = File.Create(destino);
        codificador.Save(salida);
    }
}
