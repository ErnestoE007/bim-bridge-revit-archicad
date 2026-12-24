using System.Globalization;
using System.Text.RegularExpressions;

namespace BimBridge.Core;

/// <summary>
/// Reglas del armado mínimo de columnas. Los valores de fábrica son los requisitos de detallado de ACI 318 para
/// pórticos especiales (base de NEC-SE-HM y NSR-10), tomados por el lado más exigente donde dependen de la carga,
/// porque el plugin no conoce las cargas. Longitudes en mm y resistencias en MPa.
/// </summary>
public sealed record ReglasArmado
{
    public double Fc { get; init; } = 21;
    public double Fy { get; init; } = 420;
    /// <summary>Recubrimiento libre hasta la cara de fuera del estribo.</summary>
    public double Recubrimiento { get; init; } = 40;
    /// <summary>Acero longitudinal mínimo respecto a la sección (0.01 = 1 %).</summary>
    public double CuantiaMinima { get; init; } = 0.01;
    /// <summary>Por encima se avisa: cumple ACI (hasta 6 %), pero no caben bien los traslapos.</summary>
    public double CuantiaRecomendada { get; init; } = 0.03;
    public double CuantiaMaxima { get; init; } = 0.06;
    public double DimensionMinima { get; init; } = 300;
    public double DiametroLongitudinalMinimo { get; init; } = 14;
    public double DiametroEstriboMinimo { get; init; } = 10;
    /// <summary>Separación máxima entre ejes de varillas; todas van sujetas por una esquina de estribo o un gancho.</summary>
    public double SeparacionMaximaVarillas { get; init; } = 200;
    public double SeparacionMaximaConfinada { get; init; } = 100;
    public double SeparacionMaximaCentral { get; init; } = 150;
    /// <summary>Por debajo cuesta vibrar el hormigón: antes de bajar de aquí se prueban más varillas o estribos más gruesos.</summary>
    public double SeparacionPractica { get; init; } = 70;
}

/// <summary>Columna rectangular: Ancho en su eje X local y Fondo en su eje Y local (mm).</summary>
public sealed record SeccionColumna(double Ancho, double Fondo, double Largo);

/// <summary>Armado de una columna. VarillasX y VarillasY cuentan las de cada cara, con las esquinas incluidas.</summary>
public sealed record ArmadoColumna(
    double Diametro, int VarillasX, int VarillasY, double DiametroEstribo,
    double SeparacionConfinada, double SeparacionCentral, double LongitudConfinada)
{
    public int Varillas => 2 * (VarillasX + VarillasY) - 4;
    public double Acero => Varillas * Area(Diametro);

    public static double Area(double diametro) => Math.PI * diametro * diametro / 4;

    /// <summary>Peso de la varilla en kg por metro (7850 kg/m³).</summary>
    public static double PesoPorMetro(double diametro) => Area(diametro) * 7850e-6;
}

/// <summary>Lo que el usuario fija de antemano (mm); lo que queda en null lo propone el plugin.</summary>
public sealed record EleccionArmado
{
    public double? Diametro { get; init; }
    public double? DiametroEstribo { get; init; }
    public double? SeparacionConfinada { get; init; }
    public double? SeparacionCentral { get; init; }
    public double? LongitudConfinada { get; init; }
    /// <summary>Estribos juntos en el tercio de abajo y en el de arriba. Manda sobre LongitudConfinada.</summary>
    public bool ExtremosAUnTercio { get; init; }

    /// <summary>Pone lo elegido en los estribos de un armado; lo demás, según la norma.</summary>
    public ArmadoColumna Estribos(SeccionColumna s, ReglasArmado r, ArmadoColumna a)
    {
        var norma = CalculoArmado.ConEstribos(s, r, a.Diametro, a.VarillasX, a.VarillasY, a.DiametroEstribo);
        return a with
        {
            SeparacionConfinada = SeparacionConfinada ?? norma.SeparacionConfinada,
            SeparacionCentral = SeparacionCentral ?? norma.SeparacionCentral,
            LongitudConfinada = ExtremosAUnTercio ? Math.Round(s.Largo / 30) * 10 : LongitudConfinada ?? norma.LongitudConfinada,
        };
    }
}

