using System.ComponentModel;
using System.Runtime.CompilerServices;

namespace BimBridge.Core.Interfaz;

/// <summary>Base mínima para enlazar propiedades a la interfaz.</summary>
public abstract class Observable : INotifyPropertyChanged
{
    public event PropertyChangedEventHandler? PropertyChanged;

    protected bool Poner<T>(ref T campo, T valor, [CallerMemberName] string? nombre = null)
    {
        if (EqualityComparer<T>.Default.Equals(campo, valor)) return false;
        campo = valor;
        Avisar(nombre);
        return true;
    }

    protected void Avisar([CallerMemberName] string? nombre = null) =>
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nombre));
}
