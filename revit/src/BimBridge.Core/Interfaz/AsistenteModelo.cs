using System.Collections.ObjectModel;

namespace BimBridge.Core.Interfaz;

/// <summary>Lo que el comando lee de Revit (y de Archicad, si responde) antes de abrir el asistente.</summary>
public sealed record DatosAsistente
{
    public required string TituloModelo { get; init; }
    /// <summary>Ejemplares por clave del catálogo (OST_…, VISTAS).</summary>
    public required IReadOnlyDictionary<string, int> Conteos { get; init; }
    public IReadOnlyList<TipoEnUso> Tipos { get; init; } = [];
    public IReadOnlyList<FamiliaEnUso> Familias { get; init; } = [];
    /// <summary>Avisos del modelo, con la categoría a la que pertenecen ("Fachada vidrio es muro cortina…").</summary>
    public IReadOnlyList<(string Categoria, string Texto)> Avisos { get; init; } = [];
    /// <summary>Favoritos de Archicad por tipo de elemento (Wall, Door…). Null si Archicad no respondió.</summary>
    public IReadOnlyDictionary<string, IReadOnlyList<string>>? Favoritos { get; init; }
    /// <summary>Objetos GDL cargados en Archicad. Null si Archicad no respondió.</summary>
    public IReadOnlyList<string>? ObjetosGdl { get; init; }
    public required Mapeos Mapeos { get; init; }
    /// <summary>Parámetros con valor en una muestra de cada categoría (para elegir cuáles viajan).</summary>
    public IReadOnlyList<ParametroEnUso> Parametros { get; init; } = [];
    /// <summary>Por categoría, los campos de parámetro de sus tablas de planificación: viajan siempre.</summary>
    public IReadOnlyDictionary<string, IReadOnlyList<string>> CamposTablas { get; init; } = new Dictionary<string, IReadOnlyList<string>>();
    public ListaBlanca ListaBlanca { get; init; } = ListaBlanca.PorDefecto;
    public required Preferencias Preferencias { get; init; }
    /// <summary>Perfiles de exportación guardados por la oficina, además de los de fábrica.</summary>
    public PerfilesOficina PerfilesOficina { get; init; } = new();
    public required string CarpetaPorDefecto { get; init; }
    /// <summary>Null si se puede abrir la importación en Archicad; si no, el motivo.</summary>
    public string? MotivoSinArchicad { get; init; }
}

public sealed class FilaCategoria : Observable
{
    private bool _marcada;

    public required CategoriaCatalogo Categoria { get; init; }
    public required int Cantidad { get; init; }
    public string Texto => Categoria.Clave == "DATOS" ? "Información del proyecto, ubicación y niveles" : Catalogo.Conteo(Cantidad, Categoria.Nombre);
    public string QueSale => Categoria.QueSale;
    /// <summary>Lo de "Datos" se exporta siempre: la casilla está marcada y bloqueada.</summary>
    public bool Editable => Categoria.Clave != "DATOS";
    public bool Marcada { get => _marcada; set => Poner(ref _marcada, value || !Editable); }
}

public sealed class GrupoCategorias : Observable
{
    public required string Nombre { get; init; }
    public required IReadOnlyList<FilaCategoria> Filas { get; init; }
    public string Resumen
    {
        get
        {
            var total = Filas.Where(f => f.Categoria.Clave != "DATOS").Sum(f => f.Cantidad);
            var marcadas = Filas.Count(f => f.Marcada);
            return Nombre == Catalogo.Datos ? "siempre" : $"{total} elementos · {marcadas} de {Filas.Count} marcadas";
        }
    }

    internal void Refrescar() => Avisar(nameof(Resumen));
}

/// <summary>Una fila de las tablas del paso 2 (tipo → favorito o familia → objeto).</summary>
public sealed class FilaMapeo : Observable
{
    private string _destino = "";
    private EstadoMapeo _estado;

    public required string Categoria { get; init; }
    public required string CategoriaTexto { get; init; }
    public string? Familia { get; init; }
    /// <summary>Nombre del tipo; null en la tabla de familias.</summary>
    public string? Tipo { get; init; }
    public required int Cantidad { get; init; }
    public string? Sugerencia { get; init; }
    /// <summary>Favorito por defecto de la categoría, si lo hay.</summary>
    public string? PorDefecto { get; init; }

