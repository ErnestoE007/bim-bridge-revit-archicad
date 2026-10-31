using System.Text.Json.Nodes;
using BimBridge.Core;
using Xunit;

namespace BimBridge.Core.Tests;

public class PaqueteProyectoTests
{
    private const string Id = "0a1b2c3d-4e5f-6789-abcd-ef0123456789";

    public static DatosProyecto CasoPatron() => new()
    {
        Informacion = new Dictionary<string, string> { ["name"] = "Caso Patrón", ["number"] = "CP-01", ["clientName"] = "" },
        Origen = OrigenCoordenadas.ProjectBasePoint,
        OrigenEnInterno = new Punto3(0, 0, 0),
        AnguloNorteReal = 12 * Math.PI / 180,
        Latitud = 40.4168,
        Longitud = -3.7038,
        Elevacion = 657,
        Lugar = "Madrid",
        ZonaHoraria = 1,
        Niveles = Pisos.Preparar([
            new NivelExportado(Id + "-00000135", "Planta 1", 3.0, true),
            new NivelExportado(Id + "-00000136", "Ref. alero", 5.6, false),
            new NivelExportado(Id + "-00000137", "Planta baja", 0.0, true),
        ]).Niveles,
        Materiales =
        [
            new MaterialExportado(Id + "-00001006", "Ladrillo macizo", "Albañilería", 0.7, 0.33, 0.22, 0, 0.25, null, "Ladrillo"),
            new MaterialExportado(Id + "-00001008", "Yeso", null, 0.95, 0.95, 0.93, null, null, null, null),
        ],
        Tipos =
        [
            new TipoExportado(Id + "-0000100e", "OST_Walls", "Muro básico", "Ladrillo 25", "Basic", 0.18,
            [
                new CapaExportada("Finish1", Id + "-00001008", 0.015, false),
                new CapaExportada("Structure", Id + "-00001006", 0.15, true),
                new CapaExportada("Finish2", Id + "-00001008", 0.015, false),
            ]),
            new TipoExportado(Id + "-00001010", "OST_Walls", "Muro apilado", "Zócalo", "Stacked", null, []),
        ],
        Conteos = new Dictionary<string, int> { ["OST_Walls"] = 13, ["OST_Rooms"] = 6 },
    };

    [Fact]
    public void ElModeloLlevaNivelesOrdenadosYUbicacion()
    {
        var modelo = PaqueteProyecto.Modelo(CasoPatron());
        var niveles = modelo["levels"]!.AsArray();
        Assert.Equal(["Planta baja", "Planta 1", "Ref. alero"], niveles.Select(n => (string)n!["name"]!));
        Assert.False((bool)niveles[2]!["isBuildingStory"]!);
        Assert.Equal("projectBasePoint", (string)modelo["location"]!["origin"]!);
        Assert.Equal(0.20944, (double)modelo["location"]!["angleToTrueNorth"]!, 5);
        Assert.Equal("CP-01", (string)modelo["project"]!["number"]!);
        Assert.Null(modelo["project"]!["clientName"]);
        Assert.Empty(modelo["elements"]!.AsObject());
        var muro = modelo["types"]!.AsArray()[0]!;
        Assert.Equal(3, muro["layers"]!.AsArray().Count);
        Assert.True((bool)muro["layers"]![1]!["isCore"]!);
        Assert.Null(modelo["types"]![1]!["layers"]);
        Assert.Equal("Ladrillo", (string)modelo["materials"]![0]!["cutForegroundPattern"]!);
    }

    [Fact]
    public void ElModeloDiceQueCategoriasSeExportaron()
    {
        var modelo = PaqueteProyecto.Modelo(CasoPatron());
        PaqueteProyecto.AnadirCategorias(modelo, ["OST_Walls", "OST_Doors", "VINCULOS"]);
        Assert.Equal(["OST_Doors", "OST_Walls", "VINCULOS"], modelo["exportedCategories"]!.AsArray().Select(n => n!.GetValue<string>()));
    }

