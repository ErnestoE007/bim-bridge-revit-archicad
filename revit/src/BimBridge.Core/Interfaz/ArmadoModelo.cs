using System.Globalization;

namespace BimBridge.Core.Interfaz;

/// <summary>
/// Un elemento leído de Revit que se puede armar. Ajena = tiene acero que no puso BIM Bridge. Valores y Reglas = los del
/// armado de BIM Bridge que ya lleva. Cambiada = lleva acero de BIM Bridge que ya no coincide con lo guardado.
/// </summary>
public sealed record ElementoLeido(long Id, TipoArmado Clase, string Tipo, CuerpoArmado Cuerpo, bool Ajena = false,
    Valores? Valores = null, ReglasArmado? Reglas = null, bool Cambiada = false);

/// <summary>Elementos iguales que se arman igual. Todo se puede escribir a mano: fila["d"] es el texto de cada campo.</summary>
public sealed class FilaArmado : Observable
{
    private readonly GrupoArmado _grupo;
    private readonly Dictionary<string, Campo> _campos;
    private bool _marcada;
    private Valores? _valores;
    private string? _motivo;
    private (IReadOnlyList<string> Avisos, bool Dibujable, double Peso)? _calculado;

    internal FilaArmado(GrupoArmado grupo, IReadOnlyList<ElementoLeido> elementos)
    {
        var e = elementos[0];
        (_grupo, Elementos, Tipo, Ajena, Cambiada, _valores) = (grupo, elementos, e.Tipo, e.Ajena, e.Cambiada && !e.Ajena, e.Valores);
        Armada = !Ajena && (e.Valores is not null || Cambiada);
        _campos = grupo.Clase.Campos.ToDictionary(c => c.Clave);
        // Lo ya armado no se rehace, ni se quita acero ajeno, salvo que se cambie algo o se marque.
        _marcada = !Armada && !Ajena;
    }

    public IReadOnlyList<ElementoLeido> Elementos { get; }
    public string Tipo { get; }
    /// <summary>Lleva acero puesto por BIM Bridge.</summary>
    public bool Armada { get; }
    public bool Cambiada { get; }
    public bool Ajena { get; }
    public int Cantidad => Elementos.Count;
    /// <summary>El de más largo representa a la fila en la propuesta y la revisión.</summary>
    public CuerpoArmado Cuerpo => Elementos[0].Cuerpo;
    public Valores? Valores => _valores;

    public string Medidas
    {
        get
        {
            var texto = _grupo.Clase.Medidas(Cuerpo);
            if (!_grupo.Clase.MuestraLargo) return texto;
            var (corto, largo) = (Elementos.Min(e => e.Cuerpo.Largo) / 1000, Elementos.Max(e => e.Cuerpo.Largo) / 1000);
            return largo - corto < 0.01 ? $"{texto}, {largo:0.00} m" : $"{texto}, {corto:0.00} a {largo:0.00} m";
        }
    }

    public bool Marcada { get => _marcada; set { if (Poner(ref _marcada, value)) Avisar(string.Empty); } }

    /// <summary>El valor de un campo como texto; al escribirlo la fila queda marcada para armarse.</summary>
    public string this[string clave]
    {
        get => _valores is null ? "" : _campos[clave].Escribir(_valores[clave]);
        set
        {
            var v = _campos[clave].Leer(value);
            if (_valores is null || _valores[clave] == v) return;
            _valores = _valores.Con(clave, v);
            Automatica = false;
            Marcada = true;
            Refrescar();
        }
    }

    private (IReadOnlyList<string> Avisos, bool Dibujable, double Peso) Calculado
    {
        get
        {
            if (_calculado is { } c) return c;
            if (_valores is null) return (_calculado = ([_motivo ?? ""], false, 0)).Value;
            var (clase, r) = (_grupo.Clase, _grupo.Reglas);
            var avisos = Elementos.SelectMany(e => clase.Revisar(e.Cuerpo, r, _valores)).Distinct().Take(6).ToList();
            var dibujables = Elementos.Where(e => SePuede(e)).ToList();
            if (dibujables.Count == 0) avisos.Insert(0, "Con esas medidas no se puede dibujar.");
            else if (dibujables.Count < Cantidad) avisos.Insert(0, $"{Cantidad - dibujables.Count} no se pueden dibujar con esas medidas.");
            return (_calculado = (avisos, dibujables.Count > 0, dibujables.Sum(e => clase.Peso(e.Cuerpo, r, _valores)))).Value;
        }
    }

