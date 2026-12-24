using System.Globalization;

namespace BimBridge.Core.Interfaz;

/// <summary>
/// Una columna leída de Revit (medidas en mm). ConArmaduraPropia = la armó alguien fuera de BIM Bridge. Armado = el que
/// le puso BIM Bridge. Cambiada = tiene acero de BIM Bridge que ya no coincide con lo guardado (o no se guardó).
/// </summary>
public sealed record ColumnaLeida(long Id, string Tipo, double Ancho, double Fondo, double Largo, bool ConArmaduraPropia = false,
    ArmadoColumna? Armado = null, ReglasArmado? Reglas = null, bool Cambiada = false);

/// <summary>Columnas iguales (mismo tipo, sección y largo) que se arman igual. Todo se puede escribir a mano.</summary>
public sealed class FilaArmado : Observable
{
    private readonly Func<ReglasArmado> _reglas;
    private bool _marcada = true;
    private double _diametro, _diametroEstribo, _separacionConfinada, _separacionCentral, _longitudConfinada;
    private int _varillasX, _varillasY;
    private string? _motivo;

    public FilaArmado(string tipo, SeccionColumna seccion, IReadOnlyList<long> columnas, Func<ReglasArmado> reglas,
        ArmadoColumna? armado = null, bool cambiada = false)
    {
        (Tipo, Seccion, Columnas, _reglas) = (tipo, seccion, columnas, reglas);
        (Armada, Cambiada) = (armado is not null || cambiada, cambiada);
        // Lo ya armado no se rehace salvo que se cambie algo o se marque.
        _marcada = !Armada;
        if (armado is not null) Tomar(armado);
    }

    /// <summary>Ya tiene en el modelo acero puesto por BIM Bridge.</summary>
    public bool Armada { get; }
    public bool Cambiada { get; }

    public string Tipo { get; }
    public SeccionColumna Seccion { get; }
    public IReadOnlyList<long> Columnas { get; }
    public int Cantidad => Columnas.Count;
    public string Medidas => $"{Seccion.Ancho / 10:0.#} × {Seccion.Fondo / 10:0.#} cm, {Seccion.Largo / 1000:0.00} m";

    public bool Marcada { get => _marcada; set { if (Poner(ref _marcada, value)) Avisar(string.Empty); } }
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
            var revision = avisos.Count > 0 ? string.Join(" ", avisos)
                : SePuedeDibujar ? "Cumple los mínimos" : "Con esas medidas no se puede dibujar.";
            return Prefijo + revision;
        }
    }

    private string Prefijo => !Armada ? ""
        : Marcada ? "Se volverá a armar. "
        : Cambiada ? "Ya armada, pero su acero no coincide con estos valores: si la marcas, se reemplaza. "
        : "Ya armada. ";

    public bool Falta => _motivo is not null || !SePuedeDibujar || (Cambiada && !Marcada)
        || CalculoArmado.Revisar(Seccion, _reglas(), Armado).Count > 0;

    /// <summary>Propone el armado mínimo de la norma, respetando lo que el usuario haya elegido.</summary>
    public void Proponer(IReadOnlyList<double> diametros, EleccionArmado? eleccion = null)
    {
        var (a, motivo) = CalculoArmado.Proponer(Seccion, _reglas(), diametros, eleccion);
        if (a is not null) Tomar(a);
        else
        {
            (_diametro, _varillasX, _varillasY, _diametroEstribo) = (0, 0, 0, 0);
            (_separacionConfinada, _separacionCentral, _longitudConfinada) = (0, 0, 0);
        }
        _motivo = motivo;
        Avisar(string.Empty);
    }

    /// <summary>Cambia solo los estribos de las varillas que ya hay.</summary>
    internal void CambiarEstribos(Func<ArmadoColumna, ArmadoColumna> cambio)
    {
        if (_motivo is not null) return;
        Tomar(cambio(Armado));
        Avisar(string.Empty);
    }

    private void Tomar(ArmadoColumna a)
    {
        (_diametro, _varillasX, _varillasY, _diametroEstribo) = (a.Diametro, a.VarillasX, a.VarillasY, a.DiametroEstribo);
        (_separacionConfinada, _separacionCentral, _longitudConfinada) =
            (a.SeparacionConfinada / 10, a.SeparacionCentral / 10, a.LongitudConfinada / 10);
    }

    private void Recalcular()
    {
        _motivo = null;
        // Cambiar un valor es querer armarla: así no se queda sin aplicar en las que ya tenían acero.
        _marcada = true;
        Avisar(string.Empty);
    }

    internal void Refrescar() => Avisar(string.Empty);
}

/// <summary>Estado de la ventana «Armar columnas», sin nada de Revit ni de WPF.</summary>
public sealed class ArmadoModelo : Observable
{
    public const string Automatico = "Automático";
    public const string UnTercio = "1/3 del alto";
    private readonly IReadOnlyList<double> _diametros;
    private EleccionArmado _eleccion = new();
    private ReglasArmado _reglas = new();