/// <summary>
/// El armado escrito en los Comentarios de cada varilla, para poder abrirlo y cambiarlo después:
/// «2x4 Ø16, estribo Ø10 a 70/90/550, rec 40, fc 21, fy 420» (mm y MPa).
/// </summary>
public static partial class TextoArmado
{
    public static string Escribir(ArmadoColumna a, ReglasArmado r) => string.Create(CultureInfo.InvariantCulture,
        $"{a.VarillasX}x{a.VarillasY} Ø{a.Diametro}, estribo Ø{a.DiametroEstribo} a {a.SeparacionConfinada}/{a.SeparacionCentral}/{a.LongitudConfinada}, rec {r.Recubrimiento}, fc {r.Fc}, fy {r.Fy}");

    public static (ArmadoColumna Armado, ReglasArmado Reglas)? Leer(string texto)
    {
        var m = Formato().Match(texto);
        if (!m.Success) return null;
        var n = m.Groups.Cast<Group>().Skip(1).Select(g => double.Parse(g.Value, CultureInfo.InvariantCulture)).ToArray();
        return (new ArmadoColumna(n[2], (int)n[0], (int)n[1], n[3], n[4], n[5], n[6]),
            new ReglasArmado { Recubrimiento = n[7], Fc = n[8], Fy = n[9] });
    }

    [GeneratedRegex(@"(\d{1,3})x(\d{1,3}) Ø([\d.]+), estribo Ø([\d.]+) a ([\d.]+)/([\d.]+)/([\d.]+), rec ([\d.]+), fc ([\d.]+), fy ([\d.]+)$")]
    private static partial Regex Formato();
}

/// <summary>Cotas (mm desde la base) de un grupo de estribos iguales y separados por igual.</summary>
public sealed record TramoEstribos(double Inicio, double Fin, int Cantidad)
{
    public double Separacion => Cantidad > 1 ? (Fin - Inicio) / (Cantidad - 1) : 0;
}

public static class CalculoArmado
{
    /// <summary>Diámetros milimétricos comerciales que se ofrecen si el proyecto no trae tipos de varilla.</summary>
    public static readonly IReadOnlyList<double> DiametrosComerciales = [10, 12, 14, 16, 18, 20, 22, 25, 28, 32];

    /// <summary>Distancia del primer y último estribo a la cara de la columna.</summary>
    public const double PrimerEstribo = 50;
    private const double Tolerancia = 0.5;

    /// <summary>El armado mínimo más ligero que cumple las reglas, o el motivo por el que no hay ninguno.</summary>
    public static (ArmadoColumna? Armado, string? Motivo) Proponer(SeccionColumna s, ReglasArmado r, IReadOnlyList<double> diametros,
        EleccionArmado? eleccion = null)
    {
        var e = eleccion ?? new EleccionArmado();
        // Un diámetro elegido por el usuario se respeta aunque sea menor que el mínimo: Revisar lo avisa.
        var varillas = e.Diametro is { } dv ? [dv] : diametros.Where(d => d >= r.DiametroLongitudinalMinimo - Tolerancia && d <= 36).Order().ToArray();
        var estribos = e.DiametroEstribo is { } dt ? [dt] : diametros.Where(d => d >= r.DiametroEstriboMinimo - Tolerancia && d <= 16.5).Order().ToArray();
        if (s.Ancho <= 0 || s.Fondo <= 0 || s.Largo <= 2 * PrimerEstribo) return (null, "La columna es demasiado pequeña para armarla.");
        ArmadoColumna? mejor = null;
        var mejorPeso = double.MaxValue;
        foreach (var separacionMinima in e.SeparacionConfinada is null ? new[] { r.SeparacionPractica, 50.0 } : [0.0])
        {
            foreach (var de in estribos)
            foreach (var d in varillas)
            {
                if (e.DiametroEstribo is null && (de < EstriboMinimo(d, r) - Tolerancia || (de > d && e.Diametro is null))) continue;
                for (var nx = Minimo(s.Ancho, d, de, r); nx <= 12 && LibreEntre(s.Ancho, nx, d, de, r) >= LibreMinimo(d); nx++)
                for (var ny = Minimo(s.Fondo, d, de, r); ny <= 12 && LibreEntre(s.Fondo, ny, d, de, r) >= LibreMinimo(d); ny++)
                {
                    var norma = ConEstribos(s, r, d, nx, ny, de);
                    var cuantia = norma.Acero / (s.Ancho * s.Fondo);
                    if (cuantia < r.CuantiaMinima || cuantia > r.CuantiaMaxima || norma.SeparacionConfinada < separacionMinima) continue;
                    var a = e.Estribos(s, r, norma);
                    if (!SePuedeDibujar(s, r, a)) continue;
                    var peso = Peso(s, r, a);
                    if (peso >= mejorPeso - 1e-9) continue;
                    (mejor, mejorPeso) = (a, peso);
                }
            }
            if (mejor is not null) return (mejor, null);
        }
        return (null, "Ninguna combinación de las varillas disponibles cumple: revisa sección, recubrimiento y resistencias.");
    }