    public bool SePuede(ElementoLeido e) => _valores is not null && _grupo.Clase.SePuedeDibujar(e.Cuerpo, _grupo.Reglas, _valores);
    public bool SePuedeDibujar => Calculado.Dibujable;
    /// <summary>kg de acero de toda la fila.</summary>
    public double Peso => Calculado.Peso;
    public string TextoPeso => Peso.ToString("N0", CultureInfo.CurrentCulture);
    public string Resumen => _valores is null || !SePuedeDibujar ? "—" : _grupo.Clase.Resumen(Cuerpo, _valores);

    public string Estado => (Ajena ? Marcada ? "Se borrará el acero que ya tiene y se pondrá este. " : "Ya tiene acero que no puso BIM Bridge: si la marcas, se reemplaza. "
        : !Armada ? ""
        : Marcada ? "Se volverá a armar. "
        : Cambiada ? "Ya armada, pero su acero no coincide con estos valores: si la marcas, se reemplaza. "
        : "Ya armada. ")
        + (Calculado.Avisos.Count > 0 ? string.Join(" ", Calculado.Avisos) : "Cumple los mínimos");

    public bool Falta => Calculado.Avisos.Count > 0 || (Cambiada && !Marcada);

    /// <summary>Sus valores son los propuestos: ni guardados de antes ni escritos a mano.</summary>
    internal bool Automatica { get; private set; }

    /// <summary>Propone el armado mínimo de la norma, respetando lo que el usuario haya elegido.</summary>
    internal void Proponer(IReadOnlyDictionary<string, double> elegido)
    {
        (_valores, _motivo) = _grupo.Clase.Proponer(Cuerpo, _grupo.Reglas, _grupo.Diametros, elegido);
        Automatica = true;
        Refrescar();
    }

    /// <summary>Cambia solo un campo; null = el que propone la norma para el resto de valores de la fila.</summary>
    internal void Elegir(string clave, double? valor)
    {
        if (_valores is null) return;
        if (valor is null)
        {
            var resto = _campos.Keys.Where(k => k != clave).ToDictionary(k => k, k => _valores[k]);
            valor = _grupo.Clase.Proponer(Cuerpo, _grupo.Reglas, _grupo.Diametros, resto).Valores?[clave];
        }
        if (valor is not { } v) return;
        _valores = _valores.Con(clave, v);
        Refrescar();
    }

    internal void Refrescar()
    {
        _calculado = null;
        Avisar(string.Empty);
        Avisar("Item[]");
    }
}

/// <summary>Un campo de los de arriba: lo que se elige pasa enseguida a las filas marcadas de la pestaña.</summary>
public sealed class CampoElegible(GrupoArmado grupo, Campo campo, IReadOnlyList<string> opciones) : Observable
{
    private double? _valor;
    public Campo Campo => campo;
    public string Titulo => campo.Titulo + ":";
    public string? Ayuda => campo.Ayuda.Length > 0 ? campo.Ayuda : null;
    public IReadOnlyList<string> Opciones => opciones;
    public double? Valor => _valor;

    public string Texto
    {
        get => _valor is { } v ? campo.Escribir(v) : Campo.Automatico;
        set
        {
            var t = value?.Trim() ?? "";
            double? nuevo = t.Length == 0 || t.Equals(Campo.Automatico, StringComparison.CurrentCultureIgnoreCase) ? null : campo.Leer(t);
            if (nuevo == _valor) return;
            _valor = nuevo;
            Avisar();
            grupo.Aplicar(this);
        }
    }
}

/// <summary>Una pestaña: todos los elementos de una clase, sus filas y lo que se elige para todas.</summary>
public sealed class GrupoArmado : Observable
{
    private readonly ArmadoModelo _modelo;
    private ReglasArmado _reglas;

