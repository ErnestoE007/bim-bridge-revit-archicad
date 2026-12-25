using System.ComponentModel;
using System.Diagnostics;
using System.Reflection;
using System.Text.Json.Nodes;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using BimBridge.Core;
using BimBridge.Core.Interfaz;
using BimBridge.Revit.Exportacion;
using BimBridge.Revit.Interfaz;

namespace BimBridge.Revit.Commands;

/// <summary>
/// Abre el asistente "Exportar a Archicad" (4 pasos) y exporta proyecto, ubicación, niveles, materiales,
/// tipos con capas y muros a un paquete .bimbridge. Si se pide, abre la importación en Archicad.
/// </summary>
[Transaction(TransactionMode.Manual)]
public sealed class ExportarCommand : IExternalCommand
{
    private static readonly string[] Etapas = ["Proyecto, ubicación y niveles", "Materiales y tipos con capas", "Muros",
        "Puertas, ventanas y huecos", "Losas, cielos rasos y cubiertas", "Pilares, vigas y cimentaciones", "Escaleras y barandillas",
        "Habitaciones", "Mobiliario y familias", "Tuberías y conductos", "Terreno", "Vistas y planos", "Parámetros", "Escribir el paquete", "Modelos vinculados"];

    /// <summary>Lo que no se exporta de un modelo vinculado: sus vistas, planos y tablas, y los vínculos de sus vínculos.</summary>

    private const int EtapaVinculos = 14;

    private static readonly string[] CategoriasAberturas =
        ["OST_Doors", "OST_Windows", "OST_SWallRectOpening", "OST_ShaftOpening", "OST_FloorOpening"];

    private static readonly string[] CategoriasLosas = ["OST_Floors", "OST_Ceilings", "OST_Roofs"];

    private static readonly string[] CategoriasEstructura =
        ["OST_StructuralColumns", "OST_Columns", "OST_StructuralFraming", "OST_StructuralFoundation"];

    private static readonly string[] CategoriasEscaleras = ["OST_Stairs", "OST_StairsRailing"];

    public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
    {
        var app = commandData.Application.Application;
        var doc = commandData.Application.ActiveUIDocument?.Document;
        if (doc is null || doc.IsFamilyDocument)
        {
            message = "Abre un proyecto de Revit antes de exportar.";
            return Result.Failed;
        }

        var instalacion = Instalacion.Leer(Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)!);
        var mapeos = instalacion.CarpetaConfig is { } config && Directory.Exists(config) ? Mapeos.Cargar(config) : Mapeos.Vacio();
        var (preferencias, problemaPrefs) = Preferencias.Cargar(Preferencias.RutaPorDefecto);
        var (perfiles, problemaPerfiles) = PerfilesOficina.Cargar(PerfilesOficina.RutaPorDefecto);
        problemaPrefs = problemaPrefs is null ? problemaPerfiles : problemaPerfiles is null ? problemaPrefs : problemaPrefs + "\n" + problemaPerfiles;
        var modelo = LectorModelo.Leer(doc);
        var archicad = LeerArchicad(modelo);

