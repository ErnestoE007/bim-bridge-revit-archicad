namespace BimBridge.Core.Interfaz;

/// <summary>Una casilla del paso 1 del asistente: qué se puede exportar y en qué grupo aparece.</summary>
/// <param name="Clave">Categoría de Revit (OST_…) o clave propia para lo que no es categoría (VISTAS, DATOS…).</param>
/// <param name="Nombre">Texto que ve el usuario, en plural ("muros").</param>
/// <param name="ExportaHoy">Si hoy ya sale algo al paquete. Si es false, se cuenta y se avisa, pero los elementos llegan en otra fase.</param>
public sealed record CategoriaCatalogo(string Clave, string Nombre, string Grupo, bool ExportaHoy, string QueSale);

/// <summary>Catálogo fijo de categorías, grupos y perfiles del paso 1.</summary>
public static class Catalogo
{
    public const string Modelo = "Modelo";
    public const string VistasYPlanos = "Vistas y planos";
    public const string Tablas = "Tablas";
    public const string Datos = "Datos";

    public static readonly string[] Grupos = [Modelo, VistasYPlanos, Tablas, Datos];

    private const string Mep = "Sí: como Forma con su cuerpo exacto en la capa de instalaciones, con su sistema y su sección en la descripción.";

    private const string Familia = "Sí: como objeto de la biblioteca de Archicad si tiene mapeo; si no, como Forma con su cuerpo exacto.";

    /// <summary>Familias cargables que viajan como objeto GDL (con mapeo) o como Forma: muebles, sanitarios y los
    /// aparatos de electricidad, iluminación y otros oficios (un modelo MEP real es sobre todo esto).</summary>
    public static readonly string[] CategoriasGdl =
    [
        "OST_Furniture", "OST_PlumbingFixtures", "OST_GenericModel",
        "OST_LightingFixtures",
        "OST_LightingDevices",
        "OST_ElectricalFixtures",
        "OST_ElectricalEquipment",
        "OST_CommunicationDevices",
        "OST_DataDevices",
        "OST_FireAlarmDevices",
        "OST_SecurityDevices",
        "OST_TelephoneDevices",
        "OST_NurseCallDevices",
        "OST_Sprinklers",
        "OST_PlumbingEquipment",
        "OST_SpecialityEquipment",
        "OST_Casework",
        "OST_Entourage",
        "OST_Planting",
    ];

