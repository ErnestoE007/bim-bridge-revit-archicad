using System.Globalization;

namespace BimBridge.Core.Interfaz;

/// <summary>Una columna leída de Revit (medidas en mm). ConArmaduraPropia = la armó alguien fuera de BIM Bridge.</summary>
public sealed record ColumnaLeida(long Id, string Tipo, double Ancho, double Fondo, double Largo, bool ConArmaduraPropia = false);

/// <summary>Columnas iguales (mismo tipo, sección y largo) que se arman igual. Todo se puede escribir a mano.</summary>
public sealed class FilaArmado : Observable
{
    private readonly Func<ReglasArmado> _reglas;
    private bool _marcada = true;
    private double _diametro, _diametroEstribo, _separacionConfinada, _separacionCentral, _longitudConfinada;
    private int _varillasX, _varillasY;
    private string? _motivo;

    public FilaArmado(string tipo, SeccionColumna seccion, IReadOnlyList<long> columnas, Func<ReglasArmado> reglas)
    {
        (Tipo, Seccion, Columnas, _reglas) = (tipo, seccion, columnas, reglas);
    }

    public string Tipo { get; }
    public SeccionColumna Seccion { get; }
    public IReadOnlyList<long> Columnas { get; }
    public int Cantidad => Columnas.Count;
    public string Medidas => $"{Seccion.Ancho / 10:0.#} × {Seccion.Fondo / 10:0.#} cm, {Seccion.Largo / 1000:0.00} m";

    public bool Marcada { get => _marcada; set { if (Poner(ref _marcada, value)) Avisar(nameof(Marcada)); } }
    public double Diametro { get => _diametro; set { if (Poner(ref _diametro, value)) Recalcular(); } }
    public int VarillasX { get => _varillasX; set { if (Poner(ref _varillasX, value)) Recalcular(); } }
    public int VarillasY { get => _varillasY; set { if (Poner(ref _varillasY, value)) Recalcular(); } }
    public double DiametroEstribo { get => _diametroEstribo; set { if (Poner(ref _diametroEstribo, value)) Recalcular(); } }
    /// <summary>En cm, como se rotula en los planos.</summary>
    public double SeparacionConfinada { get => _separacionConfinada; set { if (Poner(ref _separacionConfinada, value)) Recalcular(); } }
    public double SeparacionCentral { get => _separacionCentral; set { if (Poner(ref _separacionCentral, value)) Recalcular(); } }
    public double LongitudConfinada { get => _longitudConfinada; set { if (Poner(ref _longitudConfinada, value)) Recalcular(); } }

    public ArmadoColumna Armado => new(Diametro, VarillasX, VarillasY, DiametroEstribo,
        SeparacionConfinada * 10, SeparacionCentral * 10, LongitudConfinada * 10);

    public bool SePuedeDibujar => CalculoArmado.SePuedeDibujar(Seccion, _reglas(), Armado);
    public double Peso => SePuedeDibujar ? Cantidad * CalculoArmado.Peso(Seccion, _reglas(), Armado) : 0;

    public string Resumen => SePuedeDibujar
        ? string.Create(CultureInfo.CurrentCulture, $"{Armado.Varillas} Ø{Diametro:0.#} ({Armado.Acero / (Seccion.Ancho * Seccion.Fondo):P1})")
        : "—";

    public string Estado
    {
        get
        {
            if (_motivo is not null) return _motivo;
            var avisos = CalculoArmado.Revisar(Seccion, _reglas(), Armado);
            if (avisos.Count == 0 && SePuedeDibujar) return "Cumple los mínimos";
            return avisos.Count == 0 ? "Con esas medidas no se puede dibujar." : string.Join(" ", avisos);
        }
    }

    public bool Falta => Estado != "Cumple los mínimos";

    /// <summary>Vuelve a poner el armado mínimo que propone la norma.</summary>
    public void Proponer(IReadOnlyList<double> diametros)
    {
        var (a, motivo) = CalculoArmado.Proponer(Seccion, _reglas(), diametros);
        if (a is not null)
        {
            (_diametro, _varillasX, _varillasY, _diametroEstribo) = (a.Diametro, a.VarillasX, a.VarillasY, a.DiametroEstribo);
            (_separacionConfinada, _separacionCentral, _longitudConfinada) =
                (a.SeparacionConfinada / 10, a.SeparacionCentral / 10, a.LongitudConfinada / 10);
        }
        else
        {
            (_diametro, _varillasX, _varillasY, _diametroEstribo) = (0, 0, 0, 0);
            (_separacionConfinada, _separacionCentral, _longitudConfinada) = (0, 0, 0);
        }
        _motivo = motivo;
        Avisar(string.Empty);
    }

