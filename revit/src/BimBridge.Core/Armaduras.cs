using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>Varillas iguales de un conjunto: el eje de la primera y cuánto se desplaza cada una (m).</summary>
public sealed record FormaVarilla(IReadOnlyList<Punto3> Puntos, IReadOnlyList<Punto3> Desplazamientos);

/// <summary>Un conjunto de varillas de Revit (Rebar, RebarInSystem o contenedor), en el origen del paquete.</summary>
public sealed record ArmaduraExportada
{
    public required string UniqueId { get; init; }
    public long ElementId { get; init; }
    public string? NombreTipo { get; init; }
    public string? Forma { get; init; }
    public bool EsEstribo { get; init; }
    /// <summary>Diámetro nominal, m.</summary>
    public required double Diametro { get; init; }
    public required IReadOnlyList<FormaVarilla> Varillas { get; init; }
    public double LargoTotal { get; init; }
    public string? ElementoArmado { get; init; }
    /// <summary>Lo que lee el usuario: «Pilar 30 x 30 · C1».</summary>
    public string? NombreElementoArmado { get; init; }
    public string? Marca { get; init; }
    public string? Comentarios { get; init; }

    public int Cantidad => Varillas.Sum(v => v.Desplazamientos.Count);

    /// <summary>kg: acero de 7850 kg/m³ con el diámetro nominal.</summary>
    public double Peso => LargoTotal * Math.PI / 4 * Diametro * Diametro * 7850;
}

/// <summary>
/// Armaduras de acero (elements.rebars). Viaja el eje de cada varilla; la importación hace con él un IFC propio, porque
/// Archicad no tiene armado nativo. Sirve igual para modelos vinculados, que el IFC de Revit no cubre.
/// </summary>
public static class Armaduras
{
    public const string Lista = "rebars";
    public const string Categoria = "OST_Rebar";

    /// <summary>Dos varillas son iguales si sus puntos difieren en menos de esto tras desplazarlas (0,1 mm).</summary>
    private const double Igual = 1e-4;

    /// <summary>Tramos rectos en que se parte un doblez: de 22,5° como mucho.</summary>
    public static int Tramos(double angulo) => Math.Max(2, (int)Math.Ceiling(Math.Abs(angulo) / (Math.PI / 8) - 1e-9));

    /// <summary>Quita puntos repetidos y los que caen en medio de una recta. Lista vacía si no queda varilla.</summary>
    public static IReadOnlyList<Punto3> Limpiar(IEnumerable<Punto3> puntos)
    {
        var salida = new List<Punto3>();
        foreach (var p in puntos)
        {
            if (salida.Count > 0 && Distancia(salida[^1], p) < Igual) continue;
            if (salida.Count > 1 && EnRecta(salida[^2], salida[^1], p)) salida.RemoveAt(salida.Count - 1);
            salida.Add(p);
        }
        return salida.Count > 1 ? salida : [];
    }

    /// <summary>Junta las varillas que son la misma desplazada: un juego de 100 estribos es una forma con 100 sitios.</summary>
    public static IReadOnlyList<FormaVarilla> Agrupar(IEnumerable<IReadOnlyList<Punto3>> varillas)
    {
        var formas = new List<(IReadOnlyList<Punto3> Puntos, List<Punto3> Sitios)>();
        foreach (var v in varillas)
        {
            if (v.Count < 2) continue;
            // La última forma es casi siempre la buena; en un juego de largos distintos cada varilla es una forma.
            var i = formas.FindLastIndex(f => Desplazada(f.Puntos, v));
            if (i < 0) formas.Add((v, [new Punto3(0, 0, 0)]));
            else formas[i].Sitios.Add(Resta(v[0], formas[i].Puntos[0]));
        }
        return formas.Select(f => new FormaVarilla(f.Puntos, f.Sitios)).ToList();
    }

    private static Punto3 Resta(Punto3 a, Punto3 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);

    private static double Distancia(Punto3 a, Punto3 b)
    {
        var d = Resta(a, b);
        return Math.Sqrt(d.X * d.X + d.Y * d.Y + d.Z * d.Z);
    }

    private static bool EnRecta(Punto3 a, Punto3 b, Punto3 c) => Distancia(a, b) + Distancia(b, c) - Distancia(a, c) < 1e-7;

