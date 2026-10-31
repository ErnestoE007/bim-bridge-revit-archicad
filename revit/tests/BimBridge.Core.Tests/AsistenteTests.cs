using System.Text.Json.Nodes;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using Xunit;

namespace BimBridge.Core.Tests;

public class AsistenteTests
{
    private const string Favoritos = """
    {
      "schemaVersion": "4.0.0",
      "defaults": { "OST_Doors": "Puerta genérica" },
      "mappings": [
        { "category": "OST_Walls", "familyName": "Muro básico", "typeName": "Ladrillo 25", "favoriteName": "Muro ladrillo 25" }
      ]
    }
    """;

    private const string Gdl = """
    {
      "schemaVersion": "4.0.0",
      "mappings": [
        { "category": "OST_Furniture", "familyName": "Mesa rectangular", "libraryPartName": "Mesa Rectangular 29",
          "parameterMap": { "Ancho": "A" } }
      ]
    }
    """;

    private static DatosAsistente Datos(Preferencias? prefs = null, bool conArchicad = true) => new()
    {
        TituloModelo = "Caso Patron",
        Conteos = new Dictionary<string, int>
        {
            ["OST_Walls"] = 12, ["OST_Doors"] = 4, ["OST_Furniture"] = 3, ["OST_Sheets"] = 2, ["OST_Schedules"] = 1,
        },
        Tipos =
        [
            new TipoEnUso("OST_Walls", "Muro básico", "Ladrillo 25", 8),
            new TipoEnUso("OST_Walls", "Muro básico", "Tabique 10", 4),
            new TipoEnUso("OST_Doors", "Puerta simple", "90 x 210", 4),
        ],
        Familias = [new FamiliaEnUso("OST_Furniture", "Mesa rectangular", 1), new FamiliaEnUso("OST_Furniture", "Silla", 2)],
        Avisos = [("OST_Walls", "\"Fachada vidrio\" es un muro cortina.")],
        Favoritos = conArchicad
            ? new Dictionary<string, IReadOnlyList<string>> { ["Wall"] = ["Tabique 10 cm", "Muro hormigón 30"], ["Door"] = ["Puerta 90x210"] }
            : null,
        ObjetosGdl = conArchicad ? ["Silla 29", "Mesa Rectangular 29"] : null,
        Mapeos = Mapeos.Desde(Favoritos, Gdl),
        Preferencias = prefs ?? new Preferencias(),
        CarpetaPorDefecto = "/docs/BIM Bridge",
        MotivoSinArchicad = conArchicad ? null : "Archicad no responde",
    };

    [Fact]
    public void Paso1_cuenta_por_grupo_y_el_perfil_marca_grupos()
    {
        var a = new AsistenteModelo(Datos());
        Assert.Equal("Paso 1 de 4", a.IndicadorPaso);
        Assert.Equal(["Modelo", "Vistas y planos", "Tablas", "Datos"], a.Grupos.Select(g => g.Nombre));
        var modelo = a.Grupos[0];
        Assert.Equal("12 muros", modelo.Filas[0].Texto);
        Assert.Contains("19 elementos", modelo.Resumen);

        // "Solo modelo": no marca planos ni tablas; Datos siempre.
        Assert.DoesNotContain("OST_Sheets", a.Marcadas);
        Assert.Contains("DATOS", a.Marcadas);
        a.Perfil = "Todo";
        Assert.Contains("OST_Sheets", a.Marcadas);
        Assert.Contains("OST_Schedules", a.Marcadas);
    }

    [Fact]
    public void Datos_no_se_puede_desmarcar()
    {
        var a = new AsistenteModelo(Datos());
        var datos = a.Filas.Single(f => f.Categoria.Clave == "DATOS");
        datos.Marcada = false;
        Assert.True(datos.Marcada);
    }

