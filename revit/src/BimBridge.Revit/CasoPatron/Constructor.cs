using Autodesk.Revit.DB;

namespace BimBridge.Revit.CasoPatron;

/// <summary>
/// Construye el Caso Patrón (caso_patron/especificacion.md) en el documento activo.
/// Cada paso va en su propia transacción: si uno falla se deshace solo ese paso, se anota
/// el motivo y se sigue con el resto. Una segunda ejecución salta lo que ya existe.
/// </summary>
internal static class Constructor
{
    /// <summary>Lo que la API de Revit no permite crear o que depende de familias que no trae la plantilla.</summary>
    internal static readonly string[] AMano =
    {
        "Opciones de diseño \"A - Cama al norte\" (principal) y \"B - Cama al este\", con la cama en la A.",
        "Vínculo \"Caso Patron - Estructura vecina.rvt\" desplazado 30 m en X.",
        "Mobiliario (mesa 160 × 80, silla, sofá a 45°, cama a 90°, inodoro), el grupo \"Mesa con silla\" y la jardinera in situ.",
        "Cubierta por extrusión en Planta 1.",
        "Leyenda de muros, cota de 12 m, cota de nivel y nota clave en la planta baja.",
        "Campo calculado \"Superficie de paso = Ancho × Altura\" en la tabla de puertas.",
    };

    internal static Contexto Construir(Document doc)
    {
        var cx = new Contexto(doc);
        // PropiaTransaccion = false: el paso abre las suyas (las escaleras usan StairsEditScope,
        // que no puede ir dentro de otra transacción).
        var pasos = new (string Nombre, Action<Contexto> Accion, bool PropiaTransaccion)[]
        {
            ("Ubicación y norte", Pasos.Ubicacion, true),
            ("Niveles", Pasos.Niveles, true),
            ("Materiales y tipos", Pasos.Tipos, true),
            ("Muros", Pasos.Muros, true),
            ("Puertas y ventanas", Pasos.PuertasYVentanas, true),
            ("Huecos", Pasos.Huecos, true),
            ("Losas y techo", Pasos.LosasYTecho, true),
            ("Cubiertas", Pasos.Cubiertas, true),
            ("Muro unido a la cubierta", Pasos.MuroUnido, true),
            ("Pilares y vigas", Pasos.Estructura, true),
            ("Escaleras y barandilla", Pasos.Escaleras, false),
            ("Habitaciones", Pasos.Habitaciones, true),
            ("Toposólido", Pasos.Toposolido, true),
            ("Tuberías y conductos", Pasos.Instalaciones, true),
            ("Vistas", Pasos.Vistas, true),
            ("Anotaciones", Pasos.Anotaciones, true),
            ("Tablas", Pasos.Tablas, true),
            ("Hojas y revisiones", Pasos.Hojas, true),
        };
        foreach (var (nombre, accion, propia) in pasos)
        {
            Ejecutar(cx, nombre, accion, propia);
        }
        return cx;
    }

    /// <summary>
    /// Solo las tuberías y conductos de prueba, para un Caso Patrón ya construido (y quizá retocado a mano): no vuelve a
    /// pasar por muros, vistas ni hojas.
    /// </summary>
    internal static Contexto ConstruirInstalaciones(Document doc)
    {
        var cx = new Contexto(doc);
        foreach (var nivel in new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>())
        {
            cx.Niveles[nivel.Name] = nivel;
        }
        Ejecutar(cx, "Tuberías y conductos", Pasos.Instalaciones, true);
        return cx;
    }

    private static void Ejecutar(Contexto cx, string nombre, Action<Contexto> accion, bool propiaTransaccion)
    {
        using var t = propiaTransaccion ? new Transaction(cx.Doc, $"Caso Patrón · {nombre}") : null;
        if (t is not null)
        {
            var opciones = t.GetFailureHandlingOptions();
            opciones.SetFailuresPreprocessor(new AvisosAlRegistro(cx, nombre));
            t.SetFailureHandlingOptions(opciones);
            t.Start();
        }
        var avisosAntes = cx.Avisos.Count;
        string? error = null;
        try
        {
            accion(cx);
        }
        catch (PasoImposible ex)
        {
            error = $"no se hizo porque {ex.Message}.";
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException ex)
        {
            error = Describir(ex);
        }
        catch (ArgumentException ex)
        {
            error = Describir(ex);
        }
        catch (InvalidOperationException ex)
        {
            error = Describir(ex);
        }

        if (error is not null)
        {
            if (t?.GetStatus() == TransactionStatus.Started)
            {
                t.RollBack();
            }
            cx.Errores.Add($"{nombre}: {error}");
            return;
        }
        var estado = t?.Commit() ?? TransactionStatus.Committed;
        if (estado == TransactionStatus.Committed)
        {
            cx.Hecho.Add(cx.Avisos.Count > avisosAntes ? $"{nombre} (con avisos)" : nombre);
        }
        else
        {
            cx.Errores.Add($"{nombre}: Revit no aceptó los cambios ({estado}).");
        }
    }

    /// <summary>Mensaje con el tipo de error y el método de la API que lo lanzó, para poder corregirlo a distancia.</summary>
    private static string Describir(Exception ex) =>
        $"{ex.Message} [{ex.GetType().Name} en {ex.TargetSite?.DeclaringType?.Name}.{ex.TargetSite?.Name}]";

    /// <summary>Los avisos de Revit (no los errores) se anotan en el registro y se descartan para no frenar al usuario.</summary>
    internal sealed class AvisosAlRegistro(Contexto cx, string paso) : IFailuresPreprocessor
    {
        public FailureProcessingResult PreprocessFailures(FailuresAccessor accesor)
        {
            foreach (var fallo in accesor.GetFailureMessages())
            {
                if (fallo.GetSeverity() == FailureSeverity.Warning)
                {
                    cx.Avisos.Add($"{paso}: {fallo.GetDescriptionText()}");
                    accesor.DeleteWarning(fallo);
                }
            }
            return FailureProcessingResult.Continue;
        }
    }
}