    public ArmadoModelo(IEnumerable<ColumnaLeida> columnas, IReadOnlyList<double> diametros, IReadOnlyList<string> omitidas)
    {
        _diametros = diametros;
        var todas = columnas.ToList();
        var propias = todas.Count(c => c.ConArmaduraPropia);
        Omitidas = propias == 0 ? omitidas
            : [.. omitidas, $"{propias} columna(s) ya tienen armadura puesta a mano: no se tocan."];
        Filas = [.. todas.Where(c => !c.ConArmaduraPropia)
            .GroupBy(c => (c.Tipo, A: Math.Round(c.Ancho), F: Math.Round(c.Fondo), L: Math.Round(c.Largo / 10) * 10, c.Armado, c.Cambiada))
            .OrderBy(g => g.Key.Tipo, StringComparer.CurrentCultureIgnoreCase).ThenBy(g => g.Key.L)
            .Select(g => new FilaArmado(g.Key.Tipo, new SeccionColumna(g.Key.A, g.Key.F, g.Key.L), [.. g.Select(c => c.Id)], () => _reglas, g.Key.Armado, g.Key.Cambiada))];
        // Recubrimiento y resistencias con que se armó la mayoría.
        if (todas.Where(c => c.Reglas is not null && !c.ConArmaduraPropia).GroupBy(c => c.Reglas!).MaxBy(g => g.Count()) is { } usadas)
            _reglas = usadas.Key;
        DiametrosParaElegir = [.. diametros.Concat(CalculoArmado.DiametrosComerciales).Append(8)
            .Concat(Filas.SelectMany(f => new[] { f.Diametro, f.DiametroEstribo })).Where(d => d > 0).Distinct().Order()];
        foreach (var f in Filas) f.PropertyChanged += (_, _) => AvisarTotales();
        foreach (var f in Filas.Where(f => f.Diametro <= 0)) f.Proponer(_diametros);
    }

    /// <summary>Los del proyecto, los comerciales y los que ya se usaron.</summary>
    public IReadOnlyList<double> DiametrosParaElegir { get; }
    public IReadOnlyList<string> OpcionesDiametro => [Automatico, .. DiametrosParaElegir.Select(d => Texto(d))];
    public IReadOnlyList<string> OpcionesSeparacion { get; } = [Automatico, "7,5", "10", "12,5", "15", "20", "25"];
    public IReadOnlyList<string> OpcionesLargo { get; } = [Automatico, UnTercio, "50", "60", "80", "100"];

    // Lo que se elige arriba pasa enseguida a las filas marcadas. Diámetros: se recalcula cuántas varillas hacen falta.
    public string EligeDiametro { get => Texto(_eleccion.Diametro); set => ElegirDiametro(_eleccion with { Diametro = Numero(value, 6, 40) }); }
    public string EligeEstribo { get => Texto(_eleccion.DiametroEstribo); set => ElegirDiametro(_eleccion with { DiametroEstribo = Numero(value, 5, 25) }); }
    /// <summary>En cm, igual que las dos siguientes.</summary>
    public string EligeExtremos
    {
        get => Texto(_eleccion.SeparacionConfinada / 10);
        set => ElegirEstribos(_eleccion with { SeparacionConfinada = Numero(value, 3, 60) * 10 }, (a, e) => a with { SeparacionConfinada = e.SeparacionConfinada });
    }
    public string EligeCentro
    {
        get => Texto(_eleccion.SeparacionCentral / 10);
        set => ElegirEstribos(_eleccion with { SeparacionCentral = Numero(value, 3, 60) * 10 }, (a, e) => a with { SeparacionCentral = e.SeparacionCentral });
    }
    public string EligeLargo
    {
        get => _eleccion.ExtremosAUnTercio ? UnTercio : Texto(_eleccion.LongitudConfinada / 10);
        set
        {
            var tercio = value?.Trim() is UnTercio or "1/3";
            ElegirEstribos(_eleccion with { ExtremosAUnTercio = tercio, LongitudConfinada = tercio ? null : Numero(value, 0, 2000) * 10 },
                (a, e) => a with { LongitudConfinada = e.LongitudConfinada });
        }
    }

    public void MarcarTodas()
    {
        var marcar = Filas.Any(f => !f.Marcada);
        foreach (var f in Filas) f.Marcada = marcar;
    }

    private void ElegirDiametro(EleccionArmado e)
    {
        if (e == _eleccion) return;
        _eleccion = e;
        Proponer();
    }

    private void ElegirEstribos(EleccionArmado e, Func<ArmadoColumna, ArmadoColumna, ArmadoColumna> tomar)
    {
        if (e == _eleccion) return;
        _eleccion = e;
        foreach (var f in Filas.Where(f => f.Marcada)) f.CambiarEstribos(a => tomar(a, e.Estribos(f.Seccion, _reglas, a)));
        AvisarTotales();
    }

    private static string Texto(double? n) => n is { } v ? v.ToString("0.##", CultureInfo.CurrentCulture) : Automatico;

    /// <summary>null = automático. Admite coma o punto decimal.</summary>
    private static double? Numero(string? texto, double minimo, double maximo)
    {
        texto = texto?.Trim() ?? "";
        if (texto.Length == 0 || texto.Equals(Automatico, StringComparison.CurrentCultureIgnoreCase)) return null;
        if (double.TryParse(texto.Replace(',', '.'), NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var n) && n >= minimo && n <= maximo) return n;
        throw new ArgumentException($"Escribe un número entre {minimo:0} y {maximo:0}, o «{Automatico}».");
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
        : "Marca la casilla «Armar» de las columnas que quieras armar o cambiar.";

    /// <summary>Recalcula las filas marcadas con lo elegido arriba; lo automático, según la norma.</summary>
    public void Proponer()
    {
        foreach (var f in Filas.Where(f => f.Marcada)) f.Proponer(_diametros, _eleccion);
        AvisarTotales();
    }

    private void Cambiar(bool valido, ReglasArmado nuevas)
    {
        if (!valido) throw new ArgumentException("Valor fuera de rango.");
        if (nuevas == _reglas) return;
        _reglas = nuevas;
        // Solo se revisa lo que hay: lo escrito a mano no se pierde hasta pulsar «Recalcular».
        foreach (var f in Filas) f.Refrescar();
        Avisar(string.Empty);
    }

    private void AvisarTotales()
    {
        Avisar(nameof(Total));
        Avisar(nameof(PuedeArmar));
    }
}