    public string Origen => Tipo is null ? Familia ?? "" : string.IsNullOrEmpty(Familia) ? Tipo : $"{Familia} · {Tipo}";
    public string Destino
    {
        get => _destino;
        set
        {
            if (!Poner(ref _destino, value ?? "")) return;
            Estado = string.IsNullOrWhiteSpace(_destino)
                ? (PorDefecto is null ? EstadoMapeo.Falta : EstadoMapeo.PorDefecto)
                : EstadoMapeo.Mapeado;
        }
    }

    public EstadoMapeo Estado
    {
        get => _estado;
        set
        {
            if (!Poner(ref _estado, value)) return;
            Avisar(nameof(Falta));
            Avisar(nameof(EstadoTexto));
        }
    }

    public bool Falta => Estado == EstadoMapeo.Falta;
    public bool HaySugerencia => Sugerencia is not null;

    public string EstadoTexto => Estado switch
    {
        EstadoMapeo.Mapeado => "Mapeado",
        EstadoMapeo.PorDefecto => $"Por defecto: {PorDefecto}",
        _ => Sugerencia is null ? "Falta mapeo" : $"Falta mapeo · ¿{Sugerencia}?",
    };

    public void UsarSugerencia()
    {
        if (Sugerencia is not null) Destino = Sugerencia;
    }
}

/// <summary>Una línea de la barra de progreso por categoría del paso 4.</summary>
public sealed class FilaProgreso : Observable
{
    private double _porcentaje;
    private string _estado = "En espera";

    public required string Nombre { get; init; }
    public double Porcentaje { get => _porcentaje; set => Poner(ref _porcentaje, value); }
    public string Estado { get => _estado; set => Poner(ref _estado, value); }
}

/// <summary>Lo que el usuario eligió al pulsar Exportar.</summary>
public sealed record EleccionExportacion(
    IReadOnlySet<string> Categorias, OrigenCoordenadas Origen, string Carpeta, bool AbrirEnArchicad, ListaBlanca? Parametros = null,
    bool PorIfc = false);

/// <summary>Un parámetro que tienen los elementos de una categoría (Cantidad: en cuántos de la muestra tiene valor).</summary>
public sealed record ParametroEnUso(string Categoria, string Nombre, int Cantidad);

/// <summary>Una fila de la lista de parámetros del paso 3: marcada, viaja como propiedad de Archicad.</summary>
public sealed class FilaParametro : Observable
{
    private bool _marcada;

    public required string Categoria { get; init; }
    public required string CategoriaTexto { get; init; }
    public required string Nombre { get; init; }
    public required int Cantidad { get; init; }
    /// <summary>Lo muestra una tabla de planificación: viaja siempre, la casilla queda marcada y bloqueada.</summary>
    public bool EnTabla { get; init; }
    public bool Editable => !EnTabla;
    public string Nota => EnTabla ? "Está en una tabla: va siempre" : "";
    public bool Marcada { get => _marcada; set => Poner(ref _marcada, value || EnTabla); }
}

/// <summary>
/// Estado del asistente "Exportar a Archicad" (4 pasos). No conoce WPF ni Revit: la ventana solo enlaza
/// estas propiedades, y las pruebas lo recorren sin abrir nada.
/// </summary>
public sealed class AsistenteModelo : Observable
{
    public const int TotalPasos = 4;
    public static readonly string[] TitulosPasos = ["Qué exportar", "Mapeos", "Opciones", "Revisión y exportar"];

    private readonly DatosAsistente _datos;
    private int _paso = 1;
    private string _perfil;
    private OrigenCoordenadas _origen;
    private string _carpeta;
    private bool _abrirEnArchicad;
    private bool _porIfc;
    private bool _exportando;
    private bool _terminado;
    private string? _mensajeFinal;