    /// <summary>Completa los estribos (separaciones y zona confinada) de unas varillas ya elegidas.</summary>
    public static ArmadoColumna ConEstribos(SeccionColumna s, ReglasArmado r, double d, int nx, int ny, double de)
    {
        var confinada = Math.Min(Math.Min(s.Ancho, s.Fondo) / 4, Math.Min(6 * d, r.SeparacionMaximaConfinada));
        confinada = Math.Min(confinada, SeparacionPorConfinamiento(s, r, nx, ny, de));
        confinada = Math.Floor(confinada / 10 + 1e-9) * 10;
        var central = Math.Floor(Math.Min(6 * d, r.SeparacionMaximaCentral) / 10 + 1e-9) * 10;
        return new ArmadoColumna(d, nx, ny, de, confinada, Math.Max(central, confinada), LongitudConfinada(s));
    }

    /// <summary>Lo: la mayor de la dimensión mayor, un sexto del largo y 450 mm, redondeada a 50 mm hacia arriba.</summary>
    public static double LongitudConfinada(SeccionColumna s) =>
        Math.Ceiling(Math.Max(Math.Max(s.Ancho, s.Fondo), Math.Max(s.Largo / 6, 450)) / 50 - 1e-9) * 50;

    /// <summary>Separación a la que los estribos y ganchos dan el área Ash que pide el confinamiento, en las dos direcciones.</summary>
    public static double SeparacionPorConfinamiento(SeccionColumna s, ReglasArmado r, int nx, int ny, double de)
    {
        var (bx, by) = (s.Ancho - 2 * r.Recubrimiento, s.Fondo - 2 * r.Recubrimiento);
        if (bx <= 0 || by <= 0) return 0;
        var relacion = r.Fc / r.Fy;
        var cuantia = Math.Max(0.3 * (s.Ancho * s.Fondo / (bx * by) - 1) * relacion, 0.09 * relacion);
        var area = ArmadoColumna.Area(de);
        // Las ramas paralelas a Y (una por varilla de la cara X) confinan el ancho bx, y al revés.
        return Math.Min(nx * area / (cuantia * bx), ny * area / (cuantia * by));
    }

