# Nombres de la API de Revit (Fase 0, tarea 2)

El plan cita la API de Revit de memoria. El 16-oct-2026 se comprobó que **todos los nombres
existen con esa firma** en RevitAPI 2026: el proyecto `revit/tests/BimBridge.Revit.NombresApi`
los usa uno por fila y compila sin errores (si alguno cambiara en una versión de Revit, la
compilación fallaría).

Lo que la compilación no dice es qué **valores** devuelven en un modelo real (por ejemplo, el
sentido de `Wall.Orientation` o en qué elemento vive `SHEET_WIDTH`). Eso se mira con
RevitLookup sobre el Caso Patrón al empezar cada fase.

| Nombre citado | Dónde mirarlo | Fase | Confirmado |
|---|---|---|---|
| `UnitUtils.ConvertFromInternalUnits` + `UnitTypeId.Meters` | Clase estática | 2 | ✓ compila |
| `BasePoint.GetProjectBasePoint`, `GetSurveyPoint` | Punto base del proyecto | 2 | ✓ compila |
| `doc.ActiveProjectLocation.GetTotalTransform()` | Documento → ActiveProjectLocation | 2 | ✓ compila |
| `SiteLocation` (Latitude, Longitude, Elevation) | Documento → SiteLocation | 2 | ✓ compila |
| `BuiltInParameter.LEVEL_IS_BUILDING_STORY` | Un nivel → parámetros | 2 | ✓ compila |
| `WALL_KEY_REF_PARAM` | Un muro → *Línea de ubicación* | 5 | ✓ compila |
| `Wall.Orientation`, `Wall.Flipped` | Un muro | 5 | ✓ compila |
| `WALL_BASE_CONSTRAINT`, `WALL_BASE_OFFSET`, `WALL_HEIGHT_TYPE`, `WALL_TOP_OFFSET`, `WALL_USER_HEIGHT_PARAM` | Un muro | 5 | ✓ compila |
| `Wall.GetStackedWallMemberIds()`, `WallType.Kind` | Muro apilado y cortina | 5 | ✓ compila |
| `CompoundStructure.GetLayers()`, `GetCoreBoundaryLayerIndex` | Tipo de muro | 3 | ✓ compila |
| `DOOR_WIDTH`, `WINDOW_WIDTH`, `FAMILY_WIDTH_PARAM`, `INSTANCE_SILL_HEIGHT_PARAM` | Puerta y ventana | 6 | ✓ compila |
| `FamilyInstance.FacingFlipped`, `HandFlipped` | Puerta | 6 | ✓ compila |
| `Floor.SketchId` → `Sketch.Profile` | Losa | 7 | ✓ compila |
| `SlabShapeEditor` (losa con pendiente), `Floor.GetSlabShapeEditor()` | Losa | 7 | ✓ compila |
| `FootPrintRoof.get_DefinesSlope`, `get_SlopeAngle` | Cubierta | 7 | ✓ compila |
| `LocationPoint.Rotation`, `FamilyInstance.GetTransform()` | Pilar girado | 8 | ✓ compila |
| `Stairs.GetStairsRuns()`, `GetStairsLandings()`, `ActualRiserHeight`, `ActualTreadDepth` | Escalera | 9 | ✓ compila |
| `Railing.GetPath()` | Barandilla | 9 | ✓ compila |
| `Room.GetBoundarySegments(SpatialElementBoundaryOptions)` + `SpatialElementBoundaryLocation.Finish` | Habitación | 10 | ✓ compila |
| `SolidUtils.TessellateSolidOrShell` | Geometría de una familia | 11 | ✓ compila |
| `Toposolid.GetSlabShapeEditor().SlabShapeVertices` | Toposólido | 12 | ✓ compila |
| `BrowserOrganization.GetCurrentBrowserOrganizationForSheets` | Hojas | 15 | ✓ compila |
| `SHEET_WIDTH`, `SHEET_HEIGHT` (en el cajetín) | Cajetín | 15 | ✓ compila |
| `ViewSheet.GetAllViewports()`, `Viewport.GetBoxCenter()`, `ViewSheet.GetAllRevisionIds()` | Hoja | 15 | ✓ compila |
| `ScheduleSheetInstance.Point` | Tabla en hoja | 15 | ✓ compila |
| `ViewSchedule.Definition` (`GetFieldOrder`, `GetFilters`, `GetSortGroupFields`), `GetTableData()`, `Export` | Tabla | 16 | ✓ compila |