    public AsistenteModelo(DatosAsistente datos)
    {
        _datos = datos;
        var prefs = datos.Preferencias;
        _perfil = Catalogo.Perfiles.ContainsKey(prefs.Perfil) || datos.PerfilesOficina.Buscar(prefs.Perfil) is not null
            ? prefs.Perfil : Catalogo.PerfilPorDefecto;
        RefrescarNombresPerfiles();
        _origen = prefs.Origen;
        _carpeta = string.IsNullOrWhiteSpace(prefs.Carpeta) ? datos.CarpetaPorDefecto : prefs.Carpeta!;
        _abrirEnArchicad = prefs.AbrirEnArchicad && datos.MotivoSinArchicad is null;
        _porIfc = prefs.PorIfc;

        Grupos = Catalogo.Grupos.Select(g => new GrupoCategorias
        {
            Nombre = g,
            Filas = Catalogo.Categorias.Where(c => c.Grupo == g)
                .Select(c => new FilaCategoria { Categoria = c, Cantidad = datos.Conteos.GetValueOrDefault(c.Clave) })
                .Where(f => f.Cantidad > 0 || !f.Editable)
                .ToList(),
        }).Where(g => g.Filas.Count > 0).ToList();

        AplicarPerfil(_perfil, conOpciones: false);
        foreach (var fila in Filas.Where(f => prefs.Desmarcadas.Contains(f.Categoria.Clave)))
        {
            fila.Marcada = false;
        }
        foreach (var fila in Filas)
        {
            fila.PropertyChanged += (_, e) =>
            {
                if (e.PropertyName != nameof(FilaCategoria.Marcada)) return;
                foreach (var g in Grupos) g.Refrescar();
                RefrescarMapeos();
                Avisar(nameof(ParametrosVisibles));
                Avisar(nameof(ResumenParametros));
            };
        }
        RefrescarMapeos();
    }

    // --- Paso y navegación ---------------------------------------------------------------

    public int Paso
    {
        get => _paso;
        private set
        {
            if (!Poner(ref _paso, value)) return;
            Avisar(nameof(IndicadorPaso));
            Avisar(nameof(TituloPaso));
            Avisar(nameof(PuedeAtras));
            Avisar(nameof(EsUltimoPaso));
            if (value == TotalPasos) Avisar(nameof(Resumen));
            if (value == TotalPasos) Avisar(nameof(AvisosRevision));
        }
    }

    public string IndicadorPaso => $"Paso {Paso} de {TotalPasos}";
    public string TituloPaso => TitulosPasos[Paso - 1];
    public bool PuedeAtras => Paso > 1 && !Exportando && !Terminado;
    public bool EsUltimoPaso => Paso == TotalPasos;

    public void Siguiente()
    {
        if (Paso < TotalPasos) Paso++;
    }

    public void Atras()
    {
        if (PuedeAtras) Paso--;
    }

    public void IrA(int paso)
    {
        if (!Exportando && !Terminado && paso is >= 1 and <= TotalPasos) Paso = paso;
    }

    // --- Paso 1 · Qué exportar -------------------------------------------------------------

    public IReadOnlyList<GrupoCategorias> Grupos { get; }
    public IEnumerable<FilaCategoria> Filas => Grupos.SelectMany(g => g.Filas);
    /// <summary>Los de fábrica y, detrás, los guardados por la oficina.</summary>
    public ObservableCollection<string> NombresPerfiles { get; } = [];

    public string Perfil
    {
        get => _perfil;
        set
        {
            if (value is null || (!Catalogo.Perfiles.ContainsKey(value) && _datos.PerfilesOficina.Buscar(value) is null)) return;
            if (!Poner(ref _perfil, value)) return;
            AplicarPerfil(value, conOpciones: true);
            Avisar(nameof(EsPerfilPropio));
            Avisar(nameof(AyudaPerfil));
        }
    }

    /// <summary>Los perfiles guardados se pueden borrar; los de fábrica, no.</summary>
    public bool EsPerfilPropio => !Catalogo.Perfiles.ContainsKey(Perfil);

    public string AyudaPerfil => EsPerfilPropio
        ? "Perfil de la oficina: marca sus casillas, su origen y si usa IFC. Puedes cambiar casillas sueltas."
        : "El perfil marca grupos enteros; luego puedes quitar o poner casillas sueltas.";