    [Fact]
    public void Paso2_marca_en_ambar_y_sugiere_el_favorito_mas_parecido()
    {
        var a = new AsistenteModelo(Datos());
        var ladrillo = a.FilasFavoritos.Single(f => f.Tipo == "Ladrillo 25");
        Assert.Equal(EstadoMapeo.Mapeado, ladrillo.Estado);
        Assert.Equal("Muro ladrillo 25", ladrillo.Destino);

        var tabique = a.FilasFavoritos.Single(f => f.Tipo == "Tabique 10");
        Assert.True(tabique.Falta);
        Assert.Equal("Tabique 10 cm", tabique.Sugerencia);

        var puerta = a.FilasFavoritos.Single(f => f.Tipo == "90 x 210");
        Assert.Equal(EstadoMapeo.PorDefecto, puerta.Estado);
        Assert.Equal("Puerta 90x210", puerta.Sugerencia);

        var silla = a.FilasGdl.Single(f => f.Familia == "Silla");
        Assert.Equal("Silla 29", silla.Sugerencia);
        Assert.Equal(2, a.Faltan);

        a.UsarTodasLasSugerencias();
        Assert.Equal(0, a.Faltan);
        Assert.Equal("Tabique 10 cm", tabique.Destino);
    }

    [Fact]
    public void Desmarcar_una_categoria_quita_sus_filas_de_mapeos()
    {
        var a = new AsistenteModelo(Datos());
        Assert.Contains(a.FilasGdl, f => f.Familia == "Silla");
        a.Filas.Single(f => f.Categoria.Clave == "OST_Furniture").Marcada = false;
        Assert.Empty(a.FilasGdl);
    }

    [Fact]
    public void Lo_escrito_se_guarda_en_los_archivos_de_config_sin_perder_lo_demas()
    {
        var a = new AsistenteModelo(Datos());
        a.FilasFavoritos.Single(f => f.Tipo == "Tabique 10").Destino = "Tabique 10 cm";
        a.FilasGdl.Single(f => f.Familia == "Mesa rectangular").Destino = "Mesa 140";

        var carpeta = Directory.CreateTempSubdirectory().FullName;
        a.GuardarFilasEnMapeos().Guardar(carpeta);

        var fav = JsonNode.Parse(File.ReadAllText(Path.Combine(carpeta, Mapeos.ArchivoFavoritos)))!;
        Assert.Equal("Puerta genérica", fav["defaults"]!["OST_Doors"]!.GetValue<string>());
        var reglas = fav["mappings"]!.AsArray();
        Assert.Contains(reglas, r => r!["typeName"]!.GetValue<string>() == "Tabique 10" && r["favoriteName"]!.GetValue<string>() == "Tabique 10 cm");

        var gdl = JsonNode.Parse(File.ReadAllText(Path.Combine(carpeta, Mapeos.ArchivoGdl)))!;
        var mesa = gdl["mappings"]!.AsArray().Single(r => r!["familyName"]!.GetValue<string>() == "Mesa rectangular")!;
        Assert.Equal("Mesa 140", mesa["libraryPartName"]!.GetValue<string>());
        Assert.Equal("A", mesa["parameterMap"]!["Ancho"]!.GetValue<string>());
    }

    [Fact]
    public void Exportar_e_importar_mapeos_entre_proyectos()
    {
        var origen = new AsistenteModelo(Datos());
        origen.FilasFavoritos.Single(f => f.Tipo == "Tabique 10").Destino = "Tabique 10 cm";
        var json = origen.GuardarFilasEnMapeos().Exportar();

        var otro = Datos() with { Mapeos = Mapeos.Vacio() };
        var destino = new AsistenteModelo(otro);
        Assert.True(destino.FilasFavoritos.Single(f => f.Tipo == "Tabique 10").Falta);
        Assert.True(destino.ImportarMapeos(json) >= 2);
        Assert.Equal("Tabique 10 cm", destino.FilasFavoritos.Single(f => f.Tipo == "Tabique 10").Destino);
        Assert.Throws<FormatException>(() => destino.ImportarMapeos("{\"otra\": 1}"));
    }

