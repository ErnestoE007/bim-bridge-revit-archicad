using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using BimBridge.Core.Interfaz;

namespace BimBridge.Revit.Interfaz;

/// <summary>Ventana «Armar columnas»: tabla editable sobre <see cref="ArmadoModelo"/>. Devuelve true si se pulsa Armar.</summary>
public partial class VentanaArmado : Window
{
    private readonly ArmadoModelo _modelo;

    public VentanaArmado(ArmadoModelo modelo, string titulo)
    {
        // Sin esto WPF lee y escribe los decimales con punto aunque Windows use coma.
        Language = XmlLanguage.GetLanguage(CultureInfo.CurrentCulture.IetfLanguageTag);
        InitializeComponent();
        _modelo = modelo;
        DataContext = modelo;
        TextoModelo.Text = $"Modelo: {titulo}. Cada fila son columnas iguales; las ya armadas salen con los valores que tienen.";
    }

    private void Proponer_Click(object sender, RoutedEventArgs e)
    {
        Tabla.CancelEdit(DataGridEditingUnit.Row);
        if (ElegidoValido()) _modelo.Proponer();
    }

    private void Marcar_Click(object sender, RoutedEventArgs e)
    {
        Tabla.CommitEdit(DataGridEditingUnit.Row, true);
        _modelo.MarcarTodas();
    }

    /// <summary>Al escoger de la lista se aplica ya, sin esperar a salir del cuadro (el texto llega después del evento).</summary>
    private void Elegido(object sender, SelectionChangedEventArgs e)
    {
        if (IsLoaded && sender is ComboBox c && e.AddedItems.Count > 0)
            Dispatcher.BeginInvoke(() => c.GetBindingExpression(ComboBox.TextProperty)?.UpdateSource());
    }

    /// <summary>Pasa al modelo lo que se esté escribiendo arriba y avisa si algo no es un número válido.</summary>
    private bool ElegidoValido()
    {
        foreach (var c in new[] { EligeVarilla, EligeEstribo, EligeExtremos, EligeCentro, EligeLargo })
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

    private void Armar_Click(object sender, RoutedEventArgs e)
    {
        // Lo que se esté escribiendo cuenta; si no es un número válido, la tabla lo marca y no se arma.
        if (ElegidoValido() && Tabla.CommitEdit(DataGridEditingUnit.Row, true)) DialogResult = true;
    }
}
