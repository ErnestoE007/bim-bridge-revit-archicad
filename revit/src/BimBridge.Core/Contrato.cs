namespace BimBridge.Core;

/// <summary>Constantes del contrato de datos .bimbridge (ver schema/v4).</summary>
public static class Contrato
{
    /// <summary>Versión del esquema que escribe este add-in en manifest.json.</summary>
    public const string VersionEsquema = "4.0.0";

    /// <summary>Unidades del contrato: siempre metros y radianes.</summary>
    public const string UnidadLongitud = "m";
    public const string UnidadAngulo = "rad";
}
