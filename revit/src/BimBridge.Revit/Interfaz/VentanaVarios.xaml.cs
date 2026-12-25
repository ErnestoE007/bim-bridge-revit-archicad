using System.ComponentModel;
using System.Diagnostics;
using System.Windows;
using System.Windows.Threading;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Commands;

namespace BimBridge.Revit.Interfaz;

/// <summary>Ventana «Exportar varios archivos» sobre <see cref="VariosModelo"/>.</summary>
public partial class VentanaVarios : Window
{
    private const string Rotulo = "Exportar varios archivos";

    private readonly VariosModelo _modelo;
    private readonly Func<TrabajoArchivo, IProgresoExportacion, ResultadoArchivo> _exportar;
    private readonly Action _dejarDeVigilar;
    private readonly Action _guardarPreferencias;
    private readonly Func<string, string> _importar;
    private string? _informe;

    /// <param name="dejarDeVigilar">Al acabar, los avisos de Revit vuelven a salir como siempre.</param>
    /// <param name="importar">Abre la importación en Archicad con un paquete y devuelve qué pasó.</param>
    public VentanaVarios(
        VariosModelo modelo, Func<TrabajoArchivo, IProgresoExportacion, ResultadoArchivo> exportar, Action dejarDeVigilar,
        Action guardarPreferencias, Func<string, string> importar)
    {
        InitializeComponent();
        _modelo = modelo;
        _exportar = exportar;
        _dejarDeVigilar = dejarDeVigilar;
        _guardarPreferencias = guardarPreferencias;
        _importar = importar;
        DataContext = modelo;
    }

    // --- La lista -------------------------------------------------------------------------------

    private void Anadir_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.OpenFileDialog
        {
            Filter = "Proyectos de Revit (*.rvt)|*.rvt", Title = "Añadir archivos de Revit", Multiselect = true,
        };
        if (dialogo.ShowDialog(this) == true) Anadir(dialogo.FileNames);
    }

    private void AnadirCarpeta_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.OpenFolderDialog { Title = "Añadir los proyectos de una carpeta" };
        if (dialogo.ShowDialog(this) != true) return;
        try
        {
            Anadir(ListaArchivos.Buscar(dialogo.FolderName));
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, ex.Message, Rotulo, MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private void Anadir(IReadOnlyList<string> rutas)
    {
        if (_modelo.Anadir(rutas) == 0)
        {
            MessageBox.Show(this, "No hay archivos nuevos que añadir: o ya están en la lista, o son copias de seguridad de Revit (Casa.0001.rvt).",
                Rotulo, MessageBoxButton.OK, MessageBoxImage.Information);
        }
    }

    private void Quitar_Click(object sender, RoutedEventArgs e) => _modelo.Quitar(Tabla.SelectedItems.OfType<FilaArchivo>());

    private void ElegirCarpeta_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.OpenFolderDialog { Title = "Carpeta de salida", InitialDirectory = _modelo.Carpeta };
        if (dialogo.ShowDialog(this) == true) _modelo.Carpeta = dialogo.FolderName;
    }

    // --- Exportar -------------------------------------------------------------------------------

    private void Exportar_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            if (!Path.IsPathFullyQualified(_modelo.Carpeta))
                throw new IOException("Escribe una ruta completa, por ejemplo C:\\Users\\tú\\Documents\\BIM Bridge.");
            Directory.CreateDirectory(_modelo.Carpeta);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
        {
            MessageBox.Show(this, $"La carpeta de salida no sirve:\n{ex.Message}", Rotulo, MessageBoxButton.OK, MessageBoxImage.Warning);
            Carpeta.Focus();
            return;
        }
        GuardarPreferencias();

        var informe = Path.Combine(_modelo.Carpeta, $"Exportar varios {DateTime.Now:yyyy-MM-dd HH.mm.ss}.txt");
        BotonExportar.Visibility = Visibility.Collapsed;
        BotonCancelar.Visibility = Visibility.Visible;
        try
        {
            _modelo.Exportar(
                (trabajo, fila) =>
                {
                    Tabla.ScrollIntoView(fila);
                    fila.Detalle = "Abriendo en Revit… (la ventana no responde mientras se abre)";
                    Respirar(siempre: true);
                    return _exportar(trabajo, new Progreso(this, fila));
                },
                texto =>
                {
                    File.WriteAllText(informe, texto);
                    _informe = informe;
                    BotonInforme.IsEnabled = true;
                });
        }
        finally
        {
            _dejarDeVigilar();
            BotonCancelar.Visibility = Visibility.Collapsed;
            BotonExportar.Visibility = Visibility.Visible;
        }
    }

    /// <summary>Las etapas de un archivo, en una sola barra.</summary>
    private sealed class Progreso(VentanaVarios ventana, FilaArchivo fila) : IProgresoExportacion
    {
        public void Avanzar(int etapa, double porcentaje, string estado)
        {
            fila.Porcentaje = Math.Max(fila.Porcentaje, 100.0 * (etapa + Math.Clamp(porcentaje, 0, 100) / 100) / ExportarCommand.Etapas.Length);
            fila.EntrarEnEtapa(ExportarCommand.Etapas[etapa]);
            fila.Detalle = $"{ExportarCommand.Etapas[etapa]}: {estado}";
            ventana.Respirar();
            if (ventana._modelo.CancelacionPedida) throw new OperationCanceledException();
        }
    }

    // La API de Revit solo funciona en este hilo: se deja respirar a la ventana para que pinte y atienda Cancelar.
    // Como mucho diez veces por segundo: en un modelo de miles de elementos, pintar cada aviso cuesta más que leerlo.
    private void Respirar(bool siempre = false)
    {
        if (!siempre && _ultimoRespiro.IsRunning && _ultimoRespiro.ElapsedMilliseconds < 100) return;
        Dispatcher.Invoke(DispatcherPriority.Background, new Action(() => { }));
        _ultimoRespiro.Restart();
    }

    private readonly System.Diagnostics.Stopwatch _ultimoRespiro = new();

    private void Cancelar_Click(object sender, RoutedEventArgs e) => _modelo.PedirCancelacion();

    private void Cerrar_Click(object sender, RoutedEventArgs e) => Close();

    protected override void OnClosing(CancelEventArgs e)
    {
        if (_modelo.Exportando)
        {
            _modelo.PedirCancelacion();
            e.Cancel = true;
        }
        else
        {
            GuardarPreferencias();
        }
        base.OnClosing(e);
    }

    private void GuardarPreferencias()
    {
        try
        {
            _guardarPreferencias();
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, $"No se pudo guardar la lista para la próxima vez:\n{ex.Message}", Rotulo, MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    // --- Después --------------------------------------------------------------------------------

    private void Importar_Click(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is FilaArchivo { Paquete: { } paquete })
            MessageBox.Show(this, _importar(paquete), Rotulo, MessageBoxButton.OK, MessageBoxImage.Information);
    }

    private void Informe_Click(object sender, RoutedEventArgs e)
    {
        if (_informe is not null && File.Exists(_informe)) Process.Start(new ProcessStartInfo("notepad.exe", $"\"{_informe}\"") { UseShellExecute = true });
    }

    private void AbrirCarpeta_Click(object sender, RoutedEventArgs e)
    {
        if (Directory.Exists(_modelo.Carpeta))
            Process.Start(new ProcessStartInfo("explorer.exe", $"\"{_modelo.Carpeta}\"") { UseShellExecute = true });
    }
}
