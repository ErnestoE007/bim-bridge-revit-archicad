# Glosario Revit ↔ Archicad

Términos que usa el código y el contrato. En el código, los nombres de Revit van en
inglés (como su API) y el resto en español.

| Revit | Archicad | En el contrato / código | Nota |
|---|---|---|---|
| Nivel (Level) | Piso (Story) | `levels[]` | Solo los niveles con *Planta de edificio* (`LEVEL_IS_BUILDING_STORY`) son pisos. Los demás son de referencia y se ignoran. |
| Elevación de nivel | Nivel del piso | `levels[].elevation` | Respecto al origen elegido (`manifest.coordinateOrigin`). |
| Punto base del proyecto / Punto de reconocimiento / Origen interno | Origen del proyecto | `location.origin` | Por defecto, el punto base del proyecto. |
| Norte real | Norte del proyecto | `location.angleToTrueNorth` | Radianes. |
| Categoría (BuiltInCategory) | Herramienta / tipo de elemento | `category` (`OST_*`) | |
| Familia | Objeto GDL (Library Part) | `familyName` → `config/family_to_gdl.json` | Solo nombres que existan en la biblioteca cargada. |
| Tipo (ElementType) | Favorito | `typeUniqueId`, `types[]` → `config/type_to_favorite.json` | Se mapean tipos, no geometría. |
| Ejemplar (instancia) | Elemento | elemento en `elements.*` | |
| UniqueId | GUID del elemento | `uniqueId` → `mapping_state.json` | El UniqueId es la clave entre importaciones. |
| ElementId | — | `elementId` | Solo informativo; no sirve de clave. |
| Estructura compuesta (CompoundStructure) | Estructura compuesta (Composite) | `types[].layers[]` | Capas del exterior al interior. Núcleo = `isCore`. |
| Material | Material de construcción + Superficie + Trama | `materials[]` → `config/materials.json` | Las texturas no viajan; solo su nombre. |
| Línea de ubicación del muro | Línea de referencia del muro | `walls[].locationLine` → `referenceLineLocation` | 6 valores en cada programa; la equivalencia exacta sale de la prueba P4. |
| Muro volteado (Flipped) | Muro invertido | `walls[].flipped` | |
| Muro apilado | Un muro por miembro | `kind: Stacked` + `StackedMember` | |
| Muro cortina | Forma o IFC | `kind: Curtain`, `route: G/H` | Tapir no crea muros cortina. |
| Anfitrión (Host) | Muro propietario | `hostUniqueId` → `ownerWallId` | |
| Habitación (Room) | Zona | `rooms[]` | Área: regla de cálculo distinta (Fase 16). |
| Departamento / uso | Categoría de zona | `rooms[].department` | |
| Toposólido | Malla (Mesh) | `topography[]` | |
| Modelo in situ / genérico | Forma (Morph) | `genericForms[]` + `geometries` | |
| Opción de diseño | Opción de diseño | `designOptions[]` | Solo Archicad 29. |
| Fase (Existente / Nueva / Derribo) | Estado de reforma | `phaseCreated`, `phaseDemolished` | Tapir no expone el estado de reforma: va como propiedad. |
| Grupo | Grupo | `groups[]` | |
| Vínculo (RevitLinkInstance) | Módulo vinculado (Hotlink) | `links[]` | |
| Vista | Punto de vista del Mapa de Vistas | `views[]` | |
| Planta | Planta del piso | `viewType: FloorPlan` | |
| Sección / Alzado | Sección / (Alzado como sección) | `Section`, `Elevation` | Tapir no crea marcadores de alzado. |
| Vista de dibujo / Leyenda | Hoja de trabajo | `DraftingView`, `Legend` | |
| Hoja (Sheet) | Plano (Layout) | `sheets[]` | |
| Cajetín (Title block) | Plano Maestro | `sheets[].titleBlock` | |
| Ventana gráfica (Viewport) | Dibujo (Drawing) | `sheets[].viewports[]` | |
| Tabla de planificación | Listado interactivo | `schedules/*.json` | Sin API para crearlo: niveles A, B y C de la Fase 16. |
| Parámetro | Propiedad | `parameters`, `parameterDefinitions[]` | Solo la lista blanca. |
| Nota clave | Nota clave (Keynote) | `kind: keynote` | |
| Revisión | Revisión (solo lectura en Tapir) | `sheets[].revisions[]` | |
| — | Capa | `config/layers.json` | Revit no tiene capas: salen de categoría y tipo. |
| — | Vía | `route` | N nativo · G geométrico · 2D · H híbrido · X no traducible. |