    public static readonly IReadOnlyList<CategoriaCatalogo> Categorias =
    [
        new("OST_Walls", "muros", Modelo, true, "Sí: muros nativos con su compuesto. Los apilados, un muro por miembro; los cortina, como Forma (o por IFC si lo marcas en el paso 3)."),
        new("OST_Floors", "suelos", Modelo, true, "Sí: losas nativas con su contorno, huecos y compuesto; las de pendiente, como Forma."),
        new("OST_Roofs", "cubiertas", Modelo, true, "Sí: cubiertas nativas de varias aguas o de un agua; el resto, como Forma con su cuerpo."),
        new("OST_Ceilings", "techos", Modelo, true, "Sí: como losa de Archicad con su cara inferior a la altura de Revit."),
        new("OST_Doors", "puertas", Modelo, true, "Sí: puertas en su muro, con su ancho, alto y hacia dónde abren."),
        new("OST_Windows", "ventanas", Modelo, true, "Sí: ventanas en su muro, con su ancho, alto y alféizar."),
        new("OST_Columns", "pilares", Modelo, true, "Sí: pilares nativos con su sección (rectangular o circular) y su giro; los de perfil, como Forma."),
        new("OST_StructuralColumns", "pilares estructurales", Modelo, true, "Sí: pilares nativos con su sección, su giro y su inclinación; los de perfil, como Forma."),
        new("OST_StructuralFraming", "vigas", Modelo, true, "Sí: vigas nativas a la cota de Revit con su justificación; las de perfil, como Forma."),
        new("OST_StructuralFoundation", "cimentaciones", Modelo, true, "Sí: zapatas aisladas como pilar corto; corridas y losas de cimentación, como losa."),
        new("OST_Rebar", "armaduras de acero", Modelo, true, "Sí: cada juego de varillas con su forma, sus ganchos y su sitio, como objeto IFC en la capa «Estructura - Armaduras», con su diámetro, cantidad, largo y peso como propiedades. Archicad no tiene armado editable."),
        new("OST_Stairs", "escaleras", Modelo, true, "Sí: cada tramo recto como escalera de Archicad con sus peldaños; los descansos como losas; las curvas o compensadas, como Forma."),
        new("OST_StairsRailing", "barandillas", Modelo, true, "Sí: como Forma con su cuerpo exacto, o como objeto IFC si lo marcas en el paso 3 (Archicad no crea barandillas desde fuera)."),
        new("OST_Rooms", "habitaciones", Modelo, true, "Sí: como zona con su nombre, número y contorno por la cara de acabado; el área se compara con la de Revit."),
        new("OST_Toposolid", "terreno", Modelo, true, "Sí: como malla de Archicad con el contorno y los puntos de cota de su cara superior, y su espesor."),
        new("OST_Topography", "superficies topográficas antiguas", Modelo, true, "Sí: como malla de Archicad con sus puntos."),
        new("OST_Furniture", "mobiliario", Modelo, true, "Sí: como objeto de la biblioteca de Archicad si tiene mapeo; si no, como Forma con su cuerpo exacto."),
        new("OST_PlumbingFixtures", "aparatos sanitarios", Modelo, true, "Sí: como objeto de la biblioteca de Archicad si tiene mapeo; si no, como Forma con su cuerpo exacto."),
        new("OST_GenericModel", "modelos genéricos", Modelo, true, "Sí: como Forma con su cuerpo exacto (los in situ también); como objeto si tiene mapeo."),
        new("OST_LightingFixtures", "luminarias", Modelo, true, Familia),
        new("OST_LightingDevices", "interruptores", Modelo, true, Familia),
        new("OST_ElectricalFixtures", "tomacorrientes y aparatos eléctricos", Modelo, true, Familia),
        new("OST_ElectricalEquipment", "tableros y equipos eléctricos", Modelo, true, Familia),
        new("OST_CommunicationDevices", "dispositivos de comunicación", Modelo, true, Familia),
        new("OST_DataDevices", "puntos de datos", Modelo, true, Familia),
        new("OST_FireAlarmDevices", "dispositivos de alarma de incendio", Modelo, true, Familia),
        new("OST_SecurityDevices", "dispositivos de seguridad", Modelo, true, Familia),
        new("OST_TelephoneDevices", "teléfonos", Modelo, true, Familia),
        new("OST_NurseCallDevices", "llamadores de enfermería", Modelo, true, Familia),
        new("OST_Sprinklers", "rociadores", Modelo, true, Familia),
        new("OST_PlumbingEquipment", "equipos de fontanería", Modelo, true, Familia),
        new("OST_SpecialityEquipment", "equipos especializados", Modelo, true, Familia),
        new("OST_Casework", "mobiliario fijo", Modelo, true, Familia),
        new("OST_Entourage", "entorno", Modelo, true, Familia),
        new("OST_Planting", "vegetación", Modelo, true, Familia),
        new("OST_PipeCurves", "tuberías", Modelo, true, Mep),
        new("OST_FlexPipeCurves", "tuberías flexibles", Modelo, true, Mep),
        new("OST_PipeFitting", "uniones de tubería", Modelo, true, Mep),
        new("OST_PipeAccessory", "accesorios de tubería", Modelo, true, Mep),
        new("OST_DuctCurves", "conductos", Modelo, true, Mep),
        new("OST_FlexDuctCurves", "conductos flexibles", Modelo, true, Mep),
        new("OST_DuctFitting", "uniones de conducto", Modelo, true, Mep),
        new("OST_DuctAccessory", "accesorios de conducto", Modelo, true, Mep),
        new("OST_DuctTerminal", "rejillas y difusores", Modelo, true, Mep),
        new("OST_MechanicalEquipment", "equipos mecánicos", Modelo, true, Mep),
        new("OST_CableTray", "bandejas de cables", Modelo, true, Mep),
        new("OST_Conduit", "tubos eléctricos", Modelo, true, Mep),
        new("OST_ConduitFitting", "uniones de tubo eléctrico", Modelo, true, Mep),
        new("OST_CableTrayFitting", "uniones de bandeja", Modelo, true, Mep),
        new("OST_SWallRectOpening", "huecos en muro", Modelo, true, "Sí: huecos en su muro."),
        new("OST_ShaftOpening", "huecos de patinillo", Modelo, true, "Sí: recortados en las losas que atraviesan."),
        new("OST_FloorOpening", "huecos en suelo", Modelo, true, "Sí: recortados en su losa."),
        new(Vinculos.Clave, "modelos vinculados", Modelo, true, "Sí: cada vínculo de Revit cargado se importa en su propio archivo de Archicad y se coloca en el tuyo como módulo vinculado, en su sitio."),
        new("VISTAS", "vistas", VistasYPlanos, true, "Sí: plantas, secciones y alzados en el Mapa de Vistas de Archicad con su nombre y escala; vistas de dibujo y leyendas como hojas de trabajo. Con sus textos, etiquetas, líneas de detalle y regiones rellenas. Las 3D y las cotas no."),
        new("OST_Sheets", "planos", VistasYPlanos, true, "Sí: cada hoja como Plano de Archicad en el subconjunto «Revit», con su número, nombre, tamaño, el Plano Maestro de su tamaño y sus vistas colocadas en el mismo sitio y escala. Las tablas colocadas llegan con las tablas, y las revisiones como tabla en la esquina del plano."),
        new("OST_Schedules", "tablas de planificación", Tablas, true, "Sí: cada tabla como copia dibujada en 2D en una hoja de trabajo «Tabla - <nombre>», colocada en su plano donde estaba en Revit. Archicad no deja crear Listados desde fuera; los datos de cada elemento llegan como propiedades."),
        new("DATOS", "información del proyecto, ubicación y niveles", Datos, true, "Sí: se exporta siempre, y los parámetros de la lista blanca (config/parameters_whitelist.json) van como propiedades."),
    ];

