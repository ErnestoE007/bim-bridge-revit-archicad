# ADR 0001 · El lado Revit se escribe en C# (.NET 8)

**Estado:** aceptada el 15-oct-2026 (Ernesto aceptó la recomendación del plan).

## Contexto
El plan (sección 1.1) dejó abierta la elección entre un add-in C# .NET 8, pyRevit con
IronPython 3.4 y pyRevit con CPython 3. El lado Revit tiene que leer modelos grandes,
mostrar un asistente de 4 pasos con tablas editables y llamar a los exportadores IFC,
PDF y DWG.

## Decisión
Add-in C# para Revit 2026 sobre .NET 8, con interfaz WPF.

- `BimBridge.Revit`: comandos, cinta e interfaz. Referencia la API de Revit con los
  paquetes de referencia `Nice3point.Revit.Api.RevitAPI` / `RevitAPIUI` 2026.0.4, que no
  se copian a la salida.
- `BimBridge.Core`: conversiones y contrato, sin dependencias de Revit, para probarlo con
  xUnit sin abrir Revit.

## Consecuencias
- Hay que compilar. `dotnet build -p:Instalar=true` deja el add-in instalado.
- La API de Revit solo funciona en su hilo: la lectura se hace por lotes en el hilo de
  Revit, y `Task.Run` solo para escribir el zip o hacer HTTP.
- Revit 2026 corre en .NET 8: nada de `ThemeMode` de WPF (.NET 9). Tema propio en un
  `ResourceDictionary` (Fase 4).
- `UseWPF` se activa en la Fase 4. La WPF solo compila en Windows; hasta entonces la
  solución compila también en Linux, lo que permite comprobarla fuera de tu equipo.
