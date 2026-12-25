using System.Collections.ObjectModel;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace BimBridge.Core.Interfaz;

public enum EstadoArchivo { EnEspera, Exportando, Exportado, Fallo, Cancelado }

/// <summary>Lo que se sabe de un .rvt sin abrirlo.</summary>
/// <param name="Version">Versión de Revit con que se guardó («2026»); null si no se pudo leer.</param>
/// <param name="Impedimento">Por qué no se puede exportar; null si se puede intentar.</param>
public sealed record FichaRevit(string? Version, bool Colaborativo = false, string? Nota = null, string? Impedimento = null);

/// <summary>Un archivo de la lista.</summary>
public sealed class FilaArchivo : Observable
{
    private bool _incluido = true;
    private EstadoArchivo _estado;
    private double _porcentaje;
    private string _detalle = "";
    private string? _paquete;
    private string _titulo = "";

    public required string Ruta { get; init; }
    public required FichaRevit Ficha { get; init; }
    public string Archivo => ListaArchivos.Archivo(Ruta);
    public string Carpeta => ListaArchivos.Carpeta(Ruta);
    public string Version => Ficha.Version ?? "?";

    /// <summary>Nombre del paquete sin «.bimbridge».</summary>
    public string Titulo { get => _titulo; internal set => Poner(ref _titulo, value); }
    public bool Incluido { get => _incluido; set => Poner(ref _incluido, value); }
    public double Porcentaje { get => _porcentaje; set => Poner(ref _porcentaje, value); }
    /// <summary>Texto corto de la columna Estado.</summary>
    public string Detalle { get => _detalle; set => Poner(ref _detalle, value); }
    /// <summary>Carpeta del paquete escrito; null si aún no hay.</summary>
    public string? Paquete { get => _paquete; internal set { if (Poner(ref _paquete, value)) Avisar(nameof(HayPaquete)); } }
    public bool HayPaquete => Paquete is not null;
    /// <summary>Texto completo del resultado (lo que se contó, avisos y errores), para el informe.</summary>
    public string Mensaje { get; internal set; } = "";
    public TimeSpan Duracion { get; internal set; }

    private readonly Dictionary<string, TimeSpan> _tiempos = [];
    private readonly System.Diagnostics.Stopwatch _reloj = new();
    private string? _etapa;

    /// <summary>Cuánto tardó cada parte, de más a menos.</summary>
    public IReadOnlyList<(string Etapa, TimeSpan Tiempo)> Tiempos =>
        _tiempos.Select(p => (p.Key, p.Value)).OrderByDescending(p => p.Value).ToList();

    /// <summary>El tiempo que pase desde ahora se apunta a esta etapa; null para el reloj.</summary>
    public void EntrarEnEtapa(string? etapa)
    {
        if (etapa == _etapa) return;
        if (_etapa is not null) _tiempos[_etapa] = _tiempos.GetValueOrDefault(_etapa) + _reloj.Elapsed;
        _etapa = etapa;
        _reloj.Restart();
    }

    internal void OlvidarTiempos()
    {
        _etapa = null;
        _tiempos.Clear();
    }

    public EstadoArchivo Estado
    {
        get => _estado;
        internal set
        {
            if (!Poner(ref _estado, value)) return;
            Avisar(nameof(ConProblema));
            Avisar(nameof(Bien));
        }
    }

    public bool ConProblema => Estado is EstadoArchivo.Fallo or EstadoArchivo.Cancelado;
    public bool Bien => Estado == EstadoArchivo.Exportado;
}

/// <summary>Una casilla de «Qué se exporta»: vale para todos los archivos de la lista.</summary>
public sealed class CasillaCategoria : Observable
{
    private bool _marcada;
    public required CategoriaCatalogo Categoria { get; init; }
    public string Texto => char.ToUpper(Categoria.Nombre[0]) + Categoria.Nombre[1..];
    public bool Marcada { get => _marcada; set => Poner(ref _marcada, value); }
}

public sealed record GrupoCasillas(string Nombre, IReadOnlyList<CasillaCategoria> Casillas);