    internal GrupoArmado(ArmadoModelo modelo, TipoArmado clase, IReadOnlyList<ElementoLeido> elementos, IReadOnlyList<double> diametros)
    {
        (_modelo, Clase, Diametros) = (modelo, clase, diametros);
        // Recubrimiento y resistencias con que se armó la mayoría.
        _reglas = elementos.Where(e => e.Reglas is not null).GroupBy(e => e.Reglas!).MaxBy(g => g.Count())?.Key ?? clase.ReglasIniciales;
        Filas = [.. elementos.GroupBy(e => (e.Tipo, Medida: Clave(clase, e.Cuerpo), e.Ajena, e.Valores, e.Cambiada))
            .OrderBy(g => g.Key.Tipo, StringComparer.CurrentCultureIgnoreCase).ThenBy(g => g.Key.Medida, StringComparer.Ordinal)
            .Select(g => new FilaArmado(this, [.. g.OrderByDescending(e => e.Cuerpo.Largo)]))];
        DiametrosParaElegir = [.. diametros.Concat(CalculoArmado.DiametrosComerciales).Append(8)
            .Concat(elementos.Where(e => e.Valores is not null).SelectMany(e => clase.Campos.Where(c => c.Clase == ClaseCampo.Diametro).Select(c => e.Valores![c.Clave])))
            .Where(d => d > 0).Distinct().Order()];
        Elegibles = [.. clase.Campos.Select(c => new CampoElegible(this, c, [Campo.Automatico, .. Opciones(c)]))];
        foreach (var f in Filas) f.PropertyChanged += (_, e) => { if (string.IsNullOrEmpty(e.PropertyName)) _modelo.AvisarTotales(); };
        var nada = new Dictionary<string, double>();
        foreach (var f in Filas.Where(f => f.Valores is null)) f.Proponer(nada);
    }

    public TipoArmado Clase { get; }
    internal IReadOnlyList<double> Diametros { get; }
    public string Titulo => $"{Clase.Titulo} ({Filas.Sum(f => f.Cantidad)})";
    public IReadOnlyList<FilaArmado> Filas { get; }
    public ReglasArmado Reglas => _reglas;
    /// <summary>Los del proyecto, los comerciales y los que ya se usaron.</summary>
    public IReadOnlyList<double> DiametrosParaElegir { get; }
    public IReadOnlyList<CampoElegible> Elegibles { get; }
    public IReadOnlyList<CampoElegible> Principales => [.. Elegibles.Where(c => c.Campo.Principal)];
    public IReadOnlyList<CampoElegible> Secundarios => [.. Elegibles.Where(c => !c.Campo.Principal)];
    public bool HaySecundarios => Secundarios.Count > 0;

    /// <summary>En cm.</summary>
    public double Recubrimiento
    {
        get => _reglas.Recubrimiento / 10;
        set => Cambiar(value is >= 1 and <= 15 ? _reglas with { Recubrimiento = value * 10 } : throw new ArgumentException("Escribe entre 1 y 15 cm."));
    }

    /// <summary>Marca todas las filas sin acero ajeno; si ya lo están, las desmarca todas.</summary>
    public void MarcarTodas()
    {
        var propias = Filas.Where(f => !f.Ajena).ToList();
        var marcar = propias.Any(f => !f.Marcada);
        foreach (var f in marcar ? propias : Filas) f.Marcada = marcar;
    }

    private Dictionary<string, double> Elegido => Elegibles.Where(c => c.Valor is not null).ToDictionary(c => c.Campo.Clave, c => c.Valor!.Value);

    /// <summary>Recalcula las filas marcadas con lo elegido arriba; lo automático, según la norma.</summary>
    public void Proponer()
    {
        foreach (var f in Filas.Where(f => f.Marcada)) f.Proponer(Elegido);
        _modelo.AvisarTotales();
    }

    internal void Aplicar(CampoElegible c)
    {
        // Con otro diámetro cambia cuántas varillas propone la norma; en lo ya armado o escrito a mano solo cambia ese dato.
        foreach (var f in Filas.Where(f => f.Marcada))
        {
            if (c.Campo.Clase == ClaseCampo.Diametro && f.Automatica) f.Proponer(Elegido);
            else f.Elegir(c.Campo.Clave, c.Valor);
        }
        _modelo.AvisarTotales();
    }

    /// <summary>Solo se revisa lo que hay: lo escrito a mano no se pierde hasta pulsar «Recalcular».</summary>
    internal void Cambiar(ReglasArmado nuevas)
    {
        if (nuevas == _reglas) return;
        _reglas = nuevas;
        foreach (var f in Filas) f.Refrescar();
        Avisar(string.Empty);
    }

