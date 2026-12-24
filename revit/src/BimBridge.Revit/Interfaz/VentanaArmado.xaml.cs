using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Markup;
using System.Windows.Media;
using BimBridge.Core;
using BimBridge.Core.Interfaz;

namespace BimBridge.Revit.Interfaz;

/// <summary>
/// Ventana «Armar acero»: una pestaña por clase de elemento sobre <see cref="ArmadoModelo"/>, con las listas de arriba y
/// una tabla cuyas columnas son los campos de esa clase. Devuelve true si se pulsa Armar.
/// </summary>
public partial class VentanaArmado : Window
{
    private readonly ArmadoModelo _modelo;
    private DataGrid? _tabla;

    public VentanaArmado(ArmadoModelo modelo, string titulo)
    {
        // Sin esto WPF lee y escribe los decimales con punto aunque Windows use coma.
        Language = XmlLanguage.GetLanguage(CultureInfo.CurrentCulture.IetfLanguageTag);
        InitializeComponent();
        _modelo = modelo;
        DataContext = modelo;
        TextoModelo.Text = $"Modelo: {titulo}. Cada fila son elementos iguales; los ya armados salen con los valores que tienen.";
    }

    private GrupoArmado? Grupo => Pestanas.SelectedItem as GrupoArmado;

    // --- tabla ---------------------------------------------------------------------------------------

    private void Tabla_Carga(object sender, RoutedEventArgs e) => Columnas((DataGrid)sender);
    private void Tabla_Cambia(object sender, DependencyPropertyChangedEventArgs e) => Columnas((DataGrid)sender);