    /// <summary>Claves del catálogo que marca un perfil.</summary>
    private IReadOnlySet<string> ClavesDelPerfil(string perfil)
    {
        if (Catalogo.Perfiles.TryGetValue(perfil, out var grupos))
            return Filas.Where(f => grupos.Contains(f.Categoria.Grupo)).Select(f => f.Categoria.Clave).ToHashSet();
        return (_datos.PerfilesOficina.Buscar(perfil)?.Marcadas ?? []).ToHashSet();
    }

    private void AplicarPerfil(string perfil, bool conOpciones)
    {
        var claves = ClavesDelPerfil(perfil);
        foreach (var fila in Filas)
        {
            fila.Marcada = claves.Contains(fila.Categoria.Clave);
        }
        if (conOpciones && _datos.PerfilesOficina.Buscar(perfil) is { } propio)
        {
            Origen = propio.Origen;
            PorIfc = propio.PorIfc;
        }
    }

    private void RefrescarNombresPerfiles()
    {
        NombresPerfiles.Clear();
        foreach (var n in Catalogo.Perfiles.Keys.Concat(_datos.PerfilesOficina.Perfiles.Select(p => p.Nombre)))
            NombresPerfiles.Add(n);
    }

    /// <summary>Guarda lo marcado ahora (y el origen y la vía IFC) como perfil de la oficina. Lanza ArgumentException
    /// si el nombre está vacío o es de fábrica.</summary>
    public PerfilesOficina GuardarPerfil(string nombre)
    {
        var perfil = new PerfilGuardado
        {
            Nombre = nombre ?? "", Marcadas = Marcadas.Order(StringComparer.Ordinal).ToList(), Origen = Origen, PorIfc = PorIfc,
        };
        _datos.PerfilesOficina.Poner(perfil);
        RefrescarNombresPerfiles();
        _perfil = _datos.PerfilesOficina.Buscar(perfil.Nombre.Trim())!.Nombre;
        Avisar(nameof(Perfil));
        Avisar(nameof(EsPerfilPropio));
        Avisar(nameof(AyudaPerfil));
        return _datos.PerfilesOficina;
    }

    /// <summary>Borra el perfil elegido (si es de la oficina) y vuelve al de fábrica por defecto.</summary>
    public PerfilesOficina BorrarPerfil()
    {
        if (!EsPerfilPropio) return _datos.PerfilesOficina;
        _datos.PerfilesOficina.Quitar(Perfil);
        RefrescarNombresPerfiles();
        Perfil = Catalogo.PerfilPorDefecto;
        Avisar(nameof(Perfil));
        return _datos.PerfilesOficina;
    }

    public int ImportarPerfiles(string json)
    {
        var n = _datos.PerfilesOficina.Importar(json);
        var actual = Perfil;
        RefrescarNombresPerfiles();
        _perfil = actual;
        Avisar(nameof(Perfil));
        return n;
    }

    public PerfilesOficina PerfilesDeLaOficina => _datos.PerfilesOficina;

    public IReadOnlySet<string> Marcadas => Filas.Where(f => f.Marcada).Select(f => f.Categoria.Clave).ToHashSet();

    // --- Paso 2 · Mapeos --------------------------------------------------------------------

    public ObservableCollection<FilaMapeo> FilasFavoritos { get; } = [];
    public ObservableCollection<FilaMapeo> FilasGdl { get; } = [];
    public bool HayArchicad => _datos.Favoritos is not null;
    public string AvisoSugerencias => HayArchicad
        ? "Las sugerencias salen de los favoritos y objetos de tu Archicad abierto."
        : "Archicad no respondió: no hay sugerencias. Ábrelo con un proyecto y vuelve a abrir este asistente para verlas.";
    public int Faltan => FilasFavoritos.Count(f => f.Falta) + FilasGdl.Count(f => f.Falta);
    public string ResumenMapeos => Faltan == 0
        ? "Todos los tipos tienen mapeo."
        : $"{Faltan} sin mapeo (en ámbar). Sin mapeo, el tipo se crea con sus datos de Revit; lo de mobiliario va como Forma.";

