using BimBridge.Core;
using BimBridge.Core.Interfaz;
using Xunit;

namespace BimBridge.Core.Tests;

public class VariosTests
{
    private static VariosModelo Nuevo(PreferenciasVarios? prefs = null, Func<string, FichaRevit>? ficha = null, PerfilesOficina? perfiles = null) =>
        new(ficha ?? (_ => new FichaRevit("2026")), perfiles ?? new PerfilesOficina(), prefs ?? new PreferenciasVarios(), "/salida");

    private static ResultadoArchivo Bien(TrabajoArchivo t) => new(true, "Paquete exportado: 3 plantas.", t.Paquete);

    [Theory]
    [InlineData(@"C:\Obras\Casa.rvt", true)]
    [InlineData(@"C:\Obras\Casa.RVT", true)]
    [InlineData(@"C:\Obras\Casa.0003.rvt", false)]
    [InlineData(@"C:\Obras\Casa_backup\Casa.rvt", false)]
    [InlineData(@"C:\Obras\Casa.rfa", false)]
    [InlineData(@"C:\Obras\Torre 2026.rvt", true)]
    public void Solo_entran_proyectos_y_no_copias_de_seguridad(string ruta, bool vale) => Assert.Equal(vale, ListaArchivos.EsProyecto(ruta));

    [Fact]
    public void Buscar_recorre_subcarpetas_y_salta_las_copias()
    {
        var raiz = Directory.CreateTempSubdirectory("bb_backup").FullName;
        try
        {
            Directory.CreateDirectory(Path.Combine(raiz, "sub"));
            Directory.CreateDirectory(Path.Combine(raiz, "A_backup"));
            foreach (var r in new[] { "A.rvt", "A.0001.rvt", "sub/B.RVT", "A_backup/A.rvt", "nota.txt" }) File.WriteAllText(Path.Combine(raiz, r), "");
            Assert.Equal(["A.rvt", "B.RVT"], ListaArchivos.Buscar(raiz).Select(ListaArchivos.Archivo));
        }
        finally
        {
            Directory.Delete(raiz, true);
        }
    }

    [Fact]
    public void Dos_archivos_con_el_mismo_nombre_no_comparten_paquete()
    {
        string[] rutas = [@"C:\Norte\Casa.rvt", @"C:\Sur\casa.rvt", @"D:\Sur\Casa.rvt", @"C:\Norte\Torre.rvt"];
        var t = ListaArchivos.Titulos(rutas);
        Assert.Equal("Torre", t[rutas[3]]);
        Assert.Equal("Casa (Norte)", t[rutas[0]]);
        Assert.Equal(4, t.Values.Distinct(StringComparer.OrdinalIgnoreCase).Count());
        Assert.Equal(t, ListaArchivos.Titulos(rutas.Reverse()));
    }

    [Fact]
    public void Cinco_archivos_con_uno_danado_exportan_los_otros_cuatro()
    {
        var m = Nuevo();
        Assert.Equal(5, m.Anadir(Enumerable.Range(1, 5).Select(i => $@"C:\Obras\Casa {i}.rvt")));
        var informes = new List<string>();
        m.Exportar((t, _) => t.Titulo == "Casa 3" ? throw new InvalidDataException("El archivo está dañado.") : Bien(t), informes.Add);

        Assert.Equal(4, m.Archivos.Count(a => a.Bien));
        Assert.Equal(EstadoArchivo.Fallo, m.Archivos[2].Estado);
        Assert.Contains("dañado", m.Archivos[2].Detalle);
        Assert.False(m.TodoBien);
        Assert.Equal("4 de 5 archivos exportados. 1 no se pudo exportar.", m.Resumen);
        // Informe tras cada archivo y al final.
        Assert.Equal(6, informes.Count);
        Assert.Contains("SIN TERMINAR", informes[0]);
        Assert.Contains("5. Casa 5.rvt · En espera", informes[0]);
        Assert.DoesNotContain("SIN TERMINAR", informes[^1]);
        Assert.Contains("3. Casa 3.rvt · NO EXPORTADO", informes[^1]);
    }

    [Fact]
    public void El_tiempo_se_reparte_por_etapas()
    {
        var f = new FilaArchivo { Ruta = @"C:\a.rvt", Ficha = new FichaRevit("2026") };
        f.EntrarEnEtapa("Muros");
        Thread.Sleep(30);
        f.EntrarEnEtapa("Losas");
        f.EntrarEnEtapa("Muros");
        Thread.Sleep(30);
        f.EntrarEnEtapa(null);
        Assert.Equal(["Muros", "Losas"], f.Tiempos.Select(t => t.Etapa));
        Assert.True(f.Tiempos[0].Tiempo.TotalMilliseconds >= 55);
    }

    [Fact]
    public void Volver_a_exportar_repite_solo_los_que_fallaron()
    {
        var m = Nuevo();
        m.Anadir([@"C:\A.rvt", @"C:\B.rvt"]);
        m.Exportar((t, _) => t.Titulo == "A" ? Bien(t) : new ResultadoArchivo(false, "Sin permiso", null), _ => { });
        Assert.Equal([false, true], m.Archivos.Select(a => a.Incluido));
        var hechos = new List<string>();
        m.Exportar((t, _) => { hechos.Add(t.Titulo); return Bien(t); }, _ => { });
        Assert.Equal(["B"], hechos);
        Assert.True(m.TodoBien);
        Assert.False(m.PuedeExportar);
        Assert.True(m.Archivos[0].HayPaquete);
    }

