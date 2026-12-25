# Acero de Revit en Archicad

Estado: programado y probado con un Archicad simulado y con un lector de IFC ajeno (IfcOpenShell). **Sin probar todavía
en Revit ni en Archicad reales.**

## Cómo va

- Revit (`ExportadorArmaduras.cs`, `Armaduras.cs`): de cada juego de varillas (Rebar, varillas de una malla de área,
  contenedores de un solo diámetro) sale el eje de cada varilla con ganchos y dobleces, su diámetro y el elemento que
  arma, en `elements.rebars`. Las varillas iguales son una forma con sus desplazamientos. Casilla «armaduras de acero»
  del paso 1. Las mallas electrosoldadas y los manguitos no viajan.
- Archicad (`armaduras.py`, etapa «Armaduras», antes de propiedades): escribe un IFC2x3 propio con un
  IfcReinforcingBar por juego y los pisos que ya tiene el proyecto, y lo fusiona. Capa «Estructura - Armaduras».
- Propiedades: Diámetro de varilla (mm), Cantidad de varillas, Largo total de acero, Peso de acero (kg), Elemento
  armado, Forma de varilla.

## Por qué no el IFC de Revit

Leído en `RebarExporter.cs` de Autodesk/revit-ifc: el GlobalId de una varilla es el de un subelemento (no el que da
`ExportUtils.GetExportId`, con el que `ifc.py` busca cada elemento), y según una opción un juego sale en una pieza por
varilla. Además los vínculos no van por esa vía, y la estructura de Casa Larrea es un vínculo.

## Tres métodos

La ayuda de Archicad 29 no dice qué cuerpos de IFC lee en una varilla. La importación crea antes una muestra (hasta 4
juegos de formas distintas), mide su caja 3D contra la de Revit (±2 cm), la borra y se queda con el primero que vale:
`barrido` (IfcSweptDiskSolid), `facetado` (IfcFacetedBrep) o `forma` (CreateMorphs, sin IFC).

El GlobalId lleva la huella del contenido: lo de antes se borra solo cuando lo nuevo ya está creado. Al reimportar solo
se rehacen los juegos que cambiaron.

Medido en el contenedor con 6000 juegos y 48 000 varillas inventados: paquete de 4,5 MB; el IFC de barrido se escribe
en 3 s y ocupa 67 MB en 3 tandas; el facetado, unas 29 tandas de unos 36 MB, así que solo es un respaldo.

## Qué comprobar en el equipo

1. Exportar un modelo con acero (`Prueba armado Casa Larrea.rvt`) y ver que la cuenta de varillas y los kg del mensaje
   final coinciden con la planilla de hierros de Revit.
2. `py -3.11 spikes\p26_armaduras.py "<paquete>"` en una copia del .pln: qué método funciona, cuánto tarda, si añade
   pisos o capas.
3. Importar ese paquete entero, medir el tiempo y mirar en 3D un pilar, una viga, una zapata y una losa.
4. Repetir la importación (todo «sin cambios»), cambiar el diámetro de un pilar en Revit e importar otra vez.
5. La estructura como vínculo: el acero debe quedar dentro de su pilar en el archivo anfitrión.