    private static bool Desplazada(IReadOnlyList<Punto3> a, IReadOnlyList<Punto3> b)
    {
        if (a.Count != b.Count) return false;
        var d = Resta(b[0], a[0]);
        for (var i = 1; i < a.Count; i++)
            if (Distancia(Resta(b[i], a[i]), d) > Igual) return false;
        return true;
    }

    /// <summary>Pone `elements.rebars` en el modelo.</summary>
    public static void Anadir(JsonObject modelo, IReadOnlyList<ArmaduraExportada> armaduras)
    {
        if (armaduras.Count == 0 || modelo["elements"] is not JsonObject lista) return;
        lista[Lista] = new JsonArray(armaduras.Select(a => (JsonNode)Elemento(a)).ToArray());
    }

    private static JsonObject Elemento(ArmaduraExportada a)
    {
        var e = new JsonObject
        {
            ["uniqueId"] = a.UniqueId, ["elementId"] = a.ElementId, ["category"] = Categoria, ["route"] = "H",
            ["diameter"] = M(a.Diametro), ["style"] = a.EsEstribo ? "stirrupTie" : "standard",
            ["bars"] = new JsonArray(a.Varillas.Select(v => (JsonNode)new JsonObject
            {
                ["points"] = Ternas(v.Puntos), ["offsets"] = Ternas(v.Desplazamientos),
            }).ToArray()),
        };
        if (!string.IsNullOrWhiteSpace(a.NombreTipo)) e["typeName"] = a.NombreTipo;
        if (a.LargoTotal > 0) e["totalLength"] = M(a.LargoTotal);
        if (a.Forma is not null) e["shapeName"] = a.Forma;
        if (a.ElementoArmado is not null) e["reinforcedElementUniqueId"] = a.ElementoArmado;
        if (!string.IsNullOrWhiteSpace(a.Marca)) e["mark"] = a.Marca;
        if (!string.IsNullOrWhiteSpace(a.Comentarios)) e["comments"] = a.Comentarios;
        return e;
    }

    private static JsonArray Ternas(IEnumerable<Punto3> puntos) =>
        new(puntos.Select(p => (JsonNode)new JsonArray(M(p.X), M(p.Y), M(p.Z))).ToArray());

    private static double M(double x) => Math.Round(x, 6) + 0.0;

    /// <summary>
    /// Lo que un arquitecto mira en una varilla, como propiedades de Archicad: así se puede listar el acero allí. El
    /// peso lleva el nombre del dato que escribe la planilla de hierros de Revit.
    /// </summary>
    public static ParametrosExportados Datos(IReadOnlyList<ArmaduraExportada> armaduras)
    {
        if (armaduras.Count == 0) return ParametrosExportados.Vacio;
        const string numero = "autodesk.spec.aec:number-2.0.0", entero = "autodesk.spec:spec.int64-2.0.0",
            texto = "autodesk.spec:spec.string-2.0.0", largo = "autodesk.spec.aec:length-2.0.0";
        var valores = armaduras.ToDictionary(a => a.UniqueId, a =>
        {
            var v = new Dictionary<string, object?>
            {
                ["Diámetro de varilla (mm)"] = Math.Round(a.Diametro * 1000, 1), ["Cantidad de varillas"] = a.Cantidad,
                ["Largo total de acero"] = Math.Round(a.LargoTotal, 3), ["Peso de acero (kg)"] = Math.Round(a.Peso, 2),
            };
            if (a.NombreElementoArmado is not null) v["Elemento armado"] = a.NombreElementoArmado;
            if (a.Forma is not null) v["Forma de varilla"] = a.Forma;
            return (IReadOnlyDictionary<string, object?>)v;
        });
        return new ParametrosExportados(valores,
        [
            new("Diámetro de varilla (mm)", numero, "Double", "", true), new("Cantidad de varillas", entero, "Integer", "", true),
            new("Largo total de acero", largo, "Double", "m", true), new("Peso de acero (kg)", numero, "Double", "", true),
            new("Elemento armado", texto, "String", "", true), new("Forma de varilla", texto, "String", "", true),
        ]);
    }
}