/// <summary>Lo que se le pide al exportador para un archivo.</summary>
public sealed record TrabajoArchivo(string Ruta, string Titulo, string Paquete, EleccionExportacion Eleccion);

/// <param name="ConAvisos">Se exportó, pero el informe trae algo que conviene leer.</param>
public sealed record ResultadoArchivo(bool Ok, string Mensaje, string? Paquete, bool ConAvisos = false);

/// <summary>La última lista y sus opciones (%AppData%\BimBridge\varios.json).</summary>
public sealed record PreferenciasVarios
{
    public IReadOnlyList<string> Archivos { get; init; } = [];
    public string Perfil { get; init; } = Catalogo.PerfilPorDefecto;
    /// <summary>Claves marcadas; null = las del perfil.</summary>
    public IReadOnlyList<string>? Marcadas { get; init; }
    public OrigenCoordenadas Origen { get; init; } = OrigenCoordenadas.ProjectBasePoint;
    public string? Carpeta { get; init; }
    public bool PorIfc { get; init; }

    private static readonly JsonSerializerOptions Opciones = new() { WriteIndented = true, Converters = { new JsonStringEnumConverter() } };

    public static string RutaPorDefecto => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "BimBridge", "varios.json");

    /// <summary>Si el archivo está dañado, devuelve las de fábrica y el motivo. Si aún no existe, null.</summary>
    public static (PreferenciasVarios? Preferencias, string? Problema) Cargar(string ruta)
    {
        if (!File.Exists(ruta)) return (null, null);
        try
        {
            var p = JsonSerializer.Deserialize<PreferenciasVarios>(File.ReadAllText(ruta), Opciones);
            return (p is null ? null : p with { Archivos = p.Archivos ?? [], Perfil = p.Perfil ?? Catalogo.PerfilPorDefecto }, null);
        }
        catch (Exception ex) when (ex is JsonException or IOException or UnauthorizedAccessException)
        {
            return (null, $"No se pudo leer la última lista de archivos en {ruta} ({ex.Message}).");
        }
    }

    public void Guardar(string ruta)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(ruta)!);
        File.WriteAllText(ruta, JsonSerializer.Serialize(this, Opciones));
    }
}

/// <summary>
/// Ventana «Exportar varios archivos». No conoce WPF ni Revit: recibe cómo leer la ficha de un .rvt y cómo exportar
/// uno, y se ocupa de la lista, del orden, de seguir si uno falla y del informe.
/// </summary>
public sealed class VariosModelo : Observable
{
    private readonly Func<string, FichaRevit> _ficha;
    private readonly PerfilesOficina _perfiles;
    private string _perfil = Catalogo.PerfilPorDefecto;
    private OrigenCoordenadas _origen;
    private string _carpeta;
    private bool _porIfc;
    private bool _exportando;
    private string _resumen = "";

    public VariosModelo(Func<string, FichaRevit> ficha, PerfilesOficina perfiles, PreferenciasVarios preferencias, string carpetaPorDefecto)
    {
        _ficha = ficha;
        _perfiles = perfiles;
        NombresPerfiles = Catalogo.Perfiles.Keys.Concat(perfiles.Perfiles.Select(p => p.Nombre)).ToList();
        Grupos = Catalogo.Grupos.Where(g => g != Catalogo.Datos)
            .Select(g => new GrupoCasillas(g, Catalogo.Categorias.Where(c => c.Grupo == g).Select(c => new CasillaCategoria { Categoria = c }).ToList()))
            .ToList();
        if (NombresPerfiles.Contains(preferencias.Perfil)) _perfil = preferencias.Perfil;
        AplicarPerfil();
        _origen = preferencias.Origen;
        _porIfc = preferencias.PorIfc;
        _carpeta = string.IsNullOrWhiteSpace(preferencias.Carpeta) ? carpetaPorDefecto : preferencias.Carpeta;
        if (preferencias.Marcadas is { } marcadas)
            foreach (var c in Casillas) c.Marcada = marcadas.Contains(c.Categoria.Clave);
        foreach (var c in Casillas)
            c.PropertyChanged += (_, e) => { if (e.PropertyName == nameof(CasillaCategoria.Marcada)) Avisar(nameof(ResumenCategorias)); };
        Anadir(preferencias.Archivos.Where(File.Exists));
    }

