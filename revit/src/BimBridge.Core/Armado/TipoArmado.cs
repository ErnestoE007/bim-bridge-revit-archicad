using System.Globalization;

namespace BimBridge.Core;

public enum ClaseCampo { Diametro, Entero, Centimetros }

/// <summary>
/// Un dato del armado que el usuario puede elegir. Diámetros en mm, largos y separaciones en cm. Con Fraccion el valor
/// puede ser «1/3»: se guarda como -1/3 y se aplica a la luz (vigas) o al alto (columnas) de cada elemento.
/// </summary>
public sealed record Campo(string Clave, string Titulo, ClaseCampo Clase, double Minimo, double Maximo, string Ayuda = "",
    bool Cero = false, bool Fraccion = false, bool Principal = false)
{
    public const string Automatico = "Automático";

    public string Escribir(double v) => v < 0 ? $"1/{Math.Round(-1 / v)}" : v.ToString("0.##", CultureInfo.CurrentCulture);

    /// <summary>Admite coma o punto decimal y, si toca, fracciones. Lanza ArgumentException con el motivo.</summary>
    public double Leer(string? texto)
    {
        var t = (texto ?? "").Trim().Replace(',', '.');
        if (Fraccion && t.StartsWith("1/", StringComparison.Ordinal) && int.TryParse(t[2..].Split(' ')[0], out var n) && n is >= 2 and <= 10) return -1.0 / n;
        if (double.TryParse(t, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var v)
            && ((Cero && v == 0) || (v >= Minimo && v <= Maximo)) && (Clase != ClaseCampo.Entero || v == Math.Floor(v))) return v;
        throw new ArgumentException($"Escribe un número entre {Minimo:0.#} y {Maximo:0.#}{(Cero ? ", o 0 para no ponerlo" : "")}{(Fraccion ? ", o una fracción como 1/3" : "")}.");
    }
}

/// <summary>Tramo del eje (mm) metido en un apoyo: columna, muro o viga que lo sostiene.</summary>
public sealed record Apoyo(double Inicio, double Fin);

/// <summary>
/// Cuerpo del elemento en sus ejes, en mm. Columnas: Ancho y Alto son la sección y Largo la altura, desde abajo. Vigas:
/// Ancho horizontal, Alto vertical y Largo el eje. Zapatas: Ancho y Alto en planta y Largo el espesor, desde abajo.
/// Muros: Ancho es su largo en planta, Alto el espesor y Largo la altura. Losas: Alto es el espesor. Escaleras: Ancho del
/// tramo, Alto el grueso de la losa y Largo su longitud inclinada. Area (m²) es la de una cara de la losa o el muro.
/// </summary>
public sealed record CuerpoArmado(double Ancho, double Alto, double Largo)
{
    public bool Redondo { get; init; }
    public IReadOnlyList<Apoyo> Apoyos { get; init; } = [];
    /// <summary>Columnas y muros: lo que hay de zapata por debajo de la base. 0 = no arranca de una zapata.</summary>
    public double Zapata { get; init; }
    /// <summary>Altura de la columna que sigue encima. 0 = no sigue.</summary>
    public double LargoArriba { get; init; }
    public bool SigueAbajo { get; init; }
    public double Area { get; init; }
}