    private void Recalcular()
    {
        _motivo = null;
        Avisar(string.Empty);
    }

    internal void Refrescar() => Avisar(string.Empty);
}

/// <summary>Estado de la ventana «Armar columnas», sin nada de Revit ni de WPF.</summary>
public sealed class ArmadoModelo : Observable
{
    private readonly IReadOnlyList<double> _diametros;
    private ReglasArmado _reglas = new();

    public ArmadoModelo(IEnumerable<ColumnaLeida> columnas, IReadOnlyList<double> diametros, IReadOnlyList<string> omitidas)
    {
        _diametros = diametros;
        var todas = columnas.ToList();
        var propias = todas.Count(c => c.ConArmaduraPropia);
        Omitidas = propias == 0 ? omitidas
            : [.. omitidas, $"{propias} columna(s) ya tienen armadura puesta a mano: no se tocan."];
        Filas = [.. todas.Where(c => !c.ConArmaduraPropia)
            .GroupBy(c => (c.Tipo, A: Math.Round(c.Ancho), F: Math.Round(c.Fondo), L: Math.Round(c.Largo / 10) * 10))
            .OrderBy(g => g.Key.Tipo, StringComparer.CurrentCultureIgnoreCase).ThenBy(g => g.Key.L)
            .Select(g => new FilaArmado(g.Key.Tipo, new SeccionColumna(g.Key.A, g.Key.F, g.Key.L), [.. g.Select(c => c.Id)], () => _reglas))];
        foreach (var f in Filas) f.PropertyChanged += (_, _) => AvisarTotales();
        Proponer();
    }

    public IReadOnlyList<FilaArmado> Filas { get; }
    public IReadOnlyList<string> Omitidas { get; }
    public string TextoOmitidas => string.Join("\n", Omitidas);
    public bool HayOmitidas => Omitidas.Count > 0;
    public ReglasArmado Reglas => _reglas;

    public double Fc { get => _reglas.Fc; set => Cambiar(value > 0, _reglas with { Fc = value }); }
    public double Fy { get => _reglas.Fy; set => Cambiar(value > 0, _reglas with { Fy = value }); }
    /// <summary>En cm.</summary>
    public double Recubrimiento { get => _reglas.Recubrimiento / 10; set => Cambiar(value is >= 1 and <= 10, _reglas with { Recubrimiento = value * 10 }); }
    /// <summary>En %.</summary>
    public double CuantiaMinima { get => _reglas.CuantiaMinima * 100; set => Cambiar(value is > 0 and <= 6, _reglas with { CuantiaMinima = value / 100 }); }

    /// <summary>Filas que se van a armar: marcadas y dibujables, aunque tengan avisos.</summary>
    public IReadOnlyList<FilaArmado> Elegidas => [.. Filas.Where(f => f.Marcada && f.SePuedeDibujar)];
    public bool PuedeArmar => Elegidas.Count > 0;
    public string Total => PuedeArmar
        ? $"{Elegidas.Sum(f => f.Cantidad)} columnas, {Elegidas.Sum(f => f.Peso):N0} kg de acero sin traslapos ni desperdicio"
        : "No hay ninguna columna lista para armar.";

    public void Proponer()
    {
        foreach (var f in Filas) f.Proponer(_diametros);
        AvisarTotales();
    }

    private void Cambiar(bool valido, ReglasArmado nuevas)
    {
        if (!valido) throw new ArgumentException("Valor fuera de rango.");
        if (nuevas == _reglas) return;
        _reglas = nuevas;
        // Solo se revisa lo que hay: lo escrito a mano no se pierde hasta pulsar «Proponer mínimos».
        foreach (var f in Filas) f.Refrescar();
        Avisar(string.Empty);
    }

    private void AvisarTotales()
    {
        Avisar(nameof(Total));
        Avisar(nameof(PuedeArmar));
    }
}