    /// <summary>Perfiles guardados del paso 1 → grupos que marcan.</summary>
    public static readonly IReadOnlyDictionary<string, string[]> Perfiles = new Dictionary<string, string[]>
    {
        ["Solo modelo"] = [Modelo, Datos],
        ["Modelo + planos"] = [Modelo, VistasYPlanos, Datos],
        ["Todo"] = [Modelo, VistasYPlanos, Tablas, Datos],
    };

    public const string PerfilPorDefecto = "Solo modelo";

    public static CategoriaCatalogo? Buscar(string clave) => Categorias.FirstOrDefault(c => c.Clave == clave);

    /// <summary>Tipo de elemento de Archicad cuyos favoritos sirven para una categoría de Revit.</summary>
    public static string? TipoArchicad(string categoria) => categoria switch
    {
        "OST_Walls" => "Wall",
        "OST_Doors" => "Door",
        "OST_Windows" => "Window",
        "OST_Floors" or "OST_Ceilings" or "OST_StructuralFoundation" => "Slab",
        "OST_Roofs" => "Roof",
        "OST_Columns" or "OST_StructuralColumns" => "Column",
        "OST_StructuralFraming" => "Beam",
        "OST_Stairs" => "Stair",
        "OST_StairsRailing" => "Railing",
        "OST_Rooms" => "Zone",
        _ => null,
    };

    /// <summary>"312 muros", "1 muro" no: el catálogo está en plural, así que "1 muros" se evita escribiendo "muros: 1".</summary>
    public static string Conteo(int n, string nombre) => n == 1 ? $"{nombre}: 1" : $"{n} {nombre}";
}