    private static string Clave(TipoArmado clase, CuerpoArmado c)
    {
        var plano = clase.Clave is "losa" or "losa de cimentación";
        var seccion = plano ? $"{c.Alto:0}" : clase is TipoMuro ? $"{c.Alto:0}|{c.Zapata > 0}" : $"{c.Ancho:0}|{c.Alto:0}";
        if (clase is TipoZapata) seccion += $"|{c.Largo:0}";
        return clase.SeparaPorLargo ? $"{seccion}|{Math.Round(c.Largo / 10):00000}|{c.Zapata > 0}|{c.LargoArriba > 0}|{c.SigueAbajo}" : seccion;
    }

    private IEnumerable<string> Opciones(Campo c)
    {
        if (c.Cero) yield return "0";
        if (c.Fraccion) foreach (var n in new[] { 3, 4, 5, 6 }) yield return "1/" + n;
        IEnumerable<double> valores = c.Clase switch
        {
            ClaseCampo.Diametro => DiametrosParaElegir,
            ClaseCampo.Entero => Enumerable.Range(1, 40).Select(n => (double)n).Take(12),
            _ => c.Maximo <= 60 ? [5, 7.5, 10, 12.5, 15, 20, 25, 30] : [15, 20, 25, 30, 40, 50, 60, 80, 100, 120],
        };
        foreach (var v in valores.Where(v => v >= c.Minimo && v <= c.Maximo)) yield return c.Escribir(v);
    }
}

/// <summary>Estado de la ventana «Armar», sin nada de Revit ni de WPF.</summary>
public sealed class ArmadoModelo : Observable
{
    public ArmadoModelo(IEnumerable<ElementoLeido> elementos, IReadOnlyList<double> diametros, IReadOnlyList<string> omitidos)
    {
        Omitidos = omitidos;
        Grupos = [];
        Grupos = [.. elementos.GroupBy(e => e.Clase).OrderBy(g => TipoArmado.Todos.ToList().IndexOf(g.Key))
            .Select(g => new GrupoArmado(this, g.Key, [.. g], diametros))];
    }

    public IReadOnlyList<GrupoArmado> Grupos { get; }
    public IReadOnlyList<string> Omitidos { get; }
    public string TextoOmitidos => string.Join("\n", Omitidos);
    public bool HayOmitidos => Omitidos.Count > 0;

    public double Fc { get => Primera.Fc; set => CambiarTodas(value is >= 10 and <= 100, r => r with { Fc = value }); }
    public double Fy { get => Primera.Fy; set => CambiarTodas(value is >= 200 and <= 700, r => r with { Fy = value }); }
    /// <summary>En metros.</summary>
    public double LargoVarilla { get => Primera.LargoVarilla / 1000; set => CambiarTodas(value is >= 3 and <= 30, r => r with { LargoVarilla = value * 1000 }); }
    private ReglasArmado Primera => Grupos.Count > 0 ? Grupos[0].Reglas : new();

    /// <summary>Filas que se van a armar: marcadas y dibujables, aunque tengan avisos.</summary>
    public IEnumerable<(GrupoArmado Grupo, FilaArmado Fila)> Elegidas =>
        Grupos.SelectMany(g => g.Filas.Where(f => f.Marcada && f.SePuedeDibujar).Select(f => (g, f)));

    public bool PuedeArmar => Elegidas.Any();
    /// <summary>Elementos de los que se va a borrar acero que no puso BIM Bridge.</summary>
    public int Reemplazos => Elegidas.Where(x => x.Fila.Ajena).Sum(x => x.Fila.Cantidad);
    public string Total => PuedeArmar
        ? $"{string.Join(", ", Elegidas.GroupBy(x => x.Grupo).Select(g => $"{g.Key.Clase.Titulo.ToLower(CultureInfo.CurrentCulture)}: {g.Sum(x => x.Fila.Cantidad)}"))}. {Elegidas.Sum(x => x.Fila.Peso):N0} kg de acero, sin desperdicio"
        : "Marca la casilla «Armar» de lo que quieras armar o cambiar.";

    private void CambiarTodas(bool valido, Func<ReglasArmado, ReglasArmado> cambio)
    {
        if (!valido) throw new ArgumentException("Valor fuera de rango.");
        foreach (var g in Grupos) g.Cambiar(cambio(g.Reglas));
        Avisar(string.Empty);
    }

    internal void AvisarTotales()
    {
        Avisar(nameof(Total));
        Avisar(nameof(PuedeArmar));
    }
}