    // --- La lista -------------------------------------------------------------------------------

    public ObservableCollection<FilaArchivo> Archivos { get; } = [];

    /// <summary>Añade los .rvt que no estén ya. Devuelve cuántos entraron.</summary>
    public int Anadir(IEnumerable<string> rutas)
    {
        var n = 0;
        foreach (var ruta in rutas.Where(ListaArchivos.EsProyecto).ToList())
        {
            if (Exportando || Archivos.Any(a => a.Ruta.Equals(ruta, StringComparison.OrdinalIgnoreCase))) continue;
            var ficha = _ficha(ruta);
            var fila = new FilaArchivo { Ruta = ruta, Ficha = ficha, Detalle = ficha.Impedimento ?? ficha.Nota ?? "" };
            fila.PropertyChanged += (_, e) => { if (e.PropertyName == nameof(FilaArchivo.Incluido)) AvisarLista(); };
            Archivos.Add(fila);
            n++;
        }
        RenombrarPaquetes();
        return n;
    }

    public void Quitar(IEnumerable<FilaArchivo> filas)
    {
        if (Exportando) return;
        foreach (var f in filas.ToList()) Archivos.Remove(f);
        RenombrarPaquetes();
    }

    private void RenombrarPaquetes()
    {
        var titulos = ListaArchivos.Titulos(Archivos.Select(a => a.Ruta));
        foreach (var a in Archivos) a.Titulo = titulos[a.Ruta];
        AvisarLista();
    }

    private void AvisarLista()
    {
        Avisar(nameof(ResumenLista));
        Avisar(nameof(PuedeExportar));
    }

    public int Marcados => Archivos.Count(a => a.Incluido);

    public string ResumenLista => Archivos.Count switch
    {
        0 => "Añade los archivos de Revit que quieres exportar.",
        1 => Marcados == 1 ? "1 archivo, marcado para exportar" : "1 archivo, sin marcar",
        var n => $"{n} archivos, {Marcados} para exportar",
    };

    public bool PuedeExportar => !Exportando && Marcados > 0;

    // --- Opciones -------------------------------------------------------------------------------

    public IReadOnlyList<string> NombresPerfiles { get; }
    public IReadOnlyList<GrupoCasillas> Grupos { get; }
    private IEnumerable<CasillaCategoria> Casillas => Grupos.SelectMany(g => g.Casillas);

    public string Perfil
    {
        get => _perfil;
        set
        {
            if (value is null || !NombresPerfiles.Contains(value) || !Poner(ref _perfil, value)) return;
            AplicarPerfil();
            if (_perfiles.Buscar(value) is { } propio)
            {
                Origen = propio.Origen;
                PorIfc = propio.PorIfc;
            }
        }
    }

    private void AplicarPerfil()
    {
        var grupos = Catalogo.Perfiles.GetValueOrDefault(_perfil);
        var claves = _perfiles.Buscar(_perfil)?.Marcadas;
        foreach (var c in Casillas)
            c.Marcada = grupos?.Contains(c.Categoria.Grupo) ?? claves?.Contains(c.Categoria.Clave) ?? false;
    }

    public string ResumenCategorias => $"Elegir qué se exporta ({Casillas.Count(c => c.Marcada)} de {Casillas.Count()} marcadas)";

    public OrigenCoordenadas Origen { get => _origen; set => Poner(ref _origen, value); }
    public bool PorIfc { get => _porIfc; set => Poner(ref _porIfc, value); }
    public string Carpeta { get => _carpeta; set => Poner(ref _carpeta, value ?? ""); }

    /// <summary>Lo que viaja de un archivo. «Datos» (proyecto, ubicación, niveles) va siempre.</summary>
    public EleccionExportacion Eleccion() => new(
        Casillas.Where(c => c.Marcada).Select(c => c.Categoria.Clave).Append("DATOS").ToHashSet(), Origen, Carpeta, AbrirEnArchicad: false, PorIfc: PorIfc);