    [Fact]
    public void Paso4_resume_avisa_y_controla_la_exportacion()
    {
        var a = new AsistenteModelo(Datos());
        a.Siguiente(); a.Siguiente(); a.Siguiente();
        Assert.True(a.EsUltimoPaso);
        Assert.Contains(a.Resumen, l => l.Contains("12 muros"));
        // Path.Combine usa «\\» en Windows y «/» en Linux.
        Assert.Contains(a.Resumen, l => l.Contains(Path.Combine("/docs/BIM Bridge", "Caso Patron.bimbridge")));
        Assert.Contains(a.AvisosRevision, l => l.Contains("muro cortina"));
        Assert.Contains(a.AvisosRevision, l => l.Contains("sin mapeo"));

        var eleccion = a.EmpezarExportacion(["Proyecto y niveles", "Escribir paquete"]);
        Assert.False(a.PuedeAtras);
        Assert.Contains("OST_Walls", eleccion.Categorias);
        a.PedirCancelacion();
        Assert.True(a.CancelacionPedida);
        a.TerminarExportacion("Cancelado", ok: false);
        Assert.True(a.PuedeAtras);
    }

    [Fact]
    public void Sin_Archicad_no_hay_sugerencias_ni_apertura()
    {
        var a = new AsistenteModelo(Datos(conArchicad: false));
        Assert.All(a.FilasFavoritos, f => Assert.Null(f.Sugerencia));
        Assert.False(a.AbrirEnArchicad);
        a.AbrirEnArchicad = true;
        Assert.False(a.AbrirEnArchicad);
        Assert.Contains("no disponible", a.TextoAbrirEnArchicad);
    }

    [Fact]
    public void Las_preferencias_recuerdan_perfil_desmarcadas_y_origen()
    {
        var a = new AsistenteModelo(Datos());
        a.Perfil = "Todo";
        a.Filas.Single(f => f.Categoria.Clave == "OST_Schedules").Marcada = false;
        a.Origen = OrigenCoordenadas.SurveyPoint;
        var ruta = Path.Combine(Directory.CreateTempSubdirectory().FullName, "p.json");
        a.PreferenciasActuales().Guardar(ruta);

        var (prefs, problema) = Preferencias.Cargar(ruta);
        Assert.Null(problema);
        var b = new AsistenteModelo(Datos(prefs));
        Assert.Equal("Todo", b.Perfil);
        Assert.Contains("OST_Sheets", b.Marcadas);
        Assert.DoesNotContain("OST_Schedules", b.Marcadas);
        Assert.Equal(OrigenCoordenadas.SurveyPoint, b.Origen);

        File.WriteAllText(ruta, "{ roto");
        Assert.NotNull(Preferencias.Cargar(ruta).Problema);
    }

    [Theory]
    [InlineData("Tabique 10", "Tabique 10 cm")]
    [InlineData("Hormigón 30", "Muro hormigon 30")]
    public void Sugerencias_ignoran_acentos_y_mayusculas(string nombre, string esperado) =>
        Assert.Equal(esperado, Sugerencias.MasParecido(nombre, ["Tabique 10 cm", "Muro hormigon 30", "Losa 20"]));

    [Fact]
    public void Sin_parecido_no_se_sugiere_nada() =>
        Assert.Null(Sugerencias.MasParecido("Escalera caracol", ["Losa 20", "Tabique 10 cm"]));

    [Theory]
    [InlineData("Jardinera", "Bañera")]
    [InlineData("Silla - Madera (1)", "Sill")]
    public void Parecidos_falsos_no_se_sugieren(string nombre, string candidato) =>
        Assert.Null(Sugerencias.MasParecido(nombre, [candidato]));

    [Theory]
    [InlineData("Mesa - Rectangular", "Mesa")]
    [InlineData("Sofá", "Sofá")]
    public void Parecidos_buenos_si(string nombre, string candidato) =>
        Assert.Equal(candidato, Sugerencias.MasParecido(nombre, [candidato]));