    /// <summary>Las pestañas comparten la tabla: al pasar de una a otra se ponen las columnas de su clase.</summary>
    private void Columnas(DataGrid tabla)
    {
        _tabla = tabla;
        if (tabla.DataContext is not GrupoArmado g || ReferenceEquals(tabla.Tag, g)) return;
        tabla.Tag = g;
        tabla.Columns.Clear();
        // Plantillas en vez de columnas de casilla y de lista: así basta un clic.
        var casilla = new FrameworkElementFactory(typeof(CheckBox));
        casilla.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Center);
        casilla.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
        casilla.SetValue(System.Windows.Automation.AutomationProperties.NameProperty, "Armar");
        casilla.SetBinding(System.Windows.Controls.Primitives.ToggleButton.IsCheckedProperty, new Binding(nameof(FilaArmado.Marcada)) { UpdateSourceTrigger = UpdateSourceTrigger.PropertyChanged });
        tabla.Columns.Add(new DataGridTemplateColumn { Header = "Armar", CellTemplate = new DataTemplate { VisualTree = casilla } });
        tabla.Columns.Add(Lectura("Tipo", nameof(FilaArmado.Tipo), 170));
        tabla.Columns.Add(Lectura("Medidas", nameof(FilaArmado.Medidas), 150));
        tabla.Columns.Add(Lectura("Cantidad", nameof(FilaArmado.Cantidad), 0));
        tabla.Columns.Add(Lectura("Revisión", nameof(FilaArmado.Estado), 300));
        tabla.Columns.Add(Lectura("Resultado", nameof(FilaArmado.Resumen), 140));
        tabla.Columns.Add(Lectura("Peso (kg)", nameof(FilaArmado.TextoPeso), 0));
        foreach (var c in g.Clase.Campos) tabla.Columns.Add(c.Clase == ClaseCampo.Diametro ? Lista(g, c) : Escritura(c));
    }

    private static TextBlock Cabecera(Campo c) => new() { Text = c.Titulo, TextWrapping = TextWrapping.Wrap, MaxWidth = 96, ToolTip = c.Ayuda.Length > 0 ? c.Ayuda : null };

    private static DataGridTextColumn Lectura(string titulo, string dato, double ancho)
    {
        var columna = new DataGridTextColumn { Header = titulo, IsReadOnly = true, Binding = new Binding(dato) { Mode = BindingMode.OneWay } };
        if (ancho <= 0) return columna;
        columna.Width = ancho;
        columna.ElementStyle = new Style(typeof(TextBlock)) { Setters = { new Setter(TextBlock.TextWrappingProperty, TextWrapping.Wrap) } };
        return columna;
    }

    private static DataGridTextColumn Escritura(Campo c) =>
        new() { Header = Cabecera(c), MinWidth = 60, Binding = new Binding($"[{c.Clave}]") { ValidatesOnExceptions = true, UpdateSourceTrigger = UpdateSourceTrigger.LostFocus } };

    private static DataGridTemplateColumn Lista(GrupoArmado g, Campo c)
    {
        var opciones = g.DiametrosParaElegir.Select(c.Escribir).ToList();
        if (c.Cero) opciones.Insert(0, "0");
        var lista = new FrameworkElementFactory(typeof(ComboBox));
        lista.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
        lista.SetValue(System.Windows.Automation.AutomationProperties.NameProperty, c.Titulo);
        lista.SetValue(ItemsControl.ItemsSourceProperty, opciones);
        lista.SetBinding(System.Windows.Controls.Primitives.Selector.SelectedItemProperty, new Binding($"[{c.Clave}]") { UpdateSourceTrigger = UpdateSourceTrigger.PropertyChanged });
        return new() { Header = Cabecera(c), MinWidth = 70, CellTemplate = new DataTemplate { VisualTree = lista } };
    }

    // --- botones -------------------------------------------------------------------------------------

    private void Proponer_Click(object sender, RoutedEventArgs e)
    {
        _tabla?.CancelEdit(DataGridEditingUnit.Row);
        if (ElegidoValido()) Grupo?.Proponer();
    }

    private void Marcar_Click(object sender, RoutedEventArgs e)
    {
        _tabla?.CommitEdit(DataGridEditingUnit.Row, true);
        Grupo?.MarcarTodas();
    }

    /// <summary>Al escoger de la lista se aplica ya, sin esperar a salir del cuadro (el texto llega después del evento).</summary>
    private void Elegido(object sender, SelectionChangedEventArgs e)
    {
        if (IsLoaded && sender is ComboBox { IsLoaded: true } c && e.AddedItems.Count > 0)
            Dispatcher.BeginInvoke(() => c.GetBindingExpression(ComboBox.TextProperty)?.UpdateSource());
    }

    /// <summary>Pasa al modelo lo que se esté escribiendo arriba y avisa si algo no es un número válido.</summary>
    private bool ElegidoValido()
    {
        foreach (var c in Listas(Pestanas))
        {
            c.GetBindingExpression(ComboBox.TextProperty)?.UpdateSource();
            if (!Validation.GetHasError(c)) continue;
            c.Focus();
            var error = Validation.GetErrors(c)[0];
            MessageBox.Show(this, error.Exception?.InnerException?.Message ?? error.Exception?.Message ?? "Ese valor no es válido.", Title);
            return false;
        }
        return true;
    }

    private static IEnumerable<ComboBox> Listas(DependencyObject padre)
    {
        for (var i = 0; i < VisualTreeHelper.GetChildrenCount(padre); i++)
        {
            var h = VisualTreeHelper.GetChild(padre, i);
            if (h is ComboBox { DataContext: CampoElegible } c) yield return c;
            else foreach (var n in Listas(h)) yield return n;
        }
    }

    private void Armar_Click(object sender, RoutedEventArgs e)
    {
        // Lo que se esté escribiendo cuenta; si no es un número válido, la tabla lo marca y no se arma.
        if (!ElegidoValido() || _tabla?.CommitEdit(DataGridEditingUnit.Row, true) == false) return;
        if (_modelo.Reemplazos > 0 && MessageBox.Show(this,
            $"{_modelo.Reemplazos} de los elementos marcados ya tienen acero que no puso BIM Bridge. Se borrará y se pondrá el de esta ventana. ¿Seguir?",
            Title, MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) != MessageBoxResult.Yes) return;
        DialogResult = true;
    }
}
