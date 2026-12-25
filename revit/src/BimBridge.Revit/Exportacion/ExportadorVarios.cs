using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Events;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Events;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Commands;
using BimBridge.Revit.Interfaz;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// La parte de Revit de «Exportar varios archivos»: lee la ficha de un .rvt sin abrirlo, y lo abre, exporta y cierra
/// sin guardar. Mientras trabaja contesta los avisos de Revit, para que ninguno deje la lista parada esperando a
/// alguien; todo lo contestado queda en el informe.
/// </summary>
public sealed class ExportadorVarios(UIApplication ui, ListaBlanca lista) : IDisposable
{
    /// <summary>Botón «Omitir y continuar abriendo el proyecto» del diálogo de referencias no resueltas (vínculo de comando 2).</summary>
    private const int ContinuarSinReferencias = (int)TaskDialogResult.CommandLink2;

    private readonly Autodesk.Revit.ApplicationServices.Application _app = ui.Application;
    private readonly SortedSet<string> _avisosRevit = [];
    private readonly List<string> _contestado = [];
    private bool _vigilando;
    private Document? _delUsuario;

    public static FichaRevit LeerFicha(string ruta, string versionRevit)
    {
        try
        {
            using var info = BasicFileInfo.Extract(ruta);
            var version = info.Format;
            if (info.IsSavedInLaterVersion)
            {
                return new FichaRevit(version, info.IsWorkshared,
                    Impedimento: $"Se guardó con Revit {version}, posterior a este (Revit {versionRevit}): ábrelo con Revit {version}.");
            }
            var notas = new List<string>();
            if (!info.IsSavedInCurrentVersion) notas.Add($"De Revit {version}: tardará más en abrir");
            if (info.IsWorkshared) notas.Add("Colaborativo: se abre desenlazado del central");
            return new FichaRevit(version, info.IsWorkshared, string.Join(" · ", notas));
        }
        catch (Exception ex) when (ex is Autodesk.Revit.Exceptions.ApplicationException or IOException or UnauthorizedAccessException)
        {
            // Se deja en la lista: al exportar se intenta abrir, y si falla queda en el informe.
            return new FichaRevit(null, Nota: $"No se pudo leer: puede estar dañado ({ex.Message})");
        }
    }

    public ResultadoArchivo Exportar(TrabajoArchivo trabajo, IProgresoExportacion progreso)
    {
        Vigilar();
        _avisosRevit.Clear();
        _contestado.Clear();

        var info = new FileInfo(trabajo.Ruta);
        if (!info.Exists) return new ResultadoArchivo(false, "El archivo ya no está en esa carpeta.", null);
        var antes = (info.Length, info.LastWriteTimeUtc);

        var abierto = Abiertos().FirstOrDefault(d => d.PathName.Equals(trabajo.Ruta, StringComparison.OrdinalIgnoreCase));
        if (abierto is { IsLinked: true })
        {
            return new ResultadoArchivo(false, "Está vinculado en un proyecto que tienes abierto en Revit, y abrirlo descargaría ese vínculo. "
                + "Cierra ese proyecto y vuelve a exportar.", null);
        }

        _delUsuario = abierto;
        var doc = abierto ?? Abrir(trabajo.Ruta);
        ResultadoExportacion r;
        try
        {
            progreso.Avanzar(0, 5, "Contando elementos…");
            var conteos = LectorModelo.Leer(doc).Conteos;
            // Como en el asistente: solo viajan las categorías que el modelo tiene.
            var eleccion = trabajo.Eleccion with
            {
                Categorias = trabajo.Eleccion.Categorias.Where(c => c == "DATOS" || conteos.GetValueOrDefault(c) > 0).ToHashSet(),
            };
            // Los vínculos se leen aunque ninguno esté cargado: así el informe dice cuál faltó.
            var (vinculos, avisosVinculos) = trabajo.Eleccion.Categorias.Contains(Vinculos.Clave)
                ? ExportadorVinculos.Leer(doc, ExportadorProyecto.Leer(doc, eleccion.Origen).Marco)
                : ([], []);
            r = ExportarCommand.ExportarPaquete(_app, doc, eleccion, progreso, trabajo.Paquete, lista,
                vinculos: vinculos.Select(v => v.Datos).ToList(), archivo: Path.GetFileName(trabajo.Ruta));
            if (r is { Ok: true, Carpeta: { } carpeta })
                r = r with { Mensaje = r.Mensaje + ExportarCommand.ExportarVinculos(_app, eleccion, progreso, carpeta, lista, vinculos, avisosVinculos, conteos) };
        }
        finally
        {
            // El que ya estaba abierto es del usuario: se deja como estaba.
            if (abierto is null) doc.Close(false);
        }

        var texto = r.Mensaje;
        if (abierto is not null) texto += "\nYa estaba abierto en Revit: se exportó tal como está ahora, con los cambios sin guardar.";
        info.Refresh();
        if (abierto is null && (!info.Exists || antes != (info.Length, info.LastWriteTimeUtc)))
            texto += "\n⚠ El archivo de Revit cambió en el disco mientras se exportaba (este plugin no lo guarda): comprueba si alguien más lo usa.";
        texto += string.Concat(_contestado.Distinct().Select(a => "\n⚠ " + a));
        var conAvisos = texto.Contains('⚠');
        if (_avisosRevit.Count > 0)
        {
            texto += $"\n(Revit dio {_avisosRevit.Count} avisos al abrir y leer el modelo; no afectan al paquete: "
                + string.Join(" · ", _avisosRevit.Take(3)) + (_avisosRevit.Count > 3 ? " …)" : ")");
        }
        return new ResultadoArchivo(r.Ok, texto, r.Carpeta, conAvisos);
    }