    /// <summary>Lo que el armado incumple o conviene mirar. Vacío = cumple los mínimos.</summary>
    public static IReadOnlyList<string> Revisar(SeccionColumna s, ReglasArmado r, ArmadoColumna a)
    {
        var avisos = new List<string>();
        if (a.VarillasX < 2 || a.VarillasY < 2) return ["Hacen falta al menos 2 varillas por cara."];
        if (a.Diametro <= 0 || a.DiametroEstribo <= 0 || a.SeparacionConfinada <= 0 || a.SeparacionCentral <= 0)
            return ["Los diámetros y las separaciones tienen que ser mayores que cero."];
        var (lx, ly) = (LibreEntre(s.Ancho, a.VarillasX, a.Diametro, a.DiametroEstribo, r), LibreEntre(s.Fondo, a.VarillasY, a.Diametro, a.DiametroEstribo, r));
        if (Math.Min(lx, ly) < LibreMinimo(a.Diametro))
            avisos.Add($"Las varillas no caben: quedan {Math.Min(lx, ly):0} mm libres y hacen falta {LibreMinimo(a.Diametro):0}.");
        var cuantia = a.Acero / (s.Ancho * s.Fondo);
        if (cuantia < r.CuantiaMinima) avisos.Add($"Poco acero: {cuantia:P1} de la sección; el mínimo es {r.CuantiaMinima:P1}.");
        else if (cuantia > r.CuantiaMaxima) avisos.Add($"Demasiado acero: {cuantia:P1} de la sección; el máximo es {r.CuantiaMaxima:P1}.");
        else if (cuantia > r.CuantiaRecomendada) avisos.Add($"Acero alto ({cuantia:P1}): puede congestionar los traslapos.");
        if (Math.Min(s.Ancho, s.Fondo) < r.DimensionMinima - Tolerancia)
            avisos.Add($"El lado menor mide {Math.Min(s.Ancho, s.Fondo):0} mm; el mínimo sismorresistente es {r.DimensionMinima:0}.");
        if (a.Diametro < r.DiametroLongitudinalMinimo - Tolerancia) avisos.Add($"Varilla fina: el mínimo es {r.DiametroLongitudinalMinimo:0} mm.");
        if (a.DiametroEstribo < EstriboMinimo(a.Diametro, r) - Tolerancia) avisos.Add($"Estribo fino: el mínimo es {EstriboMinimo(a.Diametro, r):0} mm.");
        var ejes = Math.Max(lx, ly) + a.Diametro;
        if (ejes > r.SeparacionMaximaVarillas + Tolerancia) avisos.Add($"Varillas muy separadas: {ejes:0} mm entre ejes; el máximo es {r.SeparacionMaximaVarillas:0}.");
        var ideal = ConEstribos(s, r, a.Diametro, a.VarillasX, a.VarillasY, a.DiametroEstribo);
        if (a.SeparacionConfinada > ideal.SeparacionConfinada + Tolerancia)
            avisos.Add($"Estribos de los extremos muy separados: el máximo es {ideal.SeparacionConfinada:0} mm.");
        if (a.SeparacionCentral > ideal.SeparacionCentral + Tolerancia)
            avisos.Add($"Estribos del centro muy separados: el máximo es {ideal.SeparacionCentral:0} mm.");
        if (a.LongitudConfinada < ideal.LongitudConfinada - Tolerancia)
            avisos.Add($"Zona de estribos juntos corta: el mínimo es {ideal.LongitudConfinada:0} mm en cada extremo.");
        return avisos;
    }

    /// <summary>Un armado que se puede dibujar aunque no cumpla la norma (las varillas caben y las medidas son positivas).</summary>
    public static bool SePuedeDibujar(SeccionColumna s, ReglasArmado r, ArmadoColumna a) =>
        a is { VarillasX: >= 2, VarillasY: >= 2, Diametro: > 0, DiametroEstribo: > 0, SeparacionConfinada: >= 30, SeparacionCentral: >= 30, LongitudConfinada: >= 0 }
        && LibreEntre(s.Ancho, a.VarillasX, a.Diametro, a.DiametroEstribo, r) > 0
        && LibreEntre(s.Fondo, a.VarillasY, a.Diametro, a.DiametroEstribo, r) > 0;

    /// <summary>Posición de los ejes de las varillas de una cara, desde el centro de la columna.</summary>
    public static IReadOnlyList<double> Posiciones(double lado, int n, double d, double de, ReglasArmado r)
    {
        var tramo = Tramo(lado, d, de, r);
        return [.. Enumerable.Range(0, n).Select(i => -tramo / 2 + i * tramo / (n - 1))];
    }

