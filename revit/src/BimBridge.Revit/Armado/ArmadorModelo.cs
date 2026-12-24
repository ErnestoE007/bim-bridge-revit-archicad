using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Structure;
using BimBridge.Core.Interfaz;

namespace BimBridge.Revit.Armado;

/// <summary>Dibuja en una transacción todo lo marcado en la ventana. Un elemento que falla no estropea los demás.</summary>
public static class ArmadorModelo
{
    public sealed record Resultado(int Hechos, IReadOnlyList<string> Errores, IReadOnlyList<string> Avisos);

    public static Resultado Armar(Document doc, ArmadoModelo modelo, IReadOnlyList<ElementoParaArmar> elementos)
    {
        // Por referencia: dos tramos de una escalera pueden ser el mismo elemento de Revit.
        var porDatos = elementos.ToDictionary<ElementoParaArmar, ElementoLeido>(e => e.Datos, ReferenceEqualityComparer.Instance);
        var trabajos = modelo.Elegidas.SelectMany(x => x.Fila.Elementos.Where(x.Fila.SePuede)
            .Select(d => (Elemento: porDatos[d], x.Grupo.Reglas, Valores: x.Fila.Valores!))).ToList();
        var conAcero = trabajos.Select(t => t.Elemento.Datos.Id).Concat(elementos.Where(e => e.Datos.Valores is not null).Select(e => e.Datos.Id)).ToHashSet();

        var errores = new List<string>();
        var avisos = new AvisosArmado();
        var hechos = 0;
        using var t = new Transaction(doc, "Armar acero (BIM Bridge)");
        t.Start();
        t.SetFailureHandlingOptions(t.GetFailureHandlingOptions().SetFailuresPreprocessor(avisos).SetClearAfterRollback(true));
        var constructor = new ConstructorArmado(doc);
        foreach (var (e, reglas, valores) in trabajos)
        {
            // Sin acero en la columna de abajo no hay con qué empalmar: las varillas salen desde su base.
            var cuerpo = e.Datos.Cuerpo.SigueAbajo && !(e.Debajo is { } d && conAcero.Contains(d)) ? e.Datos.Cuerpo with { SigueAbajo = false } : e.Datos.Cuerpo;
            using var parte = new SubTransaction(doc);
            parte.Start();
            try
            {
                constructor.Armar(e, cuerpo, reglas, valores);
                // Sin esto, el fallo de un elemento sale mucho después y deja con largo 0 las varillas de todos los demás.
                doc.Regenerate();
                parte.Commit();
                hechos++;
            }
            catch (Exception ex) when (ex is Autodesk.Revit.Exceptions.ApplicationException or InvalidOperationException)
            {
                parte.RollBack();
                // Lo creado en la parte deshecha (tipos de varilla, ganchos) ya no existe.
                constructor.Olvidar();
                errores.Add($"{e.Datos.Clase.Titulo}, elemento {e.Datos.Id} ({e.Datos.Tipo}): {ex.Message}");
            }
        }
        if (hechos == 0) t.RollBack();
        else if (t.Commit() != TransactionStatus.Committed)
        {
            errores.Add("Revit deshizo todo el armado al terminar.");
            hechos = 0;
        }
        return new(hechos, errores, [.. avisos.Textos]);
    }

    /// <summary>Anota los avisos de Revit y los quita de en medio para que no salga una ventana por elemento.</summary>
    private sealed class AvisosArmado : IFailuresPreprocessor
    {
        private readonly SortedDictionary<string, SortedSet<long>> _avisos = [];

        public IEnumerable<string> Textos => _avisos.Select(a => $"Aviso de Revit: {a.Key}" + a.Value.Count switch
        {
            0 => "",
            1 => $" (elemento {a.Value.First()})",
            var n => $" ({n} elementos, por ejemplo {string.Join(", ", a.Value.Take(3))})",
        });

        public FailureProcessingResult PreprocessFailures(FailuresAccessor accesor)
        {
            foreach (var f in accesor.GetFailureMessages().Where(f => f.GetSeverity() == FailureSeverity.Warning))
            {
                var texto = f.GetDescriptionText();
                if (!_avisos.TryGetValue(texto, out var donde)) _avisos[texto] = donde = [];
                // El número que le sirve al usuario es el del elemento armado, no el de la varilla.
                foreach (var id in f.GetFailingElementIds())
                    donde.Add((accesor.GetDocument().GetElement(id) is Rebar b ? b.GetHostId() : id).Value);
                accesor.DeleteWarning(f);
            }
            return FailureProcessingResult.Continue;
        }
    }
}
