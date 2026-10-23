namespace BimBridge.Core;

/// <summary>Comprueba la versión mínima de Tapir que exige el plan (≥ 1.7.0).</summary>
public static class VersionTapir
{
    public static readonly Version Minima = new(1, 7, 0);

    public static bool EsCompatible(string? version) =>
        Version.TryParse(version, out var v) && v >= Minima;
}