    /// <summary>
    /// Estribos en tres tramos: juntos abajo, normales en el centro y juntos arriba. Ninguno se repite en los límites
    /// y el hueco entre tramos nunca supera la separación del centro.
    /// </summary>
    public static IReadOnlyList<TramoEstribos> Tramos(double largo, ArmadoColumna a)
    {
        var (inicio, fin) = (PrimerEstribo, largo - PrimerEstribo);
        var lo = Math.Max(a.LongitudConfinada, PrimerEstribo);
        if (fin - inicio <= 0) return [];
        if (2 * lo >= largo - a.SeparacionCentral) return [Repartir(inicio, fin, a.SeparacionConfinada)];
        var abajo = Repartir(inicio, lo, a.SeparacionConfinada);
        var arriba = Repartir(largo - lo, fin, a.SeparacionConfinada);
        var huecos = (int)Math.Ceiling((arriba.Inicio - abajo.Fin) / a.SeparacionCentral - 1e-9);
        if (huecos < 2) return [abajo, arriba];
        var paso = (arriba.Inicio - abajo.Fin) / huecos;
        return [abajo, new TramoEstribos(abajo.Fin + paso, arriba.Inicio - paso, huecos - 1), arriba];
    }

    /// <summary>Peso total en kg de varillas, estribos y ganchos de una columna, sin traslapos ni desperdicio.</summary>
    public static double Peso(SeccionColumna s, ReglasArmado r, ArmadoColumna a)
    {
        var (bx, by) = (s.Ancho - 2 * r.Recubrimiento, s.Fondo - 2 * r.Recubrimiento);
        var gancho = Math.Max(6 * a.DiametroEstribo, 75) + 3 * a.DiametroEstribo;
        var porNivel = 2 * (bx + by) + 2 * gancho + (a.VarillasX - 2) * (by + 2 * gancho) + (a.VarillasY - 2) * (bx + 2 * gancho);
        var niveles = Tramos(s.Largo, a).Sum(t => t.Cantidad);
        return a.Varillas * (s.Largo - 2 * r.Recubrimiento) / 1000 * ArmadoColumna.PesoPorMetro(a.Diametro)
            + niveles * porNivel / 1000 * ArmadoColumna.PesoPorMetro(a.DiametroEstribo);
    }

    /// <summary>¿Las barras que hay en la columna (diámetro y cantidad) son las de este armado? No, si alguien las cambió en Revit.</summary>
    public static bool Coincide(SeccionColumna s, ArmadoColumna a, IReadOnlyCollection<(double Diametro, int Cantidad)> barras)
    {
        var estribos = Tramos(s.Largo, a).Sum(t => t.Cantidad) * (a.VarillasX + a.VarillasY - 3);
        int De(double d) => barras.Where(b => Math.Abs(b.Diametro - d) < 0.3).Sum(b => b.Cantidad);
        return barras.Sum(b => b.Cantidad) == a.Varillas + estribos
            && (Math.Abs(a.Diametro - a.DiametroEstribo) < 0.3 || De(a.Diametro) == a.Varillas);
    }

    private static TramoEstribos Repartir(double inicio, double fin, double separacion)
    {
        if (fin - inicio < 1) return new TramoEstribos(inicio, inicio, 1);
        return new TramoEstribos(inicio, fin, (int)Math.Ceiling((fin - inicio) / separacion - 1e-9) + 1);
    }

    private static double EstriboMinimo(double d, ReglasArmado r) => Math.Max(r.DiametroEstriboMinimo, d > 32.5 ? 12 : 0);
    private static double LibreMinimo(double d) => Math.Max(40, 1.5 * d);
    private static double Tramo(double lado, double d, double de, ReglasArmado r) => lado - 2 * (r.Recubrimiento + de) - d;
    private static double LibreEntre(double lado, int n, double d, double de, ReglasArmado r) => Tramo(lado, d, de, r) / (n - 1) - d;
    private static int Minimo(double lado, double d, double de, ReglasArmado r) =>
        Math.Max(2, (int)Math.Ceiling(Tramo(lado, d, de, r) / r.SeparacionMaximaVarillas - 1e-9) + 1);
}