public readonly record struct P3(double X, double Y, double Z)
{
    public static P3 operator +(P3 a, P3 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
    public static P3 operator -(P3 a, P3 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
    public static P3 operator *(double k, P3 a) => new(k * a.X, k * a.Y, k * a.Z);
    public double Norma => Math.Sqrt(X * X + Y * Y + Z * Z);
}

/// <summary>
/// Barras iguales repartidas a lo largo de Reparto (unitario, perpendicular al plano de la barra) en Tramo mm. Puntos es
/// el eje de la primera. Cerrado = estribo; Ganchos = remates de 135°; Radio = estribo circular centrado en el primer punto.
/// </summary>
public sealed record JuegoBarras(double Diametro, IReadOnlyList<P3> Puntos, P3 Reparto, int Cantidad = 1, double Tramo = 0)
{
    public bool Cerrado { get; init; }
    public bool Ganchos { get; init; }
    public double Radio { get; init; }

    public double LargoBarra
    {
        get
        {
            if (Radio > 0) return 2 * Math.PI * Radio + 2 * Gancho;
            var l = Puntos.Zip(Puntos.Skip(1), (a, b) => (b - a).Norma).Sum();
            if (Cerrado) l += (Puntos[0] - Puntos[^1]).Norma;
            return l + (Ganchos ? 2 * Gancho : 0);
        }
    }

    private double Gancho => Math.Max(6 * Diametro, 75) + 3 * Diametro;
    public double Peso => Cantidad * LargoBarra / 1000 * ArmadoColumna.PesoPorMetro(Diametro);
}

/// <summary>Una capa de malla de losa o muro: Arriba es la cara superior o exterior; Principal, la dirección 1.</summary>
public sealed record CapaMalla(bool Arriba, bool Principal, double Diametro, double Separacion);

/// <summary>Una clase de elemento que se puede armar: qué se elige, qué se propone, qué se revisa y qué se dibuja.</summary>
public abstract class TipoArmado
{
    public abstract string Clave { get; }
    public abstract string Titulo { get; }
    public abstract IReadOnlyList<Campo> Campos { get; }
    public virtual ReglasArmado ReglasIniciales => new();
    /// <summary>Elementos de distinto largo van en filas distintas.</summary>
    public virtual bool SeparaPorLargo => false;
    public virtual bool MuestraLargo => true;

    /// <summary>Armado mínimo respetando lo elegido (clave → valor), o el motivo por el que no se puede.</summary>
    public abstract (Valores? Valores, string? Motivo) Proponer(CuerpoArmado c, ReglasArmado r, IReadOnlyList<double> diametros, IReadOnlyDictionary<string, double> elegido);
    public abstract IReadOnlyList<string> Revisar(CuerpoArmado c, ReglasArmado r, Valores v);
    /// <summary>Barras que se dibujan. Vacío si las medidas no dejan dibujar nada.</summary>
    public virtual IReadOnlyList<JuegoBarras> Barras(CuerpoArmado c, ReglasArmado r, Valores v) => [];
    public virtual IReadOnlyList<CapaMalla> Mallas(CuerpoArmado c, ReglasArmado r, Valores v) => [];
    public abstract string Resumen(CuerpoArmado c, Valores v);

    public virtual string Medidas(CuerpoArmado c) => $"{c.Ancho / 10:0.#} × {c.Alto / 10:0.#} cm";

    public bool SePuedeDibujar(CuerpoArmado c, ReglasArmado r, Valores v) => Barras(c, r, v).Count > 0 || Mallas(c, r, v).Count > 0;

    public double Peso(CuerpoArmado c, ReglasArmado r, Valores v) => Barras(c, r, v).Sum(b => b.Peso)
        + Mallas(c, r, v).Sum(m => c.Area * 1000 / m.Separacion * ArmadoColumna.PesoPorMetro(m.Diametro));

    /// <summary>¿Las barras que hay en el modelo (diámetro y cantidad) son las de este armado? No, si alguien las cambió en Revit.</summary>
    public bool Coincide(CuerpoArmado c, ReglasArmado r, Valores v, IReadOnlyCollection<(double Diametro, int Cantidad)> hay)
    {
        var debe = Barras(c, r, v).GroupBy(b => b.Diametro).Select(g => (D: g.Key, N: g.Sum(b => b.Cantidad))).ToList();
        return debe.Sum(x => x.N) == hay.Sum(x => x.Cantidad)
            && debe.All(x => hay.Where(h => Math.Abs(h.Diametro - x.D) < 0.3).Sum(h => h.Cantidad) == x.N);
    }

    public static readonly IReadOnlyList<TipoArmado> Todos =
        [new TipoColumna(), new TipoColumnaRedonda(), new TipoViga(false), new TipoViga(true), new TipoZapata(), new TipoMalla(ClaseMalla.Losa), new TipoMalla(ClaseMalla.Cimentacion), new TipoMuro(), new TipoEscalera()];

    // --- ayudas comunes ----------------------------------------------------------------------------

    protected static double Cm(double mm, double paso = 5) => Math.Ceiling(mm / 10 / paso - 1e-9) * paso;
    protected static double CmAbajo(double mm, double paso = 5) => Math.Floor(mm / 10 / paso + 1e-9) * paso;
    /// <summary>Un largo en cm o una fracción de la luz, en mm.</summary>
    protected static double Largo(double v, double luz) => v < 0 ? -v * luz : v * 10;

    /// <summary>Traslapo de clase B de ACI 318 (1,3 veces la longitud de desarrollo), en cm.</summary>
    protected static double Traslapo(ReglasArmado r, double d) =>
        Cm(Math.Max(300, 1.3 * r.Fy / ((d <= 19.5 ? 2.1 : 1.7) * Math.Sqrt(r.Fc)) * d));

    /// <summary>Separación (cm, de 2,5 en 2,5) y varilla más fina que dan el área pedida por metro.</summary>
    protected static (double D, double S) Malla(double areaPorMetro, double maxima, double dMin, IReadOnlyList<double> diametros, double? d)
    {
        (double, double) ultima = (d ?? dMin, 10);
        foreach (var x in d is { } fijo ? [fijo] : diametros.Where(q => q >= dMin - 0.5 && q <= 25.5).Order().ToArray())
        {
            ultima = (x, Math.Max(5, CmAbajo(Math.Min(maxima, ArmadoColumna.Area(x) * 1000 / Math.Max(areaPorMetro, 1)), 2.5)));
            if (ultima.Item2 >= 12.5) break;
        }
        return ultima;
    }

    /// <summary>Barras paralelas repartidas en un ancho libre, separadas como mucho lo pedido.</summary>
    protected static (int N, double Tramo) Filas(double ancho, double separacionCm)
    {
        var n = ancho <= 0 ? 0 : (int)Math.Ceiling(ancho / (separacionCm * 10) - 1e-9) + 1;
        return (n, ancho);
    }

    protected static double Dato(IReadOnlyDictionary<string, double> e, string clave, double calculado) => e.TryGetValue(clave, out var v) ? v : calculado;
    protected static double? Quiza(IReadOnlyDictionary<string, double> e, string clave) => e.TryGetValue(clave, out var v) ? v : null;

    protected static IReadOnlyList<double> Reparto(double tramo, int n) =>
        n <= 1 ? [0] : [.. Enumerable.Range(0, n).Select(i => -tramo / 2 + i * tramo / (n - 1))];

    /// <summary>Las varillas más ligeras que dan el área pedida, con separación libre suficiente.</summary>
    protected static (int N, double D)? Varillas(double area, int minimo, double ancho, IEnumerable<double> diametros, double dMin, double? n, double? d)
    {
        (int, double)? mejor = null;
        var acero = double.MaxValue;
        foreach (var x in d is { } fijo ? [fijo] : diametros.Where(q => q >= dMin - 0.5 && q <= 32.5).Order().ToArray())
        for (var k = n is { } f ? (int)f : minimo; k <= (n is { } g ? (int)g : 12); k++)
        {
            var a = k * ArmadoColumna.Area(x);
            if (n is null && a < area) continue;
            if (n is null && k > 1 && (ancho - k * x) / (k - 1) < Math.Max(25, x)) break;
            if (a < acero - 1e-6) (mejor, acero) = ((k, x), a);
            if (n is null) break;
        }
        return mejor;
    }
}

/// <summary>Valores de un armado, por clave de campo. Dos con los mismos valores son iguales.</summary>
public sealed class Valores(IReadOnlyDictionary<string, double> datos) : IEquatable<Valores>
{
    private readonly SortedDictionary<string, double> _datos = new(datos.ToDictionary(p => p.Key, p => p.Value), StringComparer.Ordinal);

    public Valores(params (string Clave, double Valor)[] datos) : this(datos.ToDictionary(d => d.Clave, d => d.Valor)) { }

    public double this[string clave] => _datos.GetValueOrDefault(clave);
    public int N(string clave) => (int)this[clave];
    public Valores Con(string clave, double valor) => new(new Dictionary<string, double>(_datos) { [clave] = valor });
    public Valores Con(IEnumerable<KeyValuePair<string, double>> otros) => otros.Aggregate(this, (v, o) => v.Con(o.Key, o.Value));
    public bool Equals(Valores? o) => o is not null && _datos.SequenceEqual(o._datos);
    public override bool Equals(object? o) => Equals(o as Valores);
    public override int GetHashCode() => _datos.Aggregate(17, (h, p) => HashCode.Combine(h, p.Key, p.Value));
}

/// <summary>
/// El armado escrito en los Comentarios de cada varilla, para poder abrirlo y cambiarlo después:
/// «BIM Bridge · armado de viga · ns=2; ds=14; …; rec=40; fc=21; fy=420; lv=12000».
/// </summary>
public static class TextoArmado
{
    public const string Marca = "BIM Bridge · armado de ";

    public static string Escribir(TipoArmado t, Valores v, ReglasArmado r) => Marca + t.Clave + " · " + string.Join("; ",
        t.Campos.Select(c => (c.Clave, V: v[c.Clave])).Concat([("rec", r.Recubrimiento), ("fc", r.Fc), ("fy", r.Fy), ("lv", r.LargoVarilla)])
            .Select(p => p.Item1 + "=" + p.Item2.ToString("0.######", CultureInfo.InvariantCulture)));

    public static (Valores Valores, ReglasArmado Reglas)? Leer(TipoArmado t, string? texto)
    {
        var inicio = Marca + t.Clave + " · ";
        if (texto is null || !texto.StartsWith(inicio, StringComparison.Ordinal)) return null;
        var d = new Dictionary<string, double>();
        foreach (var par in texto[inicio.Length..].Split(';', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries))
        {
            var i = par.IndexOf('=');
            if (i < 1 || !double.TryParse(par[(i + 1)..], NumberStyles.Float, CultureInfo.InvariantCulture, out var v)) return null;
            d[par[..i]] = v;
        }
        if (t.Campos.Any(c => !d.ContainsKey(c.Clave)) || !d.ContainsKey("rec")) return null;
        var reglas = t.ReglasIniciales with { Recubrimiento = d["rec"] };
        reglas = reglas with
        {
            Fc = d.GetValueOrDefault("fc", reglas.Fc), Fy = d.GetValueOrDefault("fy", reglas.Fy),
            LargoVarilla = d.GetValueOrDefault("lv", reglas.LargoVarilla),
        };
        return (new Valores(t.Campos.ToDictionary(c => c.Clave, c => d[c.Clave] is < 0 and var f ? -1 / Math.Round(-1 / f) : d[c.Clave])), reglas);
    }
}
