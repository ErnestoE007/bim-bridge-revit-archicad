using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>
/// Hoja de Revit tal como va en sheets.json: coordenadas de hoja en metros con el origen en la esquina inferior
/// izquierda del cajetín (la del Plano de Archicad).
/// </summary>
public sealed record HojaExportada
{
    public required string UniqueId { get; init; }
    public required string Numero { get; init; }
    public required string Nombre { get; init; }
    public IReadOnlyList<string> Carpetas { get; init; } = [];
    public CajetinExportado? Cajetin { get; init; }
    public IReadOnlyDictionary<string, object?> Parametros { get; init; } = new Dictionary<string, object?>();
    public IReadOnlyList<VistaColocada> Vistas { get; init; } = [];
    public IReadOnlyList<TablaColocada> Tablas { get; init; } = [];
    public IReadOnlyList<RevisionExportada> Revisiones { get; init; } = [];

    /// <summary>Dónde muestra el cajetín su tabla de revisiones (si la tiene).</summary>
    public TablaColocada? TablaRevisiones { get; init; }
}

public sealed record CajetinExportado(string Familia, string Tipo, double Ancho, double Alto);

/// <summary>
/// Vista colocada en la hoja. <see cref="OrigenVista"/> es dónde cae en la hoja el origen del plano 2D de la vista
/// (el mismo que usan las anotaciones: x, y del modelo en planta; distancia por la derecha y cota en un corte; sus
/// propias x, y en una vista de dibujo). Con eso y el marco Archicad coloca el dibujo exacto (P18).
/// </summary>
public sealed record VistaColocada(string UniqueId, string VistaUniqueId, Punto2 Centro, Punto2 Min, Punto2 Max,
    string Rotacion, string? NumeroDetalle, string? Titulo, Punto2? OrigenVista, double? Angulo);

/// <summary>Tabla colocada en la hoja: su punto (esquina superior izquierda) y, si Revit la sabe, su caja.</summary>
public sealed record TablaColocada(string UniqueId, string TablaUniqueId, Punto2 Punto, Punto2? Min = null, Punto2? Max = null);

public sealed record RevisionExportada(int Secuencia, string Numero, string Fecha, string Descripcion, string? EmitidaPor,
    string? EmitidaA);

/// <summary>Ajuste afín de tres puntos: del plano 2D de una vista a la hoja.</summary>
public static class AjusteHoja
{
    /// <summary>
    /// Con tres puntos no alineados del plano 2D de la vista y dónde caen en la hoja, devuelve dónde cae el origen
    /// de la vista, el giro del dibujo (rad) y su escala en la hoja (metros de papel por metro de modelo).
    /// </summary>
    public static (Punto2 Origen, double Giro, double Escala) Resolver(
        (Punto2 Vista, Punto2 Hoja) a, (Punto2 Vista, Punto2 Hoja) b, (Punto2 Vista, Punto2 Hoja) c)
    {
        // hoja = M·vista + t. Se resuelve M con las diferencias respecto a «a».
        double u1 = b.Vista.X - a.Vista.X, v1 = b.Vista.Y - a.Vista.Y;
        double u2 = c.Vista.X - a.Vista.X, v2 = c.Vista.Y - a.Vista.Y;
        double x1 = b.Hoja.X - a.Hoja.X, y1 = b.Hoja.Y - a.Hoja.Y;
        double x2 = c.Hoja.X - a.Hoja.X, y2 = c.Hoja.Y - a.Hoja.Y;
        var det = u1 * v2 - u2 * v1;
        if (Math.Abs(det) < 1e-12) throw new ArgumentException("Los tres puntos de la vista están alineados.");
        var m11 = (x1 * v2 - x2 * v1) / det;
        var m12 = (u1 * x2 - u2 * x1) / det;
        var m21 = (y1 * v2 - y2 * v1) / det;
        var m22 = (u1 * y2 - u2 * y1) / det;
        var origen = new Punto2(a.Hoja.X - (m11 * a.Vista.X + m12 * a.Vista.Y), a.Hoja.Y - (m21 * a.Vista.X + m22 * a.Vista.Y));
        return (origen, Angulos.Normalizar(Math.Atan2(m21, m11)), Math.Sqrt(m11 * m11 + m21 * m21));
    }
}

