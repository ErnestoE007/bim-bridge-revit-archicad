using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Mechanical;
using Autodesk.Revit.DB.Plumbing;
using static BimBridge.Revit.CasoPatron.U;

namespace BimBridge.Revit.CasoPatron;

/// <summary>
/// Tuberías y conductos de prueba en Planta baja: agua fría por el baño (un tramo horizontal y su montante), un desagüe
/// y dos conductos de impulsión en el estar. Tramos sueltos, sin uniones: la plantilla arquitectónica no trae codos.
/// </summary>
internal static partial class Pasos
{
    internal static void Instalaciones(Contexto cx)
    {
        var doc = cx.Doc;
        var pb = cx.Nivel("Planta baja");
        var tipoTubo = new FilteredElementCollector(doc).OfClass(typeof(PipeType)).FirstElementId();
        var sistemas = new FilteredElementCollector(doc).OfClass(typeof(PipingSystemType)).Cast<PipingSystemType>().ToList();
        if (tipoTubo == ElementId.InvalidElementId || sistemas.Count == 0)
        {
            throw new PasoImposible("el proyecto no tiene tipos de tubería ni sistemas de tuberías");
        }
        ElementId Sistema(MEPSystemClassification clase) =>
            (sistemas.FirstOrDefault(s => s.SystemClassification == clase) ?? sistemas[0]).Id;

        Tubo(cx, "tuberia-agua-fria", Sistema(MEPSystemClassification.DomesticColdWater), tipoTubo, pb, P(6.3, 0.3, 0.4), P(6.3, 3.7, 0.4), 0.025);
        Tubo(cx, "tuberia-montante", Sistema(MEPSystemClassification.DomesticColdWater), tipoTubo, pb, P(6.3, 3.7, 0.4), P(6.3, 3.7, 2.8), 0.025);
        Tubo(cx, "tuberia-desague", Sistema(MEPSystemClassification.Sanitary), tipoTubo, pb, P(7.6, 0.3, 0.15), P(7.6, 3.7, 0.15), 0.11);

        var tiposConducto = new FilteredElementCollector(doc).OfClass(typeof(DuctType)).Cast<DuctType>().ToList();
        var sistemasAire = new FilteredElementCollector(doc).OfClass(typeof(MechanicalSystemType)).Cast<MechanicalSystemType>().ToList();
        if (tiposConducto.Count == 0 || sistemasAire.Count == 0)
        {
            throw new PasoImposible("el proyecto no tiene tipos de conducto ni sistemas de climatización");
        }
        var impulsion = (sistemasAire.FirstOrDefault(s => s.SystemClassification == MEPSystemClassification.SupplyAir) ?? sistemasAire[0]).Id;
        var rectangular = tiposConducto.FirstOrDefault(t => t.Shape == ConnectorProfileType.Rectangular) ?? tiposConducto[0];
        var redondo = tiposConducto.FirstOrDefault(t => t.Shape == ConnectorProfileType.Round);
        Conducto(cx, "conducto-rectangular", impulsion, rectangular, pb, P(1.0, 6.5, 2.45), P(5.0, 6.5, 2.45), ancho: 0.4, alto: 0.3);
        if (redondo is not null)
        {
            Conducto(cx, "conducto-redondo", impulsion, redondo, pb, P(5.5, 6.0, 2.45), P(5.5, 4.6, 2.45), diametro: 0.25);
        }
        else
        {
            Conducto(cx, "conducto-redondo", impulsion, rectangular, pb, P(5.5, 6.0, 2.45), P(5.5, 4.6, 2.45), ancho: 0.25, alto: 0.25);
            cx.Avisos.Add("Tuberías y conductos: no hay tipo de conducto redondo; el segundo conducto es cuadrado de 25 × 25.");
        }
    }

    private static void Tubo(Contexto cx, string clave, ElementId sistema, ElementId tipo, Level nivel, XYZ a, XYZ b, double diametro)
    {
        if (cx.Existente(clave) is not null)
        {
            return;
        }
        var tubo = Pipe.Create(cx.Doc, sistema, tipo, nivel.Id, a, b);
        Medida(cx, clave, tubo, BuiltInParameter.RBS_PIPE_DIAMETER_PARAM, diametro);
        cx.Registrar(clave, tubo);
    }

    private static void Conducto(Contexto cx, string clave, ElementId sistema, DuctType tipo, Level nivel, XYZ a, XYZ b,
        double ancho = 0, double alto = 0, double diametro = 0)
    {
        if (cx.Existente(clave) is not null)
        {
            return;
        }
        var conducto = Duct.Create(cx.Doc, sistema, tipo.Id, nivel.Id, a, b);
        if (diametro > 0)
        {
            Medida(cx, clave, conducto, BuiltInParameter.RBS_CURVE_DIAMETER_PARAM, diametro);
        }
        else
        {
            Medida(cx, clave, conducto, BuiltInParameter.RBS_CURVE_WIDTH_PARAM, ancho);
            Medida(cx, clave, conducto, BuiltInParameter.RBS_CURVE_HEIGHT_PARAM, alto);
        }
        cx.Registrar(clave, conducto);
    }

    /// <summary>El tamaño depende de los segmentos que traiga la plantilla: si no lo acepta, se queda el suyo y se avisa.</summary>
    private static void Medida(Contexto cx, string clave, Element e, BuiltInParameter bip, double metros)
    {
        var p = e.get_Parameter(bip);
        try
        {
            if (p is null || p.IsReadOnly || !p.Set(M(metros)))
            {
                cx.Avisos.Add($"Tuberías y conductos ({clave}): no se pudo fijar la medida {metros:0.###} m.");
            }
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException ex)
        {
            cx.Avisos.Add($"Tuberías y conductos ({clave}): {ex.Message}");
        }
    }
}