    private IEnumerable<Document> Abiertos() => _app.Documents.Cast<Document>();

    private Document Abrir(string ruta)
    {
        var colaborativo = false;
        try
        {
            using var info = BasicFileInfo.Extract(ruta);
            colaborativo = info.IsWorkshared;
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException)
        {
            // Si la ficha no se lee, OpenDocumentFile dirá el motivo exacto.
        }
        using var opciones = new OpenOptions
        {
            // Desenlazado, ni se crea archivo local ni se puede sincronizar nada con el central.
            DetachFromCentralOption = colaborativo ? DetachFromCentralOption.DetachAndPreserveWorksets : DetachFromCentralOption.DoNotDetach,
        };
        if (colaborativo)
        {
            // Un subproyecto cerrado no trae sus elementos ni sus vínculos.
            using var todos = new WorksetConfiguration(WorksetConfigurationOption.OpenAllWorksets);
            opciones.SetOpenWorksetsConfiguration(todos);
        }
        return _app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(ruta), opciones);
    }

    // --- Avisos de Revit ------------------------------------------------------------------------

    private void Vigilar()
    {
        if (_vigilando) return;
        _app.FailuresProcessing += ContestarFallos;
        ui.DialogBoxShowing += ContestarDialogo;
        _vigilando = true;
    }

    public void Dispose()
    {
        if (!_vigilando) return;
        _app.FailuresProcessing -= ContestarFallos;
        ui.DialogBoxShowing -= ContestarDialogo;
        _vigilando = false;
    }

    private void ContestarFallos(object? _, FailuresProcessingEventArgs e)
    {
        var acceso = e.GetFailuresAccessor();
        var mensajes = acceso.GetFailureMessages();
        if (mensajes.Count == 0) return;
        var errores = mensajes.Where(f => f.GetSeverity() != FailureSeverity.Warning).ToList();
        foreach (var f in mensajes.Where(f => f.GetSeverity() == FailureSeverity.Warning)) _avisosRevit.Add(f.GetDescriptionText());
        acceso.DeleteAllWarnings();
        if (errores.Count == 0)
        {
            e.SetProcessingResult(FailureProcessingResult.Continue);
            return;
        }
        // Un error (al actualizar un archivo antiguo, por ejemplo) se resuelve como propone Revit, una sola vez: el
        // modelo no se guarda. Si no tiene solución, o el proyecto es uno que el usuario tiene abierto, se deshace esa
        // operación.
        var seResuelven = _delUsuario?.Equals(acceso.GetDocument()) != true && errores.All(f => f.HasResolutions() && acceso.GetAttemptedResolutionTypes(f).Count == 0
            && acceso.IsFailureResolutionPermitted(f));
        foreach (var f in errores)
        {
            _contestado.Add($"Revit dio un error: «{f.GetDescriptionText()}». "
                + (seResuelven ? $"Se aplicó su solución («{f.GetDefaultResolutionCaption()}»); revisa ese elemento." : "Se deshizo esa operación."));
            if (seResuelven) acceso.ResolveFailure(f);
        }
        e.SetProcessingResult(seResuelven ? FailureProcessingResult.ProceedWithCommit : FailureProcessingResult.ProceedWithRollBack);
    }

    private void ContestarDialogo(object? _, DialogBoxShowingEventArgs e)
    {
        var texto = e switch
        {
            TaskDialogShowingEventArgs t => t.Message,
            MessageBoxShowingEventArgs m => m.Message,
            _ => "",
        };
        var sinReferencias = e.DialogId == "TaskDialog_Unresolved_References";
        var cerrado = e.OverrideResult(sinReferencias ? ContinuarSinReferencias : (int)TaskDialogResult.Cancel);
        if (!cerrado) cerrado = e.OverrideResult((int)TaskDialogResult.Close) || e.OverrideResult((int)TaskDialogResult.Ok);
        _contestado.Add(sinReferencias
            ? "Le faltan archivos vinculados (Revit no los encuentra): se exportó sin ellos."
            : $"Revit mostró una ventana y se cerró sola ({e.DialogId}){(texto.Length > 0 ? $": «{texto.ReplaceLineEndings(" ")}»" : "")}.");
    }
}