public static class PaqueteHojas
{
    public const string Archivo = "sheets.json";

    public static JsonObject Documento(IReadOnlyList<HojaExportada> hojas) => new()
    {
        ["schemaVersion"] = "4.0.0",
        ["sheets"] = new JsonArray(hojas.Select(h => (JsonNode)Hoja(h)).ToArray()),
    };

    public static JsonObject Hoja(HojaExportada h)
    {
        var e = new JsonObject
        {
            ["uniqueId"] = h.UniqueId,
            ["number"] = h.Numero,
            ["name"] = string.IsNullOrWhiteSpace(h.Nombre) ? h.Numero : h.Nombre,
            ["browserFolders"] = new JsonArray(h.Carpetas.Select(c => (JsonNode)c).ToArray()),
            ["titleBlock"] = h.Cajetin is { } t
                ? new JsonObject { ["familyName"] = t.Familia, ["typeName"] = t.Tipo, ["width"] = M(t.Ancho), ["height"] = M(t.Alto) }
                : null,
        };
        if (h.Parametros.Count > 0)
        {
            var p = new JsonObject();
            foreach (var (k, v) in h.Parametros) p[k] = JsonValue.Create(v);
            e["parameters"] = p;
        }
        e["viewports"] = new JsonArray(h.Vistas.Select(v => (JsonNode)Vista(v)).ToArray());
        if (h.Tablas.Count > 0)
        {
            e["schedules"] = new JsonArray(h.Tablas.Select(t =>
            {
                var o = new JsonObject { ["uniqueId"] = t.UniqueId, ["scheduleUniqueId"] = t.TablaUniqueId, ["point"] = Punto(t.Punto) };
                if (t.Min is { } mn && t.Max is { } mx) o["outline"] = new JsonObject { ["min"] = Punto(mn), ["max"] = Punto(mx) };
                return (JsonNode)o;
            }).ToArray());
        }
        if (h.Revisiones.Count > 0)
        {
            e["revisions"] = new JsonArray(h.Revisiones.Select(r =>
            {
                var o = new JsonObject
                {
                    ["sequence"] = r.Secuencia, ["number"] = r.Numero, ["date"] = r.Fecha, ["description"] = r.Descripcion,
                };
                if (!string.IsNullOrWhiteSpace(r.EmitidaPor)) o["issuedBy"] = r.EmitidaPor;
                if (!string.IsNullOrWhiteSpace(r.EmitidaA)) o["issuedTo"] = r.EmitidaA;
                return (JsonNode)o;
            }).ToArray());
        }
        if (h.TablaRevisiones is { } tr)
        {
            var o = new JsonObject { ["point"] = Punto(tr.Punto) };
            if (tr.Min is { } mn && tr.Max is { } mx) o["outline"] = new JsonObject { ["min"] = Punto(mn), ["max"] = Punto(mx) };
            e["revisionSchedule"] = o;
        }
        return e;
    }

    private static JsonObject Vista(VistaColocada v)
    {
        var e = new JsonObject
        {
            ["uniqueId"] = v.UniqueId,
            ["viewUniqueId"] = v.VistaUniqueId,
            ["center"] = Punto(v.Centro),
            ["outline"] = new JsonObject { ["min"] = Punto(v.Min), ["max"] = Punto(v.Max) },
            ["rotation"] = v.Rotacion,
        };
        if (!string.IsNullOrWhiteSpace(v.NumeroDetalle)) e["detailNumber"] = v.NumeroDetalle;
        if (!string.IsNullOrWhiteSpace(v.Titulo)) e["title"] = v.Titulo;
        if (v.OrigenVista is { } o) e["viewOrigin"] = Punto(o);
        if (v.Angulo is { } a) e["angle"] = Math.Round(a, 9) + 0.0;
        return e;
    }

    private static JsonObject Punto(Punto2 p) => new() { ["x"] = M(p.X), ["y"] = M(p.Y) };

    private static double M(double x) => Math.Round(x, 6) + 0.0;
}