    [Fact]
    public void Cancelar_conserva_lo_hecho_y_no_empieza_los_demas()
    {
        var m = Nuevo();
        m.Anadir([@"C:\A.rvt", @"C:\B.rvt", @"C:\C.rvt"]);
        m.Exportar((t, _) =>
        {
            if (t.Titulo == "B")
            {
                m.PedirCancelacion();
                throw new OperationCanceledException();
            }
            return Bien(t);
        }, _ => { });
        Assert.Equal([EstadoArchivo.Exportado, EstadoArchivo.Cancelado, EstadoArchivo.Cancelado], m.Archivos.Select(a => a.Estado));
        Assert.Equal("1 de 3 archivos exportados. 2 cancelados.", m.Resumen);
        Assert.False(m.Exportando);
    }

    [Fact]
    public void Un_archivo_de_un_Revit_posterior_no_se_intenta_abrir()
    {
        var m = Nuevo(ficha: r => r.Contains("Nuevo") ? new FichaRevit("2027", Impedimento: "Guardado con Revit 2027") : new FichaRevit("2024"));
        m.Anadir([@"C:\Nuevo.rvt", @"C:\Viejo.rvt"]);
        var abiertos = new List<string>();
        m.Exportar((t, _) => { abiertos.Add(t.Titulo); return Bien(t); }, _ => { });
        Assert.Equal(["Viejo"], abiertos);
        Assert.Contains("2027", m.Archivos[0].Detalle);
    }

    [Fact]
    public void Que_no_se_pueda_escribir_el_informe_no_para_la_lista()
    {
        var m = Nuevo();
        m.Anadir([@"C:\A.rvt", @"C:\B.rvt"]);
        m.Exportar((t, _) => Bien(t), _ => throw new IOException("disco lleno"));
        Assert.True(m.TodoBien);
        Assert.Contains("disco lleno", m.Resumen);
    }

    [Fact]
    public void El_perfil_marca_y_las_casillas_se_pueden_cambiar()
    {
        var perfiles = new PerfilesOficina();
        perfiles.Poner(new PerfilGuardado { Nombre = "Obra gris", Marcadas = ["OST_Walls"], Origen = OrigenCoordenadas.SurveyPoint, PorIfc = true });
        var m = Nuevo(perfiles: perfiles);
        Assert.Contains("OST_Walls", m.Eleccion().Categorias);
        Assert.DoesNotContain("VISTAS", m.Eleccion().Categorias);
        m.Perfil = "Obra gris";
        Assert.Equal(["DATOS", "OST_Walls"], m.Eleccion().Categorias.Order());
        Assert.Equal(OrigenCoordenadas.SurveyPoint, m.Eleccion().Origen);
        Assert.True(m.Eleccion().PorIfc);
        m.Grupos[0].Casillas.Single(c => c.Categoria.Clave == "OST_Doors").Marcada = true;
        Assert.Contains("OST_Doors", m.Eleccion().Categorias);
        Assert.False(m.Eleccion().AbrirEnArchicad);
    }

    [Fact]
    public void La_lista_y_las_opciones_se_recuerdan()
    {
        var carpeta = Directory.CreateTempSubdirectory().FullName;
        try
        {
            var rvt = Path.Combine(carpeta, "Casa.rvt");
            File.WriteAllText(rvt, "");
            var m = Nuevo();
            m.Anadir([rvt, Path.Combine(carpeta, "borrado.rvt")]);
            m.Perfil = "Todo";
            m.Grupos[0].Casillas[0].Marcada = false;
            m.Carpeta = "/otra";
            var ruta = Path.Combine(carpeta, "x", "varios.json");
            m.PreferenciasActuales().Guardar(ruta);
            var (p, problema) = PreferenciasVarios.Cargar(ruta);
            Assert.Null(problema);
            var otra = Nuevo(p);
            // El que ya no existe no vuelve a la lista.
            Assert.Equal([rvt], otra.Archivos.Select(a => a.Ruta));
            Assert.Equal("Todo", otra.Perfil);
            Assert.False(otra.Grupos[0].Casillas[0].Marcada);
            Assert.Equal("/otra", otra.Carpeta);
            File.WriteAllText(ruta, "{");
            Assert.NotNull(PreferenciasVarios.Cargar(ruta).Problema);
        }
        finally
        {
            Directory.Delete(carpeta, true);
        }
    }

    [Fact]
    public void No_se_repite_un_archivo_en_la_lista()
    {
        var m = Nuevo();
        m.Anadir([@"C:\A.rvt"]);
        Assert.Equal(0, m.Anadir([@"c:\a.RVT", @"C:\A.0001.rvt"]));
        Assert.Single(m.Archivos);
        m.Quitar(m.Archivos);
        Assert.False(m.PuedeExportar);
    }
}
