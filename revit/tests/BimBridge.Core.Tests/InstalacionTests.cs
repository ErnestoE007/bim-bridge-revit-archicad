using Xunit;
using BimBridge.Core.Interfaz;

namespace BimBridge.Core.Tests;

public sealed class InstalacionTests : IDisposable
{
    private readonly string _raiz = Directory.CreateTempSubdirectory("bimbridge").FullName;

    public void Dispose() => Directory.Delete(_raiz, true);

    private string Addin()
    {
        var carpeta = Path.Combine(_raiz, "revit", "2027");
        Directory.CreateDirectory(carpeta);
        return carpeta;
    }

    [Fact]
    public void En_desarrollo_usa_el_repositorio_y_el_python_de_windows()
    {
        var addin = Addin();
        File.WriteAllText(Path.Combine(addin, Instalacion.Archivo), _raiz);
        var i = Instalacion.Leer(addin);
        Assert.False(i.DelInstalador);
        Assert.Equal(Path.Combine(_raiz, "config"), i.CarpetaConfig);
        Assert.Equal(Path.Combine(_raiz, "archicad", "importar_desde_revit.py"), i.GuionImportacion);
        Assert.Equal(("py", "-3.11 "), (i.Python, i.ArgumentosPython));
    }

    [Fact]
    public void Con_el_instalador_usa_su_python_y_los_mapeos_del_usuario()
    {
        var addin = Addin();
        File.WriteAllText(Path.Combine(_raiz, Instalacion.Marca), "{}");
        var i = Instalacion.Leer(addin);
        Assert.True(i.DelInstalador);
        Assert.Equal(Path.Combine(_raiz, "python", "python.exe"), i.Python);
        Assert.Equal("", i.ArgumentosPython);
        Assert.Equal(Path.Combine(_raiz, "archicad", "importar_desde_revit.pyc"), i.GuionImportacion);
        Assert.Equal(Instalacion.ConfigUsuarioPorDefecto, i.CarpetaConfig);
    }

    [Fact]
    public void Prepara_los_mapeos_sin_pisar_los_del_usuario()
    {
        Directory.CreateDirectory(Path.Combine(_raiz, "config"));
        File.WriteAllText(Path.Combine(_raiz, "config", "layers.json"), "fábrica");
        File.WriteAllText(Path.Combine(_raiz, "config", "materials.json"), "fábrica");
        var suya = Path.Combine(_raiz, "usuario");
        Directory.CreateDirectory(suya);
        File.WriteAllText(Path.Combine(suya, "layers.json"), "mío");

        Assert.Null(new Instalacion(_raiz, true, suya).PrepararConfig());
        Assert.Equal("mío", File.ReadAllText(Path.Combine(suya, "layers.json")));
        Assert.Equal("fábrica", File.ReadAllText(Path.Combine(suya, "materials.json")));
    }

    [Fact]
    public void Sin_instalar_no_hay_carpetas()
    {
        var i = Instalacion.Leer(Addin());
        Assert.Null(i.CarpetaConfig);
        Assert.Null(i.GuionImportacion);
        Assert.Null(i.PrepararConfig());
    }
}