        var datos = new DatosAsistente
        {
            TituloModelo = doc.Title,
            Conteos = modelo.Conteos,
            Tipos = modelo.Tipos,
            Familias = modelo.Familias,
            Avisos = modelo.Avisos,
            Parametros = modelo.Parametros,
            CamposTablas = modelo.CamposTablas,
            ListaBlanca = ListaBlanca.Cargar(instalacion.CarpetaConfig),
            Favoritos = archicad.Favoritos,
            ObjetosGdl = archicad.Objetos,
            Mapeos = mapeos,
            Preferencias = preferencias,
            PerfilesOficina = perfiles,
            CarpetaPorDefecto = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "BIM Bridge"),
            MotivoSinArchicad = MotivoSinArchicad(instalacion, archicad.Vivo),
        };
        var asistente = new AsistenteModelo(datos);

        ResultadoExportacion Exportar(EleccionExportacion eleccion, IProgresoExportacion progreso)
        {
            // Las lecturas que se deshacen (tablas, IFC, PDF) regeneran familias del usuario, y un aviso de una
            // familia mal hecha («Base sketch for extrusion is invalid») abría un diálogo de Revit que paraba la
            // exportación hasta que alguien pulsara Cancelar. Mientras se exporta, los avisos se descartan y se cuentan.
            var avisosRevit = new SortedSet<string>();
            void DescartarAvisos(object? _, Autodesk.Revit.DB.Events.FailuresProcessingEventArgs e)
            {
                var acceso = e.GetFailuresAccessor();
                var avisos = acceso.GetFailureMessages().Where(f => f.GetSeverity() == FailureSeverity.Warning).ToList();
                if (avisos.Count == 0) return;
                foreach (var f in avisos) avisosRevit.Add(f.GetDescriptionText());
                acceso.DeleteAllWarnings();
                e.SetProcessingResult(FailureProcessingResult.Continue);
            }
            app.FailuresProcessing += DescartarAvisos;
            try
            {
                var r = ExportarSinAvisos(eleccion, progreso);
                return avisosRevit.Count == 0 ? r : r with
                {
                    Mensaje = r.Mensaje + $"\n(Revit dio {avisosRevit.Count} avisos al leer el modelo; no afectan al paquete: "
                        + string.Join(" · ", avisosRevit.Take(3)) + (avisosRevit.Count > 3 ? " …)" : ")"),
                };
            }
            finally
            {
                app.FailuresProcessing -= DescartarAvisos;
            }
        }

        ResultadoExportacion ExportarSinAvisos(EleccionExportacion eleccion, IProgresoExportacion progreso)
        {
            // La lista que quedó marcada en el paso 3 manda, y se guarda para la próxima vez.
            var lista = eleccion.Parametros ?? ListaBlanca.Cargar(instalacion.CarpetaConfig);
            string? avisoLista = null;
            if (eleccion.Parametros is not null && instalacion.CarpetaConfig is { } carpetaConfig)
            {
                try
                {
                    Directory.CreateDirectory(carpetaConfig);
                    File.WriteAllText(Path.Combine(carpetaConfig, ListaBlanca.Archivo), eleccion.Parametros.Texto());
                }
                catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
                {
                    avisoLista = $"\n(No se guardó la lista de parámetros: {ex.Message})";
                }
            }
            var (vinculos, avisosVinculos) = eleccion.Categorias.Contains(Vinculos.Clave)
                ? ExportadorVinculos.Leer(doc, ExportadorProyecto.Leer(doc, eleccion.Origen).Marco)
                : ([], []);
            var resultado = ExportarPaquete(app, doc, eleccion, progreso, asistente.RutaPaquete(doc.Title), lista,
                vinculos: vinculos.Select(v => v.Datos).ToList());
            if (resultado.Ok && resultado.Carpeta is not null)
                resultado = resultado with { Mensaje = resultado.Mensaje + ExportarVinculos(app, eleccion, progreso, resultado.Carpeta, lista, vinculos, avisosVinculos, datos.Conteos) };
            else progreso.Avanzar(EtapaVinculos, 100, "");
            if (avisoLista is not null) resultado = resultado with { Mensaje = resultado.Mensaje + avisoLista };
            try
            {
                asistente.PreferenciasActuales().Guardar(Preferencias.RutaPorDefecto);
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                resultado = resultado with { Mensaje = resultado.Mensaje + $"\n(No se guardaron tus preferencias: {ex.Message})" };
            }
            if (resultado.Ok && eleccion.AbrirEnArchicad && resultado.Carpeta is not null)
            {
                resultado = resultado with { Mensaje = resultado.Mensaje + "\n" + AbrirEnArchicad(instalacion, resultado.Carpeta) };
            }
            return resultado;
        }

        void GuardarMapeos(Mapeos m)
        {
            if (instalacion.CarpetaConfig is { } carpeta) m.Guardar(carpeta);
        }

        var ventana = new AsistenteExportar(asistente, doc.Title, Etapas, Exportar, GuardarMapeos,
            p => p.Guardar(PerfilesOficina.RutaPorDefecto));
        new WindowInteropHelper(ventana).Owner = commandData.Application.MainWindowHandle;
        if (problemaPrefs is not null)
        {
            TaskDialog.Show("BIM Bridge · Exportar", problemaPrefs);
        }
        ventana.ShowDialog();
        return Result.Succeeded;
    }

    /// <summary>Cada vínculo cargado, como paquete propio en links/ dentro del anfitrión ya escrito.</summary>
    private static string ExportarVinculos(
        Autodesk.Revit.ApplicationServices.Application app, EleccionExportacion eleccion, IProgresoExportacion progreso,
        string carpeta, ListaBlanca lista, IReadOnlyList<ExportadorVinculos.Vinculo> vinculos, IReadOnlyList<string> avisos,
        IReadOnlyDictionary<string, int> conteosAnfitrion)
    {
        var texto = string.Concat(avisos.Select(a => "\n⚠ " + a));
        if (vinculos.Count == 0)
        {
            progreso.Avanzar(EtapaVinculos, 100, avisos.Count > 0 ? "Ninguno cargado" : "No hay");
            return texto;
        }
        var soloModelo = eleccion with { Categorias = Vinculos.CategoriasDelVinculo(eleccion.Categorias, conteosAnfitrion), AbrirEnArchicad = false };
        for (var i = 0; i < vinculos.Count; i++)
        {
            var v = vinculos[i];
            var r = ExportarPaquete(app, v.Documento, soloModelo, new ProgresoVinculo(progreso, i, vinculos.Count, v.Datos.Archivo),
                Path.Combine(carpeta, v.Datos.Paquete!.Replace('/', Path.DirectorySeparatorChar)), lista, v.Marco);
            texto += r.Ok ? $"\nVínculo «{v.Datos.Archivo}» exportado en {v.Datos.Paquete}."
                : $"\n⚠ Vínculo «{v.Datos.Archivo}»: {r.Mensaje}";
        }
        progreso.Avanzar(EtapaVinculos, 100, $"{vinculos.Count} vínculos");
        return texto;
    }

    /// <summary>El progreso de un vínculo, todo en la etapa de vínculos.</summary>
    private sealed class ProgresoVinculo(IProgresoExportacion progreso, int indice, int total, string nombre) : IProgresoExportacion
    {
        public void Avanzar(int etapa, double porcentaje, string estado)
        {
            var hecho = (etapa + porcentaje / 100.0) / EtapaVinculos;
            progreso.Avanzar(EtapaVinculos, 100.0 * (indice + Math.Min(hecho, 1)) / total, $"{indice + 1} de {total} · {nombre}: {estado}");
        }
    }

    /// <summary>Lee Revit, escribe el paquete en una carpeta temporal y solo al final sustituye el anterior.</summary>
    /// <param name="marcoVinculo">Solo para un modelo vinculado: su marco ya compuesto con el del anfitrión.</param>
    private static ResultadoExportacion ExportarPaquete(
        Autodesk.Revit.ApplicationServices.Application app, Document doc, EleccionExportacion eleccion,
        IProgresoExportacion progreso, string carpeta, ListaBlanca listaBlanca, MarcoOrigen? marcoVinculo = null,
        IReadOnlyList<VinculoExportado>? vinculos = null)
    {
        progreso.Avanzar(0, 10, "Leyendo…");
        var (datosProyecto, avisos, marco) = ExportadorProyecto.Leer(doc, eleccion.Origen, marcoVinculo);
        progreso.Avanzar(0, 100, $"{datosProyecto.Niveles.Count} niveles");

        progreso.Avanzar(1, 0, "Leyendo…");
        var atributos = ExportadorAtributos.Leer(doc, eleccion.Categorias,
            (hechos, total) => progreso.Avanzar(1, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total} tipos"));
        var datos = datosProyecto with { Tipos = atributos.Tipos, Materiales = atributos.Materiales, Conteos = atributos.Conteos };
        progreso.Avanzar(1, 100, $"{datos.Tipos.Count} tipos, {datos.Materiales.Count} materiales");

        if (eleccion.Categorias.Contains("OST_Walls"))
        {
            progreso.Avanzar(2, 0, "Leyendo…");
            var muros = ExportadorMuros.Leer(doc, marco,
                (hechos, total) => progreso.Avanzar(2, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total} muros"));
            datos = datos with { Muros = muros.Muros, Geometrias = muros.Geometrias, Omitidos = muros.Omitidos };
            progreso.Avanzar(2, 100, $"{muros.Muros.Count(m => m.Clase != "Stacked")} muros");
        }
        else
        {
            progreso.Avanzar(2, 100, "No marcados");
        }

        if (CategoriasAberturas.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(3, 0, "Leyendo…");
            var aberturas = ExportadorAberturas.Leer(doc, marco, eleccion.Categorias,
                (hechos, total) => progreso.Avanzar(3, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            var tiposNuevos = aberturas.Tipos.Where(t => datos.Tipos.All(x => x.UniqueId != t.UniqueId));
            datos = datos with
            {
                Puertas = aberturas.Puertas, Ventanas = aberturas.Ventanas, Huecos = aberturas.Huecos,
                Tipos = datos.Tipos.Concat(tiposNuevos).OrderBy(t => t.Categoria).ThenBy(t => t.Nombre).ToList(),
                Omitidos = datos.Omitidos.Concat(aberturas.Omitidos).ToList(),
            };
            progreso.Avanzar(3, 100, $"{aberturas.Puertas.Count} puertas, {aberturas.Ventanas.Count} ventanas, {aberturas.Huecos.Count} huecos");
        }
        else
        {
            progreso.Avanzar(3, 100, "No marcados");
        }

        if (CategoriasLosas.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(4, 0, "Leyendo…");
            var losas = ExportadorLosas.Leer(doc, marco, eleccion.Categorias,
                (hechos, total) => progreso.Avanzar(4, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            datos = datos with
            {
                Suelos = losas.Suelos, Techos = losas.Techos, Cubiertas = losas.Cubiertas,
                Geometrias = datos.Geometrias.Concat(losas.Geometrias).ToDictionary(p => p.Key, p => p.Value),
                Omitidos = datos.Omitidos.Concat(losas.Omitidos).ToList(),
            };
            progreso.Avanzar(4, 100, $"{losas.Suelos.Count} losas, {losas.Techos.Count} cielos rasos, {losas.Cubiertas.Count} cubiertas");
        }
        else
        {
            progreso.Avanzar(4, 100, "No marcados");
        }

        var armaduras = 0;
        if (CategoriasEstructura.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(5, 0, "Leyendo…");
            var estructura = ExportadorEstructura.Leer(doc, marco, eleccion.Categorias,
                (hechos, total) => progreso.Avanzar(5, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            datos = datos with
            {
                Columnas = estructura.Columnas, Vigas = estructura.Vigas, Cimentaciones = estructura.Cimentaciones,
                Geometrias = datos.Geometrias.Concat(estructura.Geometrias).ToDictionary(p => p.Key, p => p.Value),
                Omitidos = datos.Omitidos.Concat(estructura.Omitidos).ToList(),
            };
            armaduras = estructura.Armaduras;
            progreso.Avanzar(5, 100, $"{estructura.Columnas.Count} pilares, {estructura.Vigas.Count} vigas, {estructura.Cimentaciones.Count} cimentaciones");
        }
        else
        {
            progreso.Avanzar(5, 100, "No marcados");
        }

        IReadOnlyList<ArmaduraExportada> varillas = [];
        if (eleccion.Categorias.Contains(Armaduras.Categoria))
        {
            var acero = ExportadorArmaduras.Leer(doc, marco,
                (hechos, total) => progreso.Avanzar(5, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total} armaduras"));
            varillas = acero.Armaduras;
            datos = datos with { Omitidos = datos.Omitidos.Concat(acero.Omitidos).ToList() };
            if (varillas.Count > 0)
                progreso.Avanzar(5, 100, $"{datos.Columnas.Count} pilares, {datos.Vigas.Count} vigas, {datos.Cimentaciones.Count} cimentaciones, {varillas.Count} armaduras");
        }

        if (CategoriasEscaleras.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(6, 0, "Leyendo…");
            var escaleras = ExportadorEscaleras.Leer(doc, marco, eleccion.Categorias,
                (hechos, total) => progreso.Avanzar(6, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            datos = datos with
            {
                Escaleras = escaleras.Escaleras, Barandillas = escaleras.Barandillas,
                Geometrias = datos.Geometrias.Concat(escaleras.Geometrias).ToDictionary(p => p.Key, p => p.Value),
                Omitidos = datos.Omitidos.Concat(escaleras.Omitidos).ToList(),
            };
            progreso.Avanzar(6, 100, $"{escaleras.Escaleras.Count} escaleras, {escaleras.Barandillas.Count} barandillas");
        }
        else
        {
            progreso.Avanzar(6, 100, "No marcados");
        }

        if (eleccion.Categorias.Contains("OST_Rooms"))
        {
            progreso.Avanzar(7, 0, "Leyendo…");
            var habitaciones = ExportadorHabitaciones.Leer(doc, marco,
                (hechos, total) => progreso.Avanzar(7, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            datos = datos with
            {
                Habitaciones = habitaciones.Habitaciones,
                Omitidos = datos.Omitidos.Concat(habitaciones.Omitidos).ToList(),
            };
            progreso.Avanzar(7, 100, $"{habitaciones.Habitaciones.Count} habitaciones");
        }
        else
        {
            progreso.Avanzar(7, 100, "No marcadas");
        }

        if (ExportadorMobiliario.CategoriasExportables.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(8, 0, "Leyendo…");
            var mobiliario = ExportadorMobiliario.Leer(doc, marco, eleccion.Categorias,
                (hechos, total) => progreso.Avanzar(8, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            datos = datos with
            {
                Familias = mobiliario.Familias, FormasGenericas = mobiliario.Formas,
                Tipos = datos.Tipos.Concat(mobiliario.Tipos.Where(t => datos.Tipos.All(x => x.UniqueId != t.UniqueId)))
                    .OrderBy(t => t.Categoria).ThenBy(t => t.Nombre).ToList(),
                Geometrias = datos.Geometrias.Concat(mobiliario.Geometrias).ToDictionary(p => p.Key, p => p.Value),
                Omitidos = datos.Omitidos.Concat(mobiliario.Omitidos).ToList(),
            };
            progreso.Avanzar(8, 100, $"{mobiliario.Familias.Count} familias, {mobiliario.Formas.Count} in situ");
        }
        else
        {
            progreso.Avanzar(8, 100, "No marcados");
        }

        if (ExportadorInstalaciones.CategoriasExportables.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(9, 0, "Leyendo…");
            var mep = ExportadorInstalaciones.Leer(doc, marco, eleccion.Categorias,
                (hechos, total) => progreso.Avanzar(9, 100.0 * hechos / Math.Max(total, 1), $"{hechos} de {total}"));
            datos = datos with
            {
                Instalaciones = mep.Instalaciones,
                Geometrias = datos.Geometrias.Concat(mep.Geometrias).ToDictionary(p => p.Key, p => p.Value),
                Omitidos = datos.Omitidos.Concat(mep.Omitidos).ToList(),
            };
            progreso.Avanzar(9, 100, $"{mep.Instalaciones.Count} elementos");
        }
        else
        {
            progreso.Avanzar(9, 100, "No marcados");
        }

        if (ExportadorTopografia.CategoriasExportables.Any(eleccion.Categorias.Contains))
        {
            progreso.Avanzar(10, 0, "Leyendo…");
            var terreno = ExportadorTopografia.Leer(doc, marco, eleccion.Categorias);
            datos = datos with { Topografia = terreno.Topografia, Omitidos = datos.Omitidos.Concat(terreno.Omitidos).ToList() };
            progreso.Avanzar(10, 100, $"{terreno.Topografia.Count} terrenos");
        }
        else
        {
            progreso.Avanzar(10, 100, "No marcado");
        }

        IReadOnlyList<VistaExportada> vistas = [];
        IReadOnlyList<HojaExportada> hojas = [];
        IReadOnlyList<TablaExportada> tablas = [];
        var calculados = ParametrosExportados.Vacio;
        if (eleccion.Categorias.Contains("VISTAS") || eleccion.Categorias.Contains("OST_Sheets") || eleccion.Categorias.Contains("OST_Schedules"))
        {
            progreso.Avanzar(11, 0, "Leyendo…");
            // Revit rellena las tablas y la caja de las tablas colocadas al leerlas, y eso cuenta como modificar el
            // documento: se leen dentro de una transacción que se deshace al acabar, así el modelo queda igual.
            using var lectura = new Transaction(doc, "BIM Bridge · leer vistas y tablas");
            lectura.Start();
            try
            {
                if (eleccion.Categorias.Contains("VISTAS")) vistas = ExportadorVistas.Leer(doc, marco);
                progreso.Avanzar(11, 50, $"{vistas.Count} vistas");
                if (eleccion.Categorias.Contains("OST_Sheets")) hojas = ExportadorHojas.Leer(doc, marco);
                progreso.Avanzar(11, 75, $"{vistas.Count} vistas y {hojas.Count} planos");
                if (eleccion.Categorias.Contains("OST_Schedules"))
                {
                    tablas = ExportadorTablas.Leer(doc);
                    calculados = ExportadorTablas.Calculados(doc);
                    if (ExportadorTablas.Problemas.Count > 0)
                    {
                        try
                        {
                            File.WriteAllLines(Path.Combine(Path.GetTempPath(), "BimBridge_calculados.txt"), ExportadorTablas.Problemas);
                        }
                        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
                        {
                        }
                    }
                }
            }
            finally
            {
                lectura.RollBack();
            }
            progreso.Avanzar(11, 100, $"{vistas.Count} vistas, {hojas.Count} planos y {tablas.Count} tablas");
        }
        else
        {
            progreso.Avanzar(11, 100, "No marcadas");
        }

        progreso.Avanzar(12, 0, "Leyendo…");
        // Vía IFC: muros cortina y barandillas salen en un IFC propio y no como Forma.
        IReadOnlyList<ElementoIfc> elementosIfc = [];
        // Los vínculos no: su IFC saldría en sus propias coordenadas, no en las del anfitrión.
        if (eleccion.PorIfc && marcoVinculo is null)
        {
            elementosIfc = ExportadorIfc.Elementos(doc,
                datos.Muros.Where(m => m.Clase == "Curtain").Select(m => m.UniqueId).Concat(datos.Barandillas.Select(b => b.UniqueId)));
            datos = datos with { Muros = datos.Muros.Where(m => m.Clase != "Curtain").ToList(), Barandillas = [] };
        }
        var modelo = PaqueteProyecto.Modelo(datos);
        Ifc.Anadir(modelo, elementosIfc);
        Armaduras.Anadir(modelo, varillas);
        PaqueteProyecto.AnadirCategorias(modelo, eleccion.Categorias);
        // Los campos de las tablas viajan siempre, para que los Listados de Archicad los tengan; los calculados, con el
        // valor que muestra Revit en cada fila.
        var elementos = PaqueteParametros.Elementos(modelo);
        var parametros = ExportadorParametros.Leer(doc, elementos, listaBlanca.Con(PaqueteTablas.CamposPorCategoria(tablas)))
            .Con(calculados).Con(Armaduras.Datos(varillas)).Con(ExportadorFases.Leer(doc, elementos.Select(e => e.UniqueId)));
        PaqueteParametros.Anadir(modelo, parametros);
        Fases.Anadir(modelo, ExportadorFases.Nombres(doc));
        Vinculos.Anadir(modelo, vinculos ?? []);
        PaqueteOpciones.Anadir(modelo, ExportadorOpciones.Leer(doc, elementos.Select(e => e.UniqueId)));
        progreso.Avanzar(12, 100, $"{parametros.Definiciones.Count} parámetros en {parametros.Valores.Count} elementos");

        progreso.Avanzar(13, 10, "Escribiendo…");
        var temporal = carpeta + ".tmp";
        IReadOnlyList<string> avisosExternos = [];
        try
        {
            if (Directory.Exists(temporal)) Directory.Delete(temporal, true);
            var escritor = new EscritorPaquete(temporal);
            if (vistas.Count > 0)
            {
                progreso.Avanzar(13, 20, "Vistas 3D y con cotas como PDF/DWG…");
                (vistas, avisosExternos) = ExportadorVistasExternas.Exportar(doc, vistas, temporal);
            }
            if (elementosIfc.Count > 0)
            {
                progreso.Avanzar(13, 40, "Muros cortina y barandillas en IFC…");
                if (ExportadorIfc.Exportar(doc, elementosIfc, temporal, eleccion.Origen) is { } fallo)
                {
                    avisosExternos = [.. avisosExternos, $"El IFC de muros cortina y barandillas no se pudo exportar: {fallo}"];
                    modelo.Remove("ifcFile");
                }
            }
            var avisosTexturas = ExportadorApariencia.CopiarTexturas(datos.Materiales, temporal);
            if (avisosTexturas.Count > 0) avisosExternos = [.. avisosExternos, .. avisosTexturas];
            escritor.Escribir("model.json", "model", modelo);
            if (vistas.Count > 0) escritor.Escribir(PaqueteVistas.Archivo, "views", PaqueteVistas.Documento(vistas));
            if (hojas.Count > 0) escritor.Escribir(PaqueteHojas.Archivo, "sheets", PaqueteHojas.Documento(hojas));
            var rutasTablas = new HashSet<string>();
            foreach (var t in tablas) escritor.Escribir(PaqueteTablas.Ruta(t, rutasTablas), "schedule", PaqueteTablas.Documento(t));
            escritor.Terminar(PaqueteProyecto.Manifiesto(new OrigenPaquete
            {
                VersionProductor = typeof(ExportarCommand).Assembly.GetName().Version?.ToString(3) ?? "0.0.0",
                RevitVersion = app.VersionNumber,
                RevitBuild = app.VersionBuild,
                Idioma = app.Language.ToString(),
                Archivo = string.IsNullOrEmpty(doc.PathName) ? doc.Title + ".rvt" : Path.GetFileName(doc.PathName),
                Titulo = doc.Title,
                IdDocumento = doc.CreationGUID.ToString(),
                Colaborativo = doc.IsWorkshared,
                Fecha = DateTimeOffset.Now,
            }, eleccion.Origen, datos.Niveles.Count, datos.Conteos));
            // Último punto para cancelar: después se sustituye el paquete anterior.
            progreso.Avanzar(13, 80, "Sustituyendo el anterior…");
            if (Directory.Exists(carpeta)) Directory.Delete(carpeta, true);
            Directory.Move(temporal, carpeta);
        }
        catch (OperationCanceledException)
        {
            BorrarTemporal(temporal);
            throw;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            BorrarTemporal(temporal);
            return new ResultadoExportacion(false, $"No se pudo escribir el paquete en {carpeta}: {ex.Message}", null);
        }
        progreso.Avanzar(13, 100, "Hecho");

        var plantas = datos.Niveles.Count(n => n.EsPlantaDeEdificio);
        var texto = $"Paquete exportado: {plantas} plantas, {datos.Tipos.Count(t => t.Capas.Count > 0)} tipos con capas, " +
                    $"{datos.Materiales.Count} materiales, {datos.Muros.Count(m => m.Clase != "Stacked")} muros, " +
                    $"{datos.Puertas.Count} puertas, {datos.Ventanas.Count} ventanas, {datos.Huecos.Count} huecos, " +
                    $"{datos.Suelos.Count} losas, {datos.Techos.Count} cielos rasos, {datos.Cubiertas.Count} cubiertas, " +
                    $"{datos.Columnas.Count} pilares, {datos.Vigas.Count} vigas, {datos.Cimentaciones.Count} cimentaciones, " +
                    $"{datos.Escaleras.Count} escaleras, {datos.Barandillas.Count} barandillas, {datos.Habitaciones.Count} habitaciones, " +
                    $"{datos.Familias.Count} familias, {datos.FormasGenericas.Count} modelos in situ y " +
                    $"{datos.Instalaciones.Count} tuberías, conductos y equipos y {datos.Topografia.Count} terrenos; " +
                    $"{parametros.Definiciones.Count} parámetros en {parametros.Valores.Count} elementos" +
                    (vistas.Count > 0 ? $"; {vistas.Count} vistas" : "") + (hojas.Count > 0 ? $"; {hojas.Count} planos" : "") + (tablas.Count > 0 ? $"; {tablas.Count} tablas" : "") + $".\n{carpeta}";
        if (datos.Omitidos.Count > 0)
            texto += "\n" + string.Join("\n", datos.Omitidos.Select(o => $"⚠ {NombreCategoria(o.Categoria)} no exportado ({o.UniqueId[^8..]}): {o.Motivo}"));
        if (varillas.Count > 0)
            texto += $"\nAcero: {varillas.Count} armaduras con {varillas.Sum(v => v.Cantidad)} varillas ({varillas.Sum(v => v.Peso):N0} kg).";
        else if (armaduras > 0 && !eleccion.Categorias.Contains(Armaduras.Categoria))
            texto += $"\n⚠ El modelo tiene {armaduras} armaduras y no las marcaste: marca «armaduras de acero» en el paso 1 si las quieres en Archicad.";
        if (avisos.Count > 0) texto += "\n" + string.Join("\n", avisos.Select(a => "⚠ " + a));
        if (avisosExternos.Count > 0) texto += "\n" + string.Join("\n", avisosExternos.Select(a => "⚠ " + a));
        var externos = vistas.Count(v => v.ArchivoExterno is not null);
        if (externos > 0) texto += $"\n{externos} vistas van además como PDF o DWG en {PaqueteVistas.CarpetaExternos}/ (las 3D y las que tienen cotas).";
        return new ResultadoExportacion(true, texto, carpeta);
    }

    private static string NombreCategoria(string categoria) => categoria switch
    {
        "OST_Walls" => "Muro",
        "OST_Doors" => "Puerta",
        "OST_Windows" => "Ventana",
        "OST_Floors" => "Losa",
        "OST_Ceilings" => "Cielo raso",
        "OST_Roofs" => "Cubierta",
        "OST_StructuralColumns" or "OST_Columns" => "Pilar",
        "OST_StructuralFraming" => "Viga",
        "OST_StructuralFoundation" => "Cimentación",
        "OST_Rebar" => "Armadura",
        "OST_Stairs" => "Escalera",
        "OST_StairsRailing" => "Barandilla",
        "OST_Rooms" => "Habitación",
        "OST_Furniture" => "Mueble",
        "OST_PlumbingFixtures" => "Aparato sanitario",
        "OST_GenericModel" => "Modelo genérico",
        "OST_PipeCurves" or "OST_FlexPipeCurves" => "Tubería",
        "OST_DuctCurves" or "OST_FlexDuctCurves" => "Conducto",
        "OST_PipeFitting" or "OST_DuctFitting" => "Unión",
        "OST_PipeAccessory" or "OST_DuctAccessory" => "Accesorio",
        "OST_DuctTerminal" => "Rejilla o difusor",
        "OST_MechanicalEquipment" => "Equipo mecánico",
        "OST_CableTray" => "Bandeja de cables",
        "OST_Conduit" => "Tubo eléctrico",
        "OST_Toposolid" => "Sólido topográfico",
        "OST_Topography" => "Superficie topográfica",
        "OST_SWallRectOpening" or "OST_ShaftOpening" or "OST_FloorOpening" => "Hueco",
        // El resto (luminarias, tomacorrientes, equipos…): el nombre del catálogo, en singular a ojo no; vale el plural.
        _ => Catalogo.Buscar(categoria)?.Nombre is { } n ? char.ToUpper(n[0]) + n[1..] : categoria,
    };

    private static void BorrarTemporal(string temporal)
    {
        try
        {
            if (Directory.Exists(temporal)) Directory.Delete(temporal, true);
        }
        catch (IOException)
        {
            // Una carpeta .tmp que no se pudo borrar no estorba: la próxima exportación la sustituye.
        }
    }

    private sealed record EstadoArchicad(bool Vivo, IReadOnlyDictionary<string, IReadOnlyList<string>>? Favoritos, IReadOnlyList<string>? Objetos);

    /// <summary>Si Archicad responde, trae sus favoritos y objetos GDL para sugerir mapeos. Si no, sigue sin ellos.</summary>
    private static EstadoArchicad LeerArchicad(LectorModelo.Resultado modelo)
    {
        // La API de Revit no se usa aquí, así que esperar la tarea en este hilo es seguro.
        return Task.Run(async () =>
        {
            using var cliente = new ArchicadJsonClient(timeout: TimeSpan.FromSeconds(3));
            var estado = await cliente.ProbarConexionAsync();
            if (!estado.Vivo || !VersionTapir.EsCompatible(estado.VersionTapir)) return new EstadoArchicad(estado.Vivo, null, null);

            var favoritos = new Dictionary<string, IReadOnlyList<string>>();
            var tipos = modelo.Tipos.Select(t => Catalogo.TipoArchicad(t.Categoria)).OfType<string>().Distinct();
            foreach (var tipo in tipos)
            {
                try
                {
                    var r = await cliente.EjecutarTapirAsync("GetFavoritesByType", new JsonObject { ["elementType"] = tipo });
                    favoritos[tipo] = r["favorites"]?.AsArray().Select(f => f?.GetValue<string>()).OfType<string>().ToList() ?? [];
                }
                catch (Exception ex) when (ex is InvalidOperationException or HttpRequestException or TaskCanceledException)
                {
                    favoritos[tipo] = [];
                }
            }
            IReadOnlyList<string>? objetos = null;
            if (modelo.Familias.Count > 0)
            {
                try
                {
                    var r = await cliente.EjecutarTapirAsync("GetAvailableLibraryParts", new JsonObject { ["filterByTypeId"] = "Object" });
                    objetos = r["libraryParts"]?.AsArray().Select(p => p?["documentName"]?.GetValue<string>()).OfType<string>().Distinct().ToList();
                }
                catch (Exception ex) when (ex is InvalidOperationException or HttpRequestException or TaskCanceledException)
                {
                    objetos = null;
                }
            }
            return new EstadoArchicad(true, favoritos, objetos ?? []);
        }).GetAwaiter().GetResult();
    }

    private static string? MotivoSinArchicad(Instalacion instalacion, bool archicadVivo)
    {
        if (instalacion.GuionImportacion is not { } guion || !File.Exists(guion))
            return "no encuentro la carpeta archicad de BIM Bridge; vuelve a instalar el add-in con -p:Instalar=true";
        if (!archicadVivo)
            return "Archicad 29 no está abierto";
        return null;
    }

    /// <summary>Lanza la paleta "Importar desde Revit" de Archicad con el paquete recién exportado.</summary>
    private static string AbrirEnArchicad(Instalacion instalacion, string paquete)
    {
        var guion = instalacion.GuionImportacion!;
        try
        {
            Process.Start(new ProcessStartInfo("py", $"-3.11 \"{guion}\" \"{paquete}\"")
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                WorkingDirectory = Path.GetDirectoryName(guion)!,
            });
            return "Abriendo la importación en Archicad: mira la paleta «Importar desde Revit».";
        }
        catch (Win32Exception ex)
        {
            return $"⚠ No se pudo abrir la importación en Archicad (py -3.11): {ex.Message}";
        }
    }
}
