using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Threading;
using BimBridge.Core;
using BimBridge.Core.Interfaz;

namespace BimBridge.Revit.Interfaz;

/// <summary>Avance de la exportación que ve el usuario. Lanza OperationCanceledException si pulsó Cancelar.</summary>
public interface IProgresoExportacion
{
    void Avanzar(int etapa, double porcentaje, string estado);
}

public sealed record ResultadoExportacion(bool Ok, string Mensaje, string? Carpeta);

/// <summary>Ventana "Exportar a Archicad": asistente de 4 pasos sobre <see cref="AsistenteModelo"/>.</summary>
public partial class AsistenteExportar : Window, IProgresoExportacion
{
    private readonly AsistenteModelo _modelo;
    private readonly string _titulo;
    private readonly IReadOnlyList<string> _etapas;
    private readonly Func<EleccionExportacion, IProgresoExportacion, ResultadoExportacion> _exportar;
    private readonly Action<Mapeos> _guardarMapeos;
    private readonly Action<PerfilesOficina> _guardarPerfiles;
    private string? _carpetaPaquete;

    public AsistenteExportar(
        AsistenteModelo modelo, string titulo, IReadOnlyList<string> etapas,
        Func<EleccionExportacion, IProgresoExportacion, ResultadoExportacion> exportar, Action<Mapeos> guardarMapeos,
        Action<PerfilesOficina> guardarPerfiles)
    {
        InitializeComponent();
        _modelo = modelo;
        _titulo = titulo;
        _etapas = etapas;
        _exportar = exportar;
        _guardarMapeos = guardarMapeos;
        _guardarPerfiles = guardarPerfiles;
        DataContext = modelo;
        TextoModelo.Text = $"Modelo: {titulo}";
        CrearIndicadorPasos();
        modelo.PropertyChanged += Modelo_PropertyChanged;
        CollectionViewSource.GetDefaultView(modelo.FilasFavoritos).Filter = o => o is FilaMapeo f && modelo.MapeoVisible(f);
        CollectionViewSource.GetDefaultView(modelo.FilasGdl).Filter = o => o is FilaMapeo f && modelo.MapeoVisible(f);
        MostrarPaso();
        Loaded += (_, _) => Perfil.Focus();
    }

    private void CrearIndicadorPasos()
    {
        for (var i = 1; i <= AsistenteModelo.TotalPasos; i++)
        {
            var paso = i;
            var boton = new Button
            {
                Content = $"{i}. {AsistenteModelo.TitulosPasos[i - 1]}",
                Style = (Style)FindResource("BotonPaso"),
                Tag = i,
            };
            AutomationPropertiesHelper.Nombre(boton, $"Ir al paso {i}: {AsistenteModelo.TitulosPasos[i - 1]}");
            boton.Click += (_, _) => { GuardarSiHaceFalta(); _modelo.IrA(paso); };
            Pasos.Children.Add(boton);
        }
    }