    private static AsistenteModelo ConParametros() => new(Datos() with
    {
        Parametros =
        [
            new ParametroEnUso("OST_Walls", "Marca", 12), new ParametroEnUso("OST_Walls", "Longitud", 12),
            new ParametroEnUso("OST_Walls", "Marca de tipo", 12), new ParametroEnUso("OST_Doors", "Marca", 4),
            new ParametroEnUso("OST_Doors", "Anchura", 4), new ParametroEnUso("OST_Doors", "Coste", 4),
        ],
        CamposTablas = new Dictionary<string, IReadOnlyList<string>> { ["OST_Doors"] = ["Anchura"] },
        ListaBlanca = new ListaBlanca("Revit", true, ["Marca"],
            new Dictionary<string, IReadOnlyList<string>> { ["OST_Walls"] = ["Longitud", "Resistencia al fuego"] }),
    });

    [Fact]
    public void LaListaDeParametrosSaleMarcadaComoLaListaBlancaYLasTablas()
    {
        var a = ConParametros();
        var marcados = a.FilasParametros.Where(f => f.Marcada).Select(f => $"{f.Categoria}:{f.Nombre}").ToHashSet();
        Assert.Equal(new HashSet<string> { "OST_Walls:Marca", "OST_Walls:Longitud", "OST_Doors:Marca", "OST_Doors:Anchura" }, marcados);
        var anchura = a.FilasParametros.Single(f => f.Nombre == "Anchura");
        anchura.Marcada = false;
        Assert.True(anchura.Marcada);   // está en una tabla: va siempre
        Assert.Equal("4 parámetros marcados", a.ResumenParametros);
        a.FiltroParametros = "coste";
        Assert.Equal(["Coste"], a.ParametrosVisibles.Select(f => f.Nombre));
    }

    [Fact]
    public void LoQueSeMarcaYDesmarcaQuedaEnLaListaBlanca()
    {
        var a = ConParametros();
        a.FilasParametros.Single(f => f.Categoria == "OST_Doors" && f.Nombre == "Marca").Marcada = false;
        a.FilasParametros.Single(f => f.Nombre == "Coste").Marcada = true;
        var lista = a.ListaElegida();
        // «Marca» deja de ser común (se desmarcó en puertas) y queda solo en muros.
        Assert.Empty(lista.Comunes);
        Assert.Equal(["Resistencia al fuego", "Marca", "Longitud"], lista.PorCategoria["OST_Walls"].OrderBy(x => x == "Resistencia al fuego" ? 0 : 1).ThenBy(x => x == "Marca" ? 0 : 1));
        Assert.Contains("Coste", lista.PorCategoria["OST_Doors"]);
        Assert.Contains("Anchura", lista.PorCategoria["OST_Doors"]);
        Assert.DoesNotContain("Marca", lista.PorCategoria["OST_Doors"]);
        // Lo que este modelo no tiene en esa categoría se conserva.
        Assert.Contains("Resistencia al fuego", lista.PorCategoria["OST_Walls"]);
        var vuelta = ListaBlanca.Leer(lista.Texto());
        Assert.Equal(lista.PorCategoria["OST_Doors"], vuelta.PorCategoria["OST_Doors"]);
        Assert.NotNull(a.EmpezarExportacion(["x"]).Parametros);
    }