    public PreferenciasVarios PreferenciasActuales() => new()
    {
        Archivos = Archivos.Select(a => a.Ruta).ToList(),
        Perfil = Perfil,
        Marcadas = Casillas.Where(c => c.Marcada).Select(c => c.Categoria.Clave).ToList(),
        Origen = Origen,
        Carpeta = Carpeta,
        PorIfc = PorIfc,
    };

    // --- Exportar -------------------------------------------------------------------------------

    public bool Exportando { get => _exportando; private set { if (Poner(ref _exportando, value)) { Avisar(nameof(PuedeEditar)); AvisarLista(); } } }
    public bool PuedeEditar => !Exportando;
    public bool CancelacionPedida { get; private set; }
    public string Resumen { get => _resumen; private set => Poner(ref _resumen, value); }
    /// <summary>Todos los marcados salieron bien.</summary>
    public bool TodoBien { get; private set; }

    public void PedirCancelacion()
    {
        if (!Exportando) return;
        CancelacionPedida = true;
        Resumen = "Cancelando: termina el paso en curso y para…";
    }

    /// <summary>
    /// Exporta los marcados de uno en uno. Un fallo se anota y se sigue con el siguiente. Los que salen bien quedan
    /// desmarcados, así que volver a pulsar Exportar repite solo los que faltan.
    /// </summary>
    /// <param name="exportarUno">Abre, exporta y cierra un archivo. Lanza OperationCanceledException si se canceló.</param>
    /// <param name="escribirInforme">Se llama después de cada archivo: si Revit se cierra a la mitad, lo hecho queda anotado.</param>
    public void Exportar(Func<TrabajoArchivo, FilaArchivo, ResultadoArchivo> exportarUno, Action<string> escribirInforme)
    {
        if (!PuedeExportar) return;
        var eleccion = Eleccion();
        var cola = Archivos.Where(a => a.Incluido).ToList();
        var inicio = DateTime.Now;
        string? problemaInforme = null;

        void Informar(bool terminado)
        {
            try
            {
                escribirInforme(Informe(cola, eleccion, inicio, terminado));
                problemaInforme = null;
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                problemaInforme = ex.Message;
            }
        }

        CancelacionPedida = false;
        Exportando = true;
        try
        {
            foreach (var f in cola)
            {
                f.Estado = EstadoArchivo.EnEspera;
                f.Porcentaje = 0;
                f.Paquete = null;
                f.Mensaje = "";
                f.Duracion = TimeSpan.Zero;
                f.OlvidarTiempos();
                f.Detalle = "En espera";
            }
            for (var i = 0; i < cola.Count; i++)
            {
                var f = cola[i];
                if (CancelacionPedida)
                {
                    Cancelar(f, "Cancelado antes de empezar");
                    continue;
                }
                Resumen = $"Archivo {i + 1} de {cola.Count}: {f.Archivo}";
                f.Estado = EstadoArchivo.Exportando;
                var reloj = System.Diagnostics.Stopwatch.StartNew();
                f.EntrarEnEtapa("Abrir el archivo");
                try
                {
                    var r = f.Ficha.Impedimento is { } no
                        ? new ResultadoArchivo(false, no, null)
                        : exportarUno(new TrabajoArchivo(f.Ruta, f.Titulo,
                            Path.Combine(Carpeta, PaqueteProyecto.NombreCarpeta(f.Titulo)), eleccion), f);
                    f.Duracion = reloj.Elapsed;
                    Anotar(f, r);
                }
                catch (OperationCanceledException)
                {
                    CancelacionPedida = true;
                    f.Duracion = reloj.Elapsed;
                    Cancelar(f, "Cancelado: no se escribió su paquete");
                }
                catch (Exception ex)
                {
                    // Cualquier fallo de Revit con un archivo (dañado, sin permiso, familia rota…) no debe parar la lista.
                    f.Duracion = reloj.Elapsed;
                    Anotar(f, new ResultadoArchivo(false, $"{ex.Message} ({ex.GetType().Name})", null));
                }
                f.EntrarEnEtapa(null);
                Informar(terminado: false);
            }
            Informar(terminado: true);
        }
        finally
        {
            Exportando = false;
        }
        TodoBien = cola.All(f => f.Bien);
        Resumen = Final(cola) + (problemaInforme is null ? "" : $" No se pudo escribir el informe: {problemaInforme}");
    }