    private void Modelo_PropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(AsistenteModelo.Paso) or nameof(AsistenteModelo.Exportando) or nameof(AsistenteModelo.Terminado))
            MostrarPaso();
        if (e.PropertyName is nameof(AsistenteModelo.FiltroMapeos) or nameof(AsistenteModelo.SoloSinMapear))
            RefiltrarMapeos();
        if (e.PropertyName is nameof(AsistenteModelo.Carpeta))
            TextoPaquete.Text = "El paquete será: " + _modelo.RutaPaquete(_titulo);
    }

    private void MostrarPaso()
    {
        var paneles = new FrameworkElement[] { Paso1, Paso2, Paso3, Paso4 };
        for (var i = 0; i < paneles.Length; i++)
            paneles[i].Visibility = _modelo.Paso == i + 1 ? Visibility.Visible : Visibility.Collapsed;

        foreach (Button b in Pasos.Children)
        {
            var actual = (int)b.Tag == _modelo.Paso;
            b.BorderBrush = actual ? (System.Windows.Media.Brush)FindResource("Primario") : System.Windows.Media.Brushes.Transparent;
            b.Foreground = (System.Windows.Media.Brush)FindResource(actual ? "Primario" : "TextoSuave");
            b.FontWeight = actual ? FontWeights.SemiBold : FontWeights.Normal;
            b.IsEnabled = !_modelo.Exportando && !_modelo.Terminado;
        }

        TextoPaquete.Text = "El paquete será: " + _modelo.RutaPaquete(_titulo);
        if (_modelo.Terminado)
        {
            BotonSiguiente.Content = "_Cerrar";
            BotonCerrar.Visibility = Visibility.Collapsed;
        }
        else if (_modelo.Exportando)
        {
            BotonSiguiente.Content = "_Cancelar exportación";
            BotonCerrar.IsEnabled = false;
        }
        else
        {
            BotonSiguiente.Content = _modelo.EsUltimoPaso ? "_Exportar" : "_Siguiente";
            BotonCerrar.IsEnabled = true;
        }
        AutomationPropertiesHelper.Nombre(BotonSiguiente, ((string)BotonSiguiente.Content).Replace("_", ""));
    }

    // --- Botones de abajo -------------------------------------------------------------------

    private void Siguiente_Click(object sender, RoutedEventArgs e)
    {
        if (_modelo.Terminado)
        {
            DialogResult = true;
            return;
        }
        if (_modelo.Exportando)
        {
            _modelo.PedirCancelacion();
            return;
        }
        GuardarSiHaceFalta();
        if (_modelo.Paso == 3 && !CarpetaValida()) return;
        if (_modelo.EsUltimoPaso)
        {
            Exportar();
            return;
        }
        _modelo.Siguiente();
    }

    private void Atras_Click(object sender, RoutedEventArgs e)
    {
        GuardarSiHaceFalta();
        _modelo.Atras();
    }

    private void Cerrar_Click(object sender, RoutedEventArgs e)
    {
        if (_modelo.Exportando) return;
        GuardarSiHaceFalta();
        DialogResult = false;
    }

    protected override void OnClosing(CancelEventArgs e)
    {
        // Durante la exportación la ventana no se cierra: primero hay que cancelar.
        if (_modelo.Exportando)
        {
            _modelo.PedirCancelacion();
            e.Cancel = true;
        }
        base.OnClosing(e);
    }

    /// <summary>Al salir del paso 2, lo escrito en las tablas se guarda en config/.</summary>
    private void GuardarSiHaceFalta()
    {
        if (_modelo.Paso != 2) return;
        TablaFavoritos.CommitEdit(DataGridEditingUnit.Row, true);
        TablaGdl.CommitEdit(DataGridEditingUnit.Row, true);
        try
        {
            _guardarMapeos(_modelo.GuardarFilasEnMapeos());
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, $"No se pudieron guardar los mapeos:\n{ex.Message}", "Exportar a Archicad",
                MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private bool CarpetaValida()
    {
        try
        {
            if (string.IsNullOrWhiteSpace(_modelo.Carpeta) || !Path.IsPathFullyQualified(_modelo.Carpeta))
                throw new ArgumentException("Escribe una ruta completa, por ejemplo C:\\Users\\tú\\Documents\\BIM Bridge.");
            return true;
        }
        catch (ArgumentException ex)
        {
            MessageBox.Show(this, ex.Message, "Carpeta de salida", MessageBoxButton.OK, MessageBoxImage.Warning);
            Carpeta.Focus();
            return false;
        }
    }

    // --- Paso 1 · perfiles de la oficina --------------------------------------------------------

    private void GuardarPerfiles(PerfilesOficina perfiles, string titulo)
    {
        try
        {
            _guardarPerfiles(perfiles);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, $"No se pudieron guardar los perfiles:\n{ex.Message}", titulo, MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private void GuardarPerfil_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            GuardarPerfiles(_modelo.GuardarPerfil(NombrePerfil.Text), "Guardar perfil");
            NombrePerfil.Text = "";
            Perfil.Focus();
        }
        catch (ArgumentException ex)
        {
            MessageBox.Show(this, ex.Message, "Guardar perfil", MessageBoxButton.OK, MessageBoxImage.Warning);
            NombrePerfil.Focus();
        }
    }

    private void BorrarPerfil_Click(object sender, RoutedEventArgs e)
    {
        var nombre = _modelo.Perfil;
        if (MessageBox.Show(this, $"¿Borrar el perfil «{nombre}» de este equipo?", "Borrar perfil", MessageBoxButton.YesNo,
                MessageBoxImage.Question) != MessageBoxResult.Yes) return;
        GuardarPerfiles(_modelo.BorrarPerfil(), "Borrar perfil");
    }

    private void ImportarPerfiles_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.OpenFileDialog { Filter = "Perfiles de BIM Bridge (*.json)|*.json", Title = "Importar perfiles" };
        if (dialogo.ShowDialog(this) != true) return;
        try
        {
            var n = _modelo.ImportarPerfiles(File.ReadAllText(dialogo.FileName));
            GuardarPerfiles(_modelo.PerfilesDeLaOficina, "Importar perfiles");
            MessageBox.Show(this, $"Importados {n} perfiles. Elígelos en la lista «Perfil».", "Importar perfiles",
                MessageBoxButton.OK, MessageBoxImage.Information);
        }
        catch (Exception ex) when (ex is IOException or FormatException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, ex.Message, "Importar perfiles", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private void ExportarPerfiles_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.SaveFileDialog
        {
            Filter = "Perfiles de BIM Bridge (*.json)|*.json", FileName = "perfiles_bimbridge.json", Title = "Exportar perfiles",
        };
        if (dialogo.ShowDialog(this) != true) return;
        try
        {
            File.WriteAllText(dialogo.FileName, _modelo.PerfilesDeLaOficina.Exportar());
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, ex.Message, "Exportar perfiles", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    // --- Paso 2 -------------------------------------------------------------------------------

    private void RefiltrarMapeos()
    {
        TablaFavoritos.CommitEdit(DataGridEditingUnit.Row, true);
        TablaGdl.CommitEdit(DataGridEditingUnit.Row, true);
        CollectionViewSource.GetDefaultView(_modelo.FilasFavoritos).Refresh();
        CollectionViewSource.GetDefaultView(_modelo.FilasGdl).Refresh();
    }

    private void QuitarFiltro_Click(object sender, RoutedEventArgs e)
    {
        _modelo.FiltroMapeos = "";
        _modelo.SoloSinMapear = false;
        FiltroMapeos.Focus();
    }

    private void UsarSugerencia_Click(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is FilaMapeo fila) fila.UsarSugerencia();
    }

    private void UsarSugerencias_Click(object sender, RoutedEventArgs e)
    {
        _modelo.UsarTodasLasSugerencias();
        RefiltrarMapeos();
    }

    private void ImportarMapeos_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.OpenFileDialog { Filter = "Mapeos de BIM Bridge (*.json)|*.json", Title = "Importar mapeos" };
        if (dialogo.ShowDialog(this) != true) return;
        try
        {
            var n = _modelo.ImportarMapeos(File.ReadAllText(dialogo.FileName));
            _guardarMapeos(_modelo.GuardarFilasEnMapeos());
            MessageBox.Show(this, $"Importadas {n} reglas de mapeo.", "Importar mapeos", MessageBoxButton.OK, MessageBoxImage.Information);
        }
        catch (Exception ex) when (ex is IOException or FormatException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, ex.Message, "Importar mapeos", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private void ExportarMapeos_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.SaveFileDialog
        {
            Filter = "Mapeos de BIM Bridge (*.json)|*.json", FileName = "mapeos_bimbridge.json", Title = "Exportar mapeos",
        };
        if (dialogo.ShowDialog(this) != true) return;
        try
        {
            File.WriteAllText(dialogo.FileName, _modelo.GuardarFilasEnMapeos().Exportar());
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            MessageBox.Show(this, ex.Message, "Exportar mapeos", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    // --- Paso 3 -------------------------------------------------------------------------------

    private void ElegirCarpeta_Click(object sender, RoutedEventArgs e)
    {
        var dialogo = new Microsoft.Win32.OpenFolderDialog { Title = "Carpeta de salida", InitialDirectory = _modelo.Carpeta };
        if (dialogo.ShowDialog(this) == true) _modelo.Carpeta = dialogo.FolderName;
    }

    // --- Paso 4 · exportación con progreso ---------------------------------------------------

    private void Exportar()
    {
        var eleccion = _modelo.EmpezarExportacion(_etapas);
        CajaFinal.Visibility = Visibility.Collapsed;
        ResultadoExportacion resultado;
        try
        {
            resultado = _exportar(eleccion, this);
        }
        catch (OperationCanceledException)
        {
            resultado = new ResultadoExportacion(false, "Exportación cancelada: no se ha escrito ningún paquete nuevo.", null);
        }
        foreach (var fila in _modelo.Progreso.Where(f => f.Porcentaje < 100))
            fila.Estado = resultado.Ok ? fila.Estado : "No hecho";
        _carpetaPaquete = resultado.Carpeta;
        _modelo.TerminarExportacion(resultado.Mensaje, resultado.Ok);

        CajaFinal.Visibility = Visibility.Visible;
        CajaFinal.Background = (System.Windows.Media.Brush)FindResource(resultado.Ok ? "ExitoFondo" : "AmbarFondo");
        TextoFinal.Foreground = (System.Windows.Media.Brush)FindResource(resultado.Ok ? "ExitoTexto" : "AmbarTexto");
        TextoFinal.Text = (resultado.Ok ? "✓ " : "⚠ ") + resultado.Mensaje;
        BotonAbrirCarpeta.Visibility = _carpetaPaquete is null ? Visibility.Collapsed : Visibility.Visible;
        (resultado.Ok ? BotonSiguiente : BotonAtras).Focus();
    }

    private readonly Stopwatch _ultimoRespiro = new();

    public void Avanzar(int etapa, double porcentaje, string estado)
    {
        var fila = _modelo.Progreso[etapa];
        fila.Porcentaje = porcentaje;
        fila.Estado = estado;
        // La API de Revit solo funciona en este hilo: se deja respirar a la ventana entre lotes
        // para que pinte el progreso y atienda el botón Cancelar. Como mucho diez veces por segundo (y al acabar cada
        // etapa): en un modelo de miles de elementos, pintar cada aviso cuesta más que leerlo.
        if (!_ultimoRespiro.IsRunning || _ultimoRespiro.ElapsedMilliseconds >= 100 || porcentaje >= 100)
        {
            Dispatcher.Invoke(DispatcherPriority.Background, new Action(() => { }));
            _ultimoRespiro.Restart();
        }
        if (_modelo.CancelacionPedida) throw new OperationCanceledException();
    }

    private void AbrirCarpeta_Click(object sender, RoutedEventArgs e)
    {
        if (_carpetaPaquete is not null && Directory.Exists(_carpetaPaquete))
            Process.Start(new ProcessStartInfo("explorer.exe", $"\"{_carpetaPaquete}\"") { UseShellExecute = true });
    }
}

/// <summary>Enlaza los botones de origen (RadioButton) con el enum.</summary>
public sealed class OrigenABool : IValueConverter
{
    public object Convert(object value, Type targetType, object parameter, CultureInfo culture) =>
        value?.ToString() == parameter?.ToString();

    public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture) =>
        value is true && Enum.TryParse<OrigenCoordenadas>(parameter?.ToString(), out var origen) ? origen : Binding.DoNothing;
}

internal static class AutomationPropertiesHelper
{
    public static void Nombre(DependencyObject control, string nombre) =>
        System.Windows.Automation.AutomationProperties.SetName(control, nombre);
}
