namespace BimBridge.Core;

/// <summary>Nivel de Revit ya convertido a metros y al origen elegido.</summary>
public sealed record NivelExportado(string UniqueId, string Nombre, double Cota, bool EsPlantaDeEdificio);

public static class Pisos
{
    /// <summary>
    /// Ordena por cota y devuelve los avisos que el usuario debe ver: nombres repetidos o
    /// dos plantas de edificio a la misma cota (Archicad no admite ninguno de los dos).
    /// </summary>
    public static (IReadOnlyList<NivelExportado> Niveles, IReadOnlyList<string> Avisos) Preparar(IEnumerable<NivelExportado> niveles)
    {
        var ordenados = niveles.OrderBy(n => n.Cota).ThenBy(n => n.Nombre, StringComparer.Ordinal).ToList();
        var avisos = new List<string>();
        var plantas = ordenados.Where(n => n.EsPlantaDeEdificio).ToList();
        if (plantas.Count == 0)
        {
            avisos.Add("Ningún nivel está marcado como planta de edificio: Archicad no recibirá pisos.");
        }
        foreach (var repetido in plantas.GroupBy(n => n.Nombre.Trim(), StringComparer.OrdinalIgnoreCase).Where(g => g.Count() > 1))
        {
            avisos.Add($"Hay {repetido.Count()} plantas de edificio llamadas \"{repetido.Key}\".");
        }
        for (var i = 1; i < plantas.Count; i++)
        {
            if (plantas[i].Cota - plantas[i - 1].Cota < 0.001)
            {
                avisos.Add($"\"{plantas[i - 1].Nombre}\" y \"{plantas[i].Nombre}\" están a la misma cota.");
            }
        }
        return (ordenados, avisos);
    }
}