    private void RefrescarMapeos()
    {
        var marcadas = Marcadas;
        // Se guarda lo que el usuario ya escribió antes de reconstruir las tablas.
        GuardarFilasEnMapeos();
        FilasFavoritos.Clear();
        foreach (var t in _datos.Tipos.Where(t => marcadas.Contains(t.Categoria) && Catalogo.TipoArchicad(t.Categoria) is not null)
                     .OrderBy(t => NombreCategoria(t.Categoria)).ThenBy(t => t.Familia).ThenBy(t => t.Tipo))
        {
            var (favorito, estado) = _datos.Mapeos.Favorito(t.Categoria, t.Familia, t.Tipo);
            var candidatos = _datos.Favoritos?.GetValueOrDefault(Catalogo.TipoArchicad(t.Categoria)!) ?? [];
            var fila = new FilaMapeo
            {
                Categoria = t.Categoria,
                CategoriaTexto = NombreCategoria(t.Categoria),
                Familia = t.Familia,
                Tipo = t.Tipo,
                Cantidad = t.Cantidad,
                PorDefecto = estado == EstadoMapeo.PorDefecto ? favorito : null,
                Sugerencia = estado == EstadoMapeo.Mapeado ? null : Sugerencias.MasParecido(t.Tipo, candidatos),
            };
            fila.Destino = estado == EstadoMapeo.Mapeado ? favorito! : "";
            fila.Estado = estado;
            Vigilar(fila);
            FilasFavoritos.Add(fila);
        }
        FilasGdl.Clear();
        foreach (var f in _datos.Familias.Where(f => marcadas.Contains(f.Categoria))
                     .OrderBy(f => NombreCategoria(f.Categoria)).ThenBy(f => f.Familia))
        {
            var (objeto, estado) = _datos.Mapeos.Gdl(f.Categoria, f.Familia);
            var fila = new FilaMapeo
            {
                Categoria = f.Categoria,
                CategoriaTexto = NombreCategoria(f.Categoria),
                Familia = f.Familia,
                Cantidad = f.Cantidad,
                Sugerencia = estado == EstadoMapeo.Mapeado ? null : Sugerencias.MasParecido(f.Familia, _datos.ObjetosGdl ?? []),
            };
            fila.Destino = objeto ?? "";
            fila.Estado = estado;
            Vigilar(fila);
            FilasGdl.Add(fila);
        }
        AvisarMapeos();
    }

    // Buscar en las tablas de mapeo y ver solo lo que falta. La ventana vuelve a filtrar al cambiar estos dos
    // (no al escribir un destino: la fila no debe desaparecer mientras se escribe).
    private string _filtroMapeos = "";
    private bool _soloSinMapear;

    public string FiltroMapeos
    {
        get => _filtroMapeos;
        set { if (Poner(ref _filtroMapeos, value ?? "")) Avisar(nameof(TextoFiltroMapeos)); }
    }

    public bool SoloSinMapear
    {
        get => _soloSinMapear;
        set { if (Poner(ref _soloSinMapear, value)) Avisar(nameof(TextoFiltroMapeos)); }
    }

    /// <summary>Si la fila sale con el filtro puesto: busca en categoría, familia, tipo y destino.</summary>
    public bool MapeoVisible(FilaMapeo fila)
    {
        if (SoloSinMapear && !fila.Falta) return false;
        var f = FiltroMapeos.Trim();
        return f.Length == 0
               || fila.CategoriaTexto.Contains(f, StringComparison.CurrentCultureIgnoreCase)
               || fila.Origen.Contains(f, StringComparison.CurrentCultureIgnoreCase)
               || fila.Destino.Contains(f, StringComparison.CurrentCultureIgnoreCase)
               || (fila.Sugerencia?.Contains(f, StringComparison.CurrentCultureIgnoreCase) ?? false);
    }

    public string TextoFiltroMapeos
    {
        get
        {
            var todas = FilasFavoritos.Concat(FilasGdl).ToList();
            var vistas = todas.Count(MapeoVisible);
            return vistas == todas.Count ? $"{todas.Count} filas" : $"Mostrando {vistas} de {todas.Count} filas";
        }
    }