    [Fact]
    public void Un_perfil_de_la_oficina_se_guarda_se_comparte_y_se_borra()
    {
        var a = new AsistenteModelo(Datos());
        a.Perfil = "Todo";
        a.Filas.Single(f => f.Categoria.Clave == "OST_Furniture").Marcada = false;
        a.Origen = OrigenCoordenadas.SurveyPoint;
        a.PorIfc = true;
        var perfiles = a.GuardarPerfil("  Oficina sin muebles ");
        Assert.Equal("Oficina sin muebles", a.Perfil);
        Assert.True(a.EsPerfilPropio);
        Assert.Contains("Oficina sin muebles", a.NombresPerfiles);
        Assert.Throws<ArgumentException>(() => a.GuardarPerfil("todo"));
        Assert.Throws<ArgumentException>(() => a.GuardarPerfil(" "));

        // Otro equipo lo importa y, al elegirlo, marca lo mismo y pone sus opciones.
        var b = new AsistenteModelo(Datos());
        Assert.Equal(1, b.ImportarPerfiles(perfiles.Exportar()));
        Assert.Equal(OrigenCoordenadas.ProjectBasePoint, b.Origen);
        b.Perfil = "Oficina sin muebles";
        Assert.DoesNotContain("OST_Furniture", b.Marcadas);
        Assert.Contains("OST_Sheets", b.Marcadas);
        Assert.Equal(OrigenCoordenadas.SurveyPoint, b.Origen);
        Assert.True(b.PorIfc);
        Assert.Contains(b.Resumen, l => l.Contains("Perfil: Oficina sin muebles"));

        // Las preferencias lo recuerdan, con lo desmarcado a mano respecto a él.
        b.Filas.Single(f => f.Categoria.Clave == "OST_Sheets").Marcada = false;
        var prefs = b.PreferenciasActuales();
        Assert.Equal(["OST_Sheets"], prefs.Desmarcadas);
        var c = new AsistenteModelo(Datos(prefs) with { PerfilesOficina = b.PerfilesDeLaOficina });
        Assert.Equal("Oficina sin muebles", c.Perfil);
        Assert.DoesNotContain("OST_Sheets", c.Marcadas);

        b.BorrarPerfil();
        Assert.Equal(Catalogo.PerfilPorDefecto, b.Perfil);
        Assert.DoesNotContain("Oficina sin muebles", b.NombresPerfiles);
        Assert.Throws<FormatException>(() => b.ImportarPerfiles("no es json"));
    }

    [Fact]
    public void Los_perfiles_se_leen_y_guardan_en_disco()
    {
        var ruta = Path.Combine(Directory.CreateTempSubdirectory().FullName, "perfiles.json");
        Assert.Empty(PerfilesOficina.Cargar(ruta).Perfiles.Perfiles);
        var p = new PerfilesOficina();
        p.Poner(new PerfilGuardado { Nombre = "Licencia", Marcadas = ["OST_Walls", "DATOS"] });
        p.Guardar(ruta);
        var (leidos, problema) = PerfilesOficina.Cargar(ruta);
        Assert.Null(problema);
        Assert.Equal(["OST_Walls", "DATOS"], leidos.Buscar("licencia")!.Marcadas);
        File.WriteAllText(ruta, "{roto");
        Assert.NotNull(PerfilesOficina.Cargar(ruta).Problema);
    }

    [Fact]
    public void El_editor_de_mapeos_busca_y_filtra_lo_que_falta()
    {
        var a = new AsistenteModelo(Datos());
        a.Perfil = "Todo";
        var filas = a.FilasFavoritos.Concat(a.FilasGdl).ToList();
        Assert.All(filas, f => Assert.True(a.MapeoVisible(f)));
        Assert.Equal($"{filas.Count} filas", a.TextoFiltroMapeos);

        a.FiltroMapeos = "tabique";
        Assert.Equal(["Muro básico · Tabique 10"], filas.Where(a.MapeoVisible).Select(f => f.Origen));
        Assert.StartsWith("Mostrando 1 de", a.TextoFiltroMapeos);

        a.FiltroMapeos = "";
        a.SoloSinMapear = true;
        Assert.DoesNotContain(filas.Where(a.MapeoVisible), f => f.Origen == "Muro básico · Ladrillo 25");
        Assert.All(filas.Where(a.MapeoVisible), f => Assert.True(f.Falta));
    }
}
