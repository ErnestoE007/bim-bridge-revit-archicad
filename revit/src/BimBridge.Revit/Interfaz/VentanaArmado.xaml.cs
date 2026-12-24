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
        TextoModelo.Text = $"Modelo: {titulo}. Cambia lo que quieras en la tabla antes de armar; cada fila son columnas iguales.";
    }

    private void Proponer_Click(object sender, RoutedEventArgs e)
    {
        Tabla.CancelEdit(DataGridEditingUnit.Row);
        _modelo.Proponer();
    }

    private void Armar_Click(object sender, RoutedEventArgs e)
    {
        // Lo que se esté escribiendo cuenta; si no es un número válido, la tabla lo marca y no se arma.
        if (Tabla.CommitEdit(DataGridEditingUnit.Row, true)) DialogResult = true;
    }
}