    private void Vigilar(FilaMapeo fila) => fila.PropertyChanged += (_, e) =>
    {
        if (e.PropertyName == nameof(FilaMapeo.Estado)) AvisarMapeos();
    };

    private void AvisarMapeos()
    {
        Avisar(nameof(Faltan));
        Avisar(nameof(ResumenMapeos));
        Avisar(nameof(TextoFiltroMapeos));
    }

    public void UsarTodasLasSugerencias()
    {
        foreach (var fila in FilasFavoritos.Concat(FilasGdl).Where(f => f.Falta))
        {
            fila.UsarSugerencia();
        }
    }

    /// <summary>Pasa lo escrito en las tablas a <see cref="Mapeos"/> (para guardar o exportar).</summary>
    public Mapeos GuardarFilasEnMapeos()
    {
        foreach (var f in FilasFavoritos)
        {
            _datos.Mapeos.PonerFavorito(f.Categoria, f.Familia, f.Tipo!, f.Destino);
        }
        foreach (var f in FilasGdl)
        {
            _datos.Mapeos.PonerGdl(f.Categoria, f.Familia!, f.Destino);
        }
        return _datos.Mapeos;
    }

    /// <summary>Tras importar un archivo de mapeos, las tablas se vuelven a leer.</summary>
    public int ImportarMapeos(string json)
    {
        GuardarFilasEnMapeos();
        var n = _datos.Mapeos.Importar(json);
        FilasFavoritos.Clear();
        FilasGdl.Clear();
        RefrescarMapeos();
        return n;
    }

    // --- Paso 3 · Opciones ------------------------------------------------------------------

    public OrigenCoordenadas Origen { get => _origen; set => Poner(ref _origen, value); }
    public string Carpeta { get => _carpeta; set => Poner(ref _carpeta, value ?? ""); }
    public bool PuedeAbrirEnArchicad => _datos.MotivoSinArchicad is null;
    public string TextoAbrirEnArchicad => PuedeAbrirEnArchicad
        ? "Al terminar, abrir la importación en Archicad"
        : $"Al terminar, abrir la importación en Archicad (no disponible: {_datos.MotivoSinArchicad})";
    public bool AbrirEnArchicad { get => _abrirEnArchicad; set => Poner(ref _abrirEnArchicad, value && PuedeAbrirEnArchicad); }

    /// <summary>Muros cortina y barandillas por IFC (Archicad los fusiona) en vez de como Forma.</summary>
    public bool PorIfc { get => _porIfc; set => Poner(ref _porIfc, value); }

    public string RutaPaquete(string titulo) => Path.Combine(Carpeta, PaqueteProyecto.NombreCarpeta(titulo));

    // Parámetros que viajan como propiedades de Archicad (config/parameters_whitelist.json).
    private List<FilaParametro>? _filasParametros;
    private string _filtroParametros = "";

    /// <summary>Una fila por parámetro de cada categoría del modelo; marcadas las de la lista y las de las tablas.</summary>
    public IReadOnlyList<FilaParametro> FilasParametros => _filasParametros ??= CrearFilasParametros();

    private List<FilaParametro> CrearFilasParametros()
    {
        var lista = _datos.ListaBlanca;
        var filas = _datos.Parametros
            .Select(p =>
            {
                var enTabla = _datos.CamposTablas.TryGetValue(p.Categoria, out var campos) && campos.Contains(p.Nombre);
                var fila = new FilaParametro
                {
                    Categoria = p.Categoria, CategoriaTexto = Mayuscula(NombreCategoria(p.Categoria)), Nombre = p.Nombre,
                    Cantidad = p.Cantidad, EnTabla = enTabla,
                };
                fila.Marcada = lista.Nombres(p.Categoria).Contains(p.Nombre);
                fila.PropertyChanged += (_, e) => { if (e.PropertyName == nameof(FilaParametro.Marcada)) Avisar(nameof(ResumenParametros)); };
                return fila;
            })
            .OrderBy(f => f.CategoriaTexto, StringComparer.CurrentCulture)
            .ThenBy(f => !f.Marcada).ThenBy(f => f.Nombre, StringComparer.CurrentCulture)
            .ToList();
        return filas;
    }