    [Fact]
    public void ElManifiestoLlevaLosCamposObligatorios()
    {
        var m = PaqueteProyecto.Manifiesto(new OrigenPaquete
        {
            VersionProductor = "0.2.0", RevitVersion = "2026", RevitBuild = "26.0.4", Archivo = "Caso Patron.rvt",
            IdDocumento = Guid.Empty.ToString(), Fecha = new DateTimeOffset(2026, 10, 16, 12, 0, 0, TimeSpan.FromHours(2)),
        }, OrigenCoordenadas.SurveyPoint, 3);
        Assert.Equal("2026-10-16T12:00:00+02:00", (string)m["exportedAt"]!);
        Assert.Equal("surveyPoint", (string)m["coordinateOrigin"]!);
        Assert.Equal("m", (string)m["units"]!["length"]!);
    }

    [Theory]
    [InlineData("Caso Patron", "Caso Patron.bimbridge")]
    [InlineData("a:b?c", "a_b_c.bimbridge")]
    [InlineData("  ", "modelo.bimbridge")]
    public void ElNombreDeCarpetaEsValido(string titulo, string esperado) =>
        Assert.Equal(esperado, PaqueteProyecto.NombreCarpeta(titulo));

    /// <summary>
    /// Escribe el paquete del Caso Patrón en BIMBRIDGE_PAQUETE_PRUEBA si está definida,
    /// para validarlo con el validador de Python (archicad/tests).
    /// </summary>
    [Fact]
    public void EscribeUnPaqueteCompleto()
    {
        var carpeta = Environment.GetEnvironmentVariable("BIMBRIDGE_PAQUETE_PRUEBA")
            ?? Path.Combine(Path.GetTempPath(), "bimbridge-" + Guid.NewGuid().ToString("N"), "Caso Patron.bimbridge");
        var datos = CasoPatron() with
        {
            Tipos = [.. CasoPatron().Tipos, AberturasTests.TipoPuerta(), LosasTests.TipoLosa(), LosasTests.TipoCubierta(),
                EstructuraTests.TipoPilar(), EstructuraTests.TipoViga(), EstructuraTests.TipoZapata(),
                EscalerasTests.TipoEscalera(), EscalerasTests.TipoBarandilla()],
            Muros = [MurosTests.MuroSur()],
            Puertas = [AberturasTests.Puerta()],
            Huecos = [AberturasTests.HuecoEnMuro()],
            Suelos = [LosasTests.Losa()],
            Cubiertas = [LosasTests.Cubierta()],
            Columnas = [EstructuraTests.PilarInclinado()],
            Vigas = [EstructuraTests.Viga()],
            Cimentaciones = [EstructuraTests.Zapata()],
            Escaleras = [EscalerasTests.EscaleraU()],
            Barandillas = [EscalerasTests.Barandilla()],
            Habitaciones = [HabitacionesTests.Estar()],
            Familias = [MobiliarioTests.Sofa()],
            FormasGenericas = [MobiliarioTests.Jardinera()],
            Instalaciones = [InstalacionesTests.Tuberia(), InstalacionesTests.Conducto()],
            Topografia = [TopografiaTests.Terreno()],
            Geometrias = new Dictionary<string, MallaExportada>
            {
                [MobiliarioTests.Sofa().ClaveGeometria] = MobiliarioTests.Cubo,
                [MobiliarioTests.Jardinera().ClaveGeometria] = MobiliarioTests.Cubo,
                [InstalacionesTests.Tuberia().ClaveGeometria] = MobiliarioTests.Cubo,
                [InstalacionesTests.Conducto().ClaveGeometria] = MobiliarioTests.Cubo,
                [EscalerasTests.Barandilla().ClaveGeometria] = new(
                    [new Punto3(19.5, 0.5, 0), new Punto3(19.6, 0.5, 0), new Punto3(19.55, 2.74, 1.6), new Punto3(19.55, 0.5, 2.5)],
                    [[0, 1, 2], [0, 1, 3], [1, 2, 3], [0, 2, 3]], true),
            },
        };
        var escritor = new EscritorPaquete(carpeta);
        escritor.Escribir("model.json", "model", PaqueteProyecto.Modelo(datos));
        var ruta = escritor.Terminar(PaqueteProyecto.Manifiesto(new OrigenPaquete
        {
            VersionProductor = "0.2.0", RevitVersion = "2026", RevitBuild = "26.0.4", Archivo = "Caso Patron.rvt",
            IdDocumento = Id, Fecha = DateTimeOffset.Now,
        }, datos.Origen, datos.Niveles.Count, datos.Conteos));
        var manifiesto = JsonNode.Parse(File.ReadAllText(ruta))!;
        Assert.Equal("model.json", (string)manifiesto["contents"]![0]!["path"]!);
    }
}
