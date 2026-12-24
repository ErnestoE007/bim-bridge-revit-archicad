using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace BimBridge.Core;

/// <summary>Color sRGB, 0…1 por canal.</summary>
public readonly record struct ColorRgb(double R, double G, double B);

/// <summary>
/// Lo que Revit hace con la imagen de una apariencia y Tapir no sabe decirle a Archicad (su Texture solo tiene imagen,
/// tamaño, giro y espejo): se aplica a una copia de la imagen antes de meterla en el paquete.
/// </summary>
/// <param name="Tinte">Color que multiplica toda la apariencia; null: sin tinte.</param>
/// <param name="Mezcla">1: solo la imagen; 0: solo el color de fondo («Atenuación de imagen» de Revit).</param>
/// <param name="Fondo">Color de la apariencia que asoma cuando Mezcla es menor que 1.</param>
/// <param name="Brillo">Factor de brillo de la imagen (1: sin cambio).</param>
/// <param name="CorrerX">Desplazamiento hacia la derecha, en fracción del ancho de la imagen.</param>
/// <param name="CorrerY">Desplazamiento hacia arriba, en fracción del alto de la imagen.</param>
public sealed record AjustesImagen(ColorRgb? Tinte = null, double Mezcla = 1, ColorRgb Fondo = default, double Brillo = 1,
    bool Invertir = false, double CorrerX = 0, double CorrerY = 0)
{
    private const double Tolerancia = 0.0005;

    private bool HayTinte => Tinte is { } t && (t.R < 1 - Tolerancia || t.G < 1 - Tolerancia || t.B < 1 - Tolerancia);
    private bool HayMezcla => Mezcla < 1 - Tolerancia;
    private bool HayBrillo => Math.Abs(Brillo - 1) > Tolerancia;

    /// <summary>No cambia nada: la imagen viaja tal cual.</summary>
    public bool Neutro => !HayTinte && !HayMezcla && !HayBrillo && !Invertir && Corrido(CorrerX) == 0 && Corrido(CorrerY) == 0;

    /// <summary>Identifica la combinación en el nombre del archivo: otra combinación, otro archivo.</summary>
    public string Clave
    {
        get
        {
            static string N(double v) => Math.Round(v, 4).ToString("0.####", CultureInfo.InvariantCulture);
            static string C(ColorRgb c) => $"{N(c.R)},{N(c.G)},{N(c.B)}";
            var texto = string.Join("|", HayTinte ? C(Tinte!.Value) : "", HayMezcla ? N(Mezcla) + ";" + C(Fondo) : "",
                HayBrillo ? N(Brillo) : "", Invertir ? "i" : "", N(Corrido(CorrerX)), N(Corrido(CorrerY)));
            return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(texto)))[..8].ToLowerInvariant();
        }
    }

    /// <summary>
    /// Desplazamiento de Revit pasado a los ejes de la imagen, en fracción de su tamaño. Revit gira la imagen en sentido
    /// horario y la corre después, según los ejes de la cara (medido en Revit 2026).
    /// </summary>
    public static (double X, double Y) Correr(double x, double y, double giro, double ancho, double alto)
    {
        var (sen, cos) = Math.SinCos(giro);
        return ((cos * x - sen * y) / ancho, (sen * x + cos * y) / alto);
    }

    /// <summary>
    /// Aplica los ajustes a píxeles BGRA de 8 bits (sin premultiplicar). Las cuentas van en luz lineal, como en la vista
    /// realista de Revit 2026: con unos muros de prueba, brillo, mezcla y tinte salen iguales con ±2 niveles de 255.
    /// </summary>
    public byte[] Aplicar(byte[] bgra, int ancho, int alto)
    {
        ArgumentOutOfRangeException.ThrowIfNotEqual(bgra.Length, checked(ancho * alto * 4));
        // Cada canal es independiente: una tabla de 256 valores por canal resuelve el color.
        var tinte = HayTinte ? Tinte!.Value : new ColorRgb(1, 1, 1);
        var tablas = new[] { Tabla(tinte.B, Fondo.B), Tabla(tinte.G, Fondo.G), Tabla(tinte.R, Fondo.R) };
        var dx = Pixeles(CorrerX, ancho);
        var dy = Pixeles(CorrerY, alto);
        var salida = new byte[bgra.Length];
        Parallel.For(0, alto, y =>
        {
            var origenY = (y + dy) % alto;               // las filas van de arriba abajo: subir la imagen es leer más abajo
            for (var x = 0; x < ancho; x++)
            {
                var o = (origenY * ancho + (x - dx + ancho) % ancho) * 4;
                var d = (y * ancho + x) * 4;
                salida[d] = tablas[0][bgra[o]];
                salida[d + 1] = tablas[1][bgra[o + 1]];
                salida[d + 2] = tablas[2][bgra[o + 2]];
                salida[d + 3] = bgra[o + 3];
            }
        });
        return salida;
    }

    private byte[] Tabla(double tinte, double fondo)
    {
        var mezcla = HayMezcla ? Math.Clamp(Mezcla, 0, 1) : 1;
        var tabla = new byte[256];
        for (var i = 0; i < 256; i++)
        {
            var luz = Lineal(i / 255.0);
            var lineal = (Invertir ? 1 - luz : luz) * (HayBrillo ? Math.Max(Brillo, 0) : 1);
            lineal = (lineal * mezcla + Lineal(fondo) * (1 - mezcla)) * Lineal(tinte);
            tabla[i] = (byte)Math.Round(Srgb(Math.Clamp(lineal, 0, 1)) * 255);
        }
        return tabla;
    }

    /// <summary>La parte que cuenta de un desplazamiento: la imagen se repite, correrla una vuelta entera es no correrla.</summary>
    private static double Corrido(double f)
    {
        var r = f - Math.Floor(f);
        return r < Tolerancia || r > 1 - Tolerancia ? 0 : r;
    }

    private static int Pixeles(double fraccion, int tamano) => (int)Math.Round(Corrido(fraccion) * tamano) % tamano;

    private static double Lineal(double v) => v <= 0.04045 ? v / 12.92 : Math.Pow((v + 0.055) / 1.055, 2.4);

    private static double Srgb(double v) => v <= 0.0031308 ? v * 12.92 : 1.055 * Math.Pow(v, 1 / 2.4) - 0.055;
}