    /// <summary>Texto para filtrar la lista por categoría o nombre.</summary>
    public string FiltroParametros
    {
        get => _filtroParametros;
        set { if (Poner(ref _filtroParametros, value ?? "")) Avisar(nameof(ParametrosVisibles)); }
    }

    public IReadOnlyList<FilaParametro> ParametrosVisibles
    {
        get
        {
            var f = FiltroParametros.Trim();
            var marcadas = Marcadas;
            return FilasParametros
                .Where(x => marcadas.Contains(x.Categoria))
                .Where(x => f.Length == 0 || x.Nombre.Contains(f, StringComparison.CurrentCultureIgnoreCase)
                            || x.CategoriaTexto.Contains(f, StringComparison.CurrentCultureIgnoreCase))
                .ToList();
        }
    }

    public string ResumenParametros
    {
        get
        {
            var marcadas = Marcadas;
            var n = FilasParametros.Count(f => f.Marcada && marcadas.Contains(f.Categoria));
            return n == 1 ? "1 parámetro marcado" : $"{n} parámetros marcados";
        }
    }

    /// <summary>
    /// La lista blanca con lo marcado. Un parámetro «común» (para todas las categorías) sigue siéndolo si está marcado
    /// en todas las categorías que lo tienen; si se desmarca en alguna, pasa a las categorías donde sigue marcado. Las
    /// categorías que este modelo no tiene conservan lo que ya tenían.
    /// </summary>
    public ListaBlanca ListaElegida()
    {
        var lista = _datos.ListaBlanca;
        if (_filasParametros is null) return lista;
        var porCategoria = lista.PorCategoria.ToDictionary(kv => kv.Key, kv => kv.Value.ToList());
        var comunes = new List<string>();
        foreach (var c in lista.Comunes)
        {
            var filas = _filasParametros.Where(f => f.Nombre == c).ToList();
            if (filas.All(f => f.Marcada))
            {
                comunes.Add(c);
                continue;
            }
            foreach (var f in filas.Where(f => f.Marcada))
            {
                if (!porCategoria.TryGetValue(f.Categoria, out var l)) porCategoria[f.Categoria] = l = [];
                if (!l.Contains(c)) l.Add(c);
            }
        }
        foreach (var g in _filasParametros.GroupBy(f => f.Categoria))
        {
            var propios = g.Where(f => f.Marcada && !comunes.Contains(f.Nombre)).Select(f => f.Nombre);
            var antes = porCategoria.TryGetValue(g.Key, out var l) ? l : [];
            var conocidos = g.Select(f => f.Nombre).ToHashSet();
            // Lo que estaba en la lista y este modelo no tiene en esa categoría se conserva.
            porCategoria[g.Key] = antes.Where(n => !conocidos.Contains(n)).Concat(propios).Distinct().ToList();
            if (porCategoria[g.Key].Count == 0) porCategoria.Remove(g.Key);
        }
        return lista with
        {
            Comunes = comunes,
            PorCategoria = porCategoria.ToDictionary(kv => kv.Key, kv => (IReadOnlyList<string>)kv.Value),
        };
    }

    // --- Paso 4 · Revisión y exportar -------------------------------------------------------