    private static void Anotar(FilaArchivo f, ResultadoArchivo r)
    {
        f.Mensaje = r.Mensaje;
        f.Paquete = r.Ok ? r.Paquete : null;
        f.Porcentaje = r.Ok ? 100 : 0;
        f.Estado = r.Ok ? EstadoArchivo.Exportado : EstadoArchivo.Fallo;
        f.Detalle = r.Ok
            ? (r.ConAvisos ? "Exportado, con avisos" : "Exportado") + $" · {Tiempo(f.Duracion)}"
            : "No exportado: " + r.Mensaje.Split('\n')[0];
        if (r.Ok) f.Incluido = false;
    }

    private static void Cancelar(FilaArchivo f, string motivo)
    {
        f.Estado = EstadoArchivo.Cancelado;
        f.Porcentaje = 0;
        f.Detalle = f.Mensaje = motivo;
    }

    private static string Final(IReadOnlyList<FilaArchivo> cola)
    {
        var bien = cola.Count(f => f.Bien);
        var mal = cola.Count(f => f.Estado == EstadoArchivo.Fallo);
        var cancelados = cola.Count(f => f.Estado == EstadoArchivo.Cancelado);
        var texto = $"{bien} de {cola.Count} archivos exportados.";
        if (mal > 0) texto += mal == 1 ? " 1 no se pudo exportar." : $" {mal} no se pudieron exportar.";
        if (cancelados > 0) texto += cancelados == 1 ? " 1 cancelado." : $" {cancelados} cancelados.";
        return texto;
    }

    private static string Tiempo(TimeSpan t) => t.TotalSeconds < 60 ? $"{Math.Ceiling(t.TotalSeconds):0} s" : $"{(int)t.TotalMinutes} min {t.Seconds} s";

    /// <summary>Informe en texto, para leer con el Bloc de notas.</summary>
    private static string Informe(IReadOnlyList<FilaArchivo> cola, EleccionExportacion eleccion, DateTime inicio, bool terminado)
    {
        var s = new StringBuilder();
        s.AppendLine("BIM Bridge · Exportar varios archivos de Revit");
        s.AppendLine($"Empezó: {inicio:dd/MM/yyyy HH:mm}");
        s.AppendLine($"Origen de coordenadas: {AsistenteModelo.TextoOrigen(eleccion.Origen)}");
        s.AppendLine($"Carpeta de los paquetes: {eleccion.Carpeta}");
        s.AppendLine(terminado ? $"Terminó: {DateTime.Now:dd/MM/yyyy HH:mm}. {Final(cola)}"
            : "SIN TERMINAR: si Revit se cerró, los que dicen «En espera» no se llegaron a exportar.");
        s.AppendLine();
        for (var i = 0; i < cola.Count; i++)
        {
            var f = cola[i];
            var estado = f.Estado switch
            {
                EstadoArchivo.Exportado => "EXPORTADO",
                EstadoArchivo.Fallo => "NO EXPORTADO",
                EstadoArchivo.Cancelado => "CANCELADO",
                _ => "En espera",
            };
            s.AppendLine($"{i + 1}. {f.Archivo} · {estado}{(f.Duracion > TimeSpan.Zero ? " · " + Tiempo(f.Duracion) : "")}");
            s.AppendLine($"   {f.Ruta}");
            foreach (var linea in f.Mensaje.Split('\n', StringSplitOptions.RemoveEmptyEntries)) s.AppendLine("   " + linea.TrimEnd());
            var lentas = f.Tiempos.Where(t => t.Tiempo.TotalSeconds >= 1).ToList();
            if (lentas.Count > 0) s.AppendLine("   Lo que más tardó: " + string.Join(" · ", lentas.Select(t => $"{t.Etapa} {Tiempo(t.Tiempo)}")));
            s.AppendLine();
        }
        return s.ToString();
    }
}
