using Autodesk.Revit.DB;
using BimBridge.Core;

namespace BimBridge.Revit.Exportacion;

/// <summary>
/// Fase 2: lee de Revit la información del proyecto, la ubicación y los niveles, en metros
/// y respecto al origen que elige el usuario.
/// </summary>
public static class ExportadorProyecto
{
    /// <param name="Marco">Paso de coordenadas internas al origen elegido, para el resto de elementos.</param>
    public sealed record Resultado(DatosProyecto Datos, IReadOnlyList<string> Avisos, MarcoOrigen Marco);

    /// <param name="marcoVinculo">Para un modelo vinculado: el marco del anfitrión compuesto con el vínculo.</param>
    public static Resultado Leer(Document doc, OrigenCoordenadas origen, MarcoOrigen? marcoVinculo = null)
    {
        var avisos = new List<string>();

        // Coordenadas compartidas: la transformación total lleva de compartidas a internas.
        var compartidas = doc.ActiveProjectLocation.GetTotalTransform();
        var marco = marcoVinculo ?? Marco(doc, origen, compartidas);

        // Norte real: el eje +Y compartido, expresado en ejes de proyecto (internos).
        var norte = compartidas.OfVector(XYZ.BasisY);
        var anguloNorte = Angulos.NorteReal(norte.X, norte.Y);

        // Cota del origen elegido en coordenadas compartidas.
        var origenInterno = new XYZ(
            UnitUtils.ConvertToInternalUnits(marco.Origen.X, UnitTypeId.Meters),
            UnitUtils.ConvertToInternalUnits(marco.Origen.Y, UnitTypeId.Meters),
            UnitUtils.ConvertToInternalUnits(marco.Origen.Z, UnitTypeId.Meters));
        var elevacion = Unidades.Metros(compartidas.Inverse.OfPoint(origenInterno).Z);

        var sitio = doc.SiteLocation;
        var niveles = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>()
            .Select(n => new NivelExportado(
                n.UniqueId,
                n.Name,
                marco.Cota(Unidades.Metros(n.ProjectElevation)),
                n.get_Parameter(BuiltInParameter.LEVEL_IS_BUILDING_STORY)?.AsInteger() == 1));
        var (ordenados, avisosNiveles) = Pisos.Preparar(niveles);
        avisos.AddRange(avisosNiveles);

        avisos.AddRange(PuntosLejanos(doc, marco));

        var datos = new DatosProyecto
        {
            Informacion = Informacion(doc.ProjectInformation),
            Origen = origen,
            OrigenEnInterno = marco.Origen,
            AnguloNorteReal = anguloNorte,
            Latitud = sitio is null ? null : Angulos.Grados(sitio.Latitude),
            Longitud = sitio is null ? null : Angulos.Grados(sitio.Longitude),
            Elevacion = elevacion,
            Lugar = sitio?.PlaceName,
            ZonaHoraria = sitio?.TimeZone,
            Niveles = ordenados,
        };
        return new Resultado(datos, avisos, marco);
    }

    private static MarcoOrigen Marco(Document doc, OrigenCoordenadas origen, Transform compartidas) => origen switch
    {
        // El punto base de proyecto solo se desplaza: sus ejes son los internos.
        OrigenCoordenadas.ProjectBasePoint => new MarcoOrigen(Unidades.Metros(BasePoint.GetProjectBasePoint(doc).Position), 0),
        // El punto de reconocimiento es el origen de las coordenadas compartidas, girado con ellas.
        OrigenCoordenadas.SurveyPoint => new MarcoOrigen(
            Unidades.Metros(compartidas.Origin),
            Math.Atan2(compartidas.BasisX.Y, compartidas.BasisX.X)),
        _ => MarcoOrigen.Identidad,
    };

    /// <summary>Avisa si el origen interno o el punto base de proyecto quedan a más de 10 km del origen elegido.</summary>
    private static IEnumerable<string> PuntosLejanos(Document doc, MarcoOrigen marco)
    {
        var puntos = new (string Nombre, XYZ Posicion)[]
        {
            ("El origen interno", XYZ.Zero),
            ("El punto base de proyecto", BasePoint.GetProjectBasePoint(doc).Position),
        };
        foreach (var (nombre, posicion) in puntos)
        {
            var p = marco.Punto(Unidades.Metros(posicion));
            if (MarcoOrigen.EstaLejos(p))
            {
                yield return $"{nombre} está a {Math.Sqrt(p.X * p.X + p.Y * p.Y) / 1000:0.0} km del origen elegido: " +
                    "Archicad pierde precisión tan lejos. Elige otro origen o acerca el modelo.";
            }
        }
    }

    private static Dictionary<string, string> Informacion(ProjectInfo info)
    {
        // Revit trae textos de ejemplo ("Fecha de emisión", "Introduzca la dirección aquí"): no son datos.
        string Valor(string? valor, BuiltInParameter parametro) =>
            TextosDeEjemplo.Limpiar(valor, info.get_Parameter(parametro)?.Definition?.Name);

        return new()
        {
            ["name"] = Valor(info.Name, BuiltInParameter.PROJECT_NAME),
            ["number"] = Valor(info.Number, BuiltInParameter.PROJECT_NUMBER),
            ["clientName"] = Valor(info.ClientName, BuiltInParameter.CLIENT_NAME),
            ["address"] = Valor(info.Address, BuiltInParameter.PROJECT_ADDRESS),
            ["status"] = Valor(info.Status, BuiltInParameter.PROJECT_STATUS),
            ["issueDate"] = Valor(info.IssueDate, BuiltInParameter.PROJECT_ISSUE_DATE),
            ["author"] = Valor(info.Author, BuiltInParameter.PROJECT_AUTHOR),
            ["organizationName"] = Valor(info.OrganizationName, BuiltInParameter.PROJECT_ORGANIZATION_NAME),
            ["buildingName"] = Valor(info.BuildingName, BuiltInParameter.PROJECT_BUILDING_NAME),
        };
    }
}
