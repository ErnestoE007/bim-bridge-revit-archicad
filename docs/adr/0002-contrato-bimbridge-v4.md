# ADR 0002 · Contrato `.bimbridge` v4 validado en los dos extremos

**Estado:** aceptada el 15-oct-2026 (Fase 1).

## Decisión
1. El paquete es un zip con `manifest.json`, `model.json`, `views.json`, `sheets.json`,
   `schedules/<nombre>.json` (+ CSV) y carpetas `ifc/`, `pdf/`, `dwg/`.
2. Cada archivo tiene su JSON Schema 2020-12 en `schema/v4/`. Unidades: metros y
   radianes. Identificador: siempre el `UniqueId` de Revit.
3. Los arcos llevan `arcAngle` con signo: **positivo = antihorario** de inicio a fin,
   visto desde +Z. El inyector lo traduce a la convención de Tapir
   (`PolyArc.arcAngle` positivo "si el arco queda a la derecha del segmento recto").
4. Los contornos son listas de bucles: el primero es el exterior y el resto son huecos.
   Los puntos no repiten el primero al final.
5. Todo elemento declara su vía (`route`): N, G, 2D, H o X, como la matriz del plan.
   Los que se omiten van a `elements.skipped` con el motivo: nada se pierde en silencio.
6. El inyector valida en dos niveles antes de tocar Archicad: esquema de cada archivo e
   integridad de referencias (UniqueId únicos, cada referencia existe, cada Forma tiene su
   malla con índices válidos).
7. Cada llamada a Tapir se valida con un validador generado desde
   `command_definitions.js` de la versión instalada. Si no cumple, no se envía.
8. El `manifest.schemaVersion` sigue versión semántica: el inyector acepta el mismo número
   mayor.

## Consecuencias
- Errores como `referenceLine: "OutsideFace"` o una zona sin `geometry` se detectan antes
  de llegar a Archicad, con un mensaje que nombra el campo correcto.
- Cada actualización de Tapir obliga a regenerar validadores; las pruebas lo comprueban.