    public IReadOnlyList<string> Resumen
    {
        get
        {
            var lineas = new List<string> { $"Perfil: {Perfil}." };
            var marcadas = Filas.Where(f => f.Marcada && f.Editable).ToList();
            lineas.Add("Siempre: información del proyecto, ubicación, niveles, materiales y capas.");
            foreach (var grupo in Catalogo.Grupos.Where(g => g != Catalogo.Datos))
            {
                var textos = marcadas.Where(f => f.Categoria.Grupo == grupo && f.Categoria.ExportaHoy).Select(f => f.Texto).ToList();
                if (textos.Count > 0) lineas.Add($"{grupo}: {string.Join(", ", textos)}.");
            }
            var noSalen = marcadas.Where(f => !f.Categoria.ExportaHoy).Select(f => f.Texto).ToList();
            if (noSalen.Count > 0) lineas.Add("Se cuentan pero no se exportan: " + string.Join(", ", noSalen) + ".");
            lineas.Add($"Parámetros como propiedades: {ResumenParametros}.");
            lineas.Add($"Origen: {TextoOrigen(Origen)}.");
            lineas.Add($"Paquete: {RutaPaquete(_datos.TituloModelo)}");
            lineas.Add(PorIfc ? "Muros cortina y barandillas van por IFC (objetos IFC)." : "Muros cortina y barandillas van como Forma.");
            if (AbrirEnArchicad) lineas.Add("Al terminar se abre la importación en Archicad.");
            lineas.Add("Si ya importaste este modelo, Archicad solo cambia lo que cambió en Revit; lo borrado en Revit "
                       + "se borra solo si lo marcas en la vista previa de Archicad.");
            return lineas;
        }
    }

    public IReadOnlyList<string> AvisosRevision
    {
        get
        {
            var marcadas = Marcadas;
            var avisos = _datos.Avisos.Where(a => marcadas.Contains(a.Categoria)).Select(a => a.Texto).ToList();
            if (Faltan > 0) avisos.Add($"{Faltan} tipos o familias sin mapeo: en el paso 2 están en ámbar.");
            if (!HayArchicad) avisos.Add("Archicad no respondió: no se han podido sugerir favoritos.");
            return avisos;
        }
    }

    public ObservableCollection<FilaProgreso> Progreso { get; } = [];

    public bool Exportando
    {
        get => _exportando;
        private set
        {
            if (!Poner(ref _exportando, value)) return;
            Avisar(nameof(PuedeAtras));
        }
    }

    public bool Terminado
    {
        get => _terminado;
        private set
        {
            if (!Poner(ref _terminado, value)) return;
            Avisar(nameof(PuedeAtras));
        }
    }

    public bool CancelacionPedida { get; private set; }
    public string? MensajeFinal { get => _mensajeFinal; private set => Poner(ref _mensajeFinal, value); }

    /// <summary>Prepara el progreso y devuelve lo elegido. Las filas son las etapas que hará el exportador.</summary>
    public EleccionExportacion EmpezarExportacion(IEnumerable<string> etapas)
    {
        CancelacionPedida = false;
        MensajeFinal = null;
        Progreso.Clear();
        foreach (var e in etapas) Progreso.Add(new FilaProgreso { Nombre = e });
        Exportando = true;
        return new EleccionExportacion(Marcadas, Origen, Carpeta, AbrirEnArchicad, ListaElegida(), PorIfc);
    }

    public void PedirCancelacion()
    {
        if (Exportando) CancelacionPedida = true;
    }

    public void TerminarExportacion(string mensaje, bool ok)
    {
        Exportando = false;
        Terminado = ok;
        MensajeFinal = mensaje;
    }

    /// <summary>Preferencias a guardar al exportar.</summary>
    public Preferencias PreferenciasActuales()
    {
        var porPerfil = ClavesDelPerfil(Perfil);
        var desmarcadas = Filas.Where(f => !f.Marcada && porPerfil.Contains(f.Categoria.Clave)).Select(f => f.Categoria.Clave).ToList();
        return new Preferencias
        {
            Perfil = Perfil,
            Desmarcadas = desmarcadas,
            Origen = Origen,
            Carpeta = Carpeta == _datos.CarpetaPorDefecto ? null : Carpeta,
            AbrirEnArchicad = AbrirEnArchicad,
            PorIfc = PorIfc,
        };
    }

    public static string TextoOrigen(OrigenCoordenadas o) => o switch
    {
        OrigenCoordenadas.ProjectBasePoint => "punto base de proyecto",
        OrigenCoordenadas.SurveyPoint => "punto de reconocimiento",
        _ => "origen interno de Revit",
    };

    private static string Mayuscula(string texto) => texto.Length == 0 ? texto : char.ToUpper(texto[0]) + texto[1..];

    private static string NombreCategoria(string clave) => Catalogo.Buscar(clave)?.Nombre ?? clave;
}
