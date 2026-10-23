namespace BimBridge.Core;

/// <summary>
/// Información del proyecto que Revit rellena con texto de ejemplo en sus plantillas. Si el valor es el
/// propio nombre del parámetro ("Fecha de emisión") o uno de estos textos, no es un dato y no se exporta.
/// </summary>
public static class TextosDeEjemplo
{
    private static readonly HashSet<string> Conocidos = new(StringComparer.OrdinalIgnoreCase)
    {
        "Introduzca la dirección aquí", "Enter address here", "Nombre del propietario", "Owner",
        "Fecha de emisión", "Issue Date", "Estado del proyecto", "Project Status",
        "Nombre del proyecto", "Project Name", "Número de proyecto", "Project Number",
    };

    public static string Limpiar(string? valor, string? nombreParametro)
    {
        var v = (valor ?? "").Trim();
        if (v.Length == 0 || Conocidos.Contains(v)) return "";
        return nombreParametro is not null && string.Equals(v, nombreParametro.Trim(), StringComparison.OrdinalIgnoreCase) ? "" : valor!;
    }
}
