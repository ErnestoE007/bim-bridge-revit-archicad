// Comprueba en compilación los nombres de docs/revitlookup.md (una función por fila, F01 = primera fila).
// No se ejecuta nunca: lo que confirma es que cada miembro existe en RevitAPI 2026 con esa firma.

using System.Collections.Generic;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
internal static class NombresApi {
  static void F01(Document doc, double v) { var x = UnitUtils.ConvertFromInternalUnits(v, UnitTypeId.Meters); }
  static void F02(Document doc) { var a = BasePoint.GetProjectBasePoint(doc); var b = BasePoint.GetSurveyPoint(doc); }
  static void F03(Document doc) { Transform t = doc.ActiveProjectLocation.GetTotalTransform(); }
  static void F04(Document doc) { var s = doc.SiteLocation; double a = s.Latitude + s.Longitude + s.Elevation; }
  static void F05() { var p = BuiltInParameter.LEVEL_IS_BUILDING_STORY; }
  static void F06() { var p = BuiltInParameter.WALL_KEY_REF_PARAM; }
  static void F07(Wall w) { XYZ o = w.Orientation; bool f = w.Flipped; }
  static void F08() { var a = new[] { BuiltInParameter.WALL_BASE_CONSTRAINT, BuiltInParameter.WALL_BASE_OFFSET, BuiltInParameter.WALL_HEIGHT_TYPE, BuiltInParameter.WALL_TOP_OFFSET, BuiltInParameter.WALL_USER_HEIGHT_PARAM }; }
  static void F09(Wall w, WallType t) { IList<ElementId> ids = w.GetStackedWallMemberIds(); WallKind k = t.Kind; }
  static void F10(CompoundStructure c) { IList<CompoundStructureLayer> l = c.GetLayers(); int i = c.GetCoreBoundaryLayerIndex(ShellLayerType.Exterior); }
  static void F11() { var a = new[] { BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM, BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM }; }
  static void F12(FamilyInstance fi) { bool a = fi.FacingFlipped, b = fi.HandFlipped; }
  static void F13(Floor f, Document doc) { var s = (Sketch)doc.GetElement(f.SketchId); CurveArrArray p = s.Profile; }
  static void F14(Floor f) { SlabShapeEditor e = f.GetSlabShapeEditor(); }
  static void F15(FootPrintRoof r, ModelCurve c) { bool d = r.get_DefinesSlope(c); double a = r.get_SlopeAngle(c); }
  static void F16(LocationPoint lp, FamilyInstance fi) { double r = lp.Rotation; Transform t = fi.GetTransform(); }
  static void F17(Stairs s) { var a = s.GetStairsRuns(); var b = s.GetStairsLandings(); double c = s.ActualRiserHeight + s.ActualTreadDepth; }
  static void F18(Railing r) { IList<Curve> p = r.GetPath(); }
  static void F19(Room r) { var o = new SpatialElementBoundaryOptions { SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish }; var s = r.GetBoundarySegments(o); }
  static void F20(Solid s) { TriangulatedSolidOrShell t = SolidUtils.TessellateSolidOrShell(s, new SolidOrShellTessellationControls()); }
  static void F21(Toposolid t) { SlabShapeVertexArray v = t.GetSlabShapeEditor().SlabShapeVertices; }
  static void F22(Document doc) { var b = BrowserOrganization.GetCurrentBrowserOrganizationForSheets(doc); }
  static void F23() { var a = new[] { BuiltInParameter.SHEET_WIDTH, BuiltInParameter.SHEET_HEIGHT }; }
  static void F24(ViewSheet s, Viewport v) { var a = s.GetAllViewports(); XYZ c = v.GetBoxCenter(); var r = s.GetAllRevisionIds(); }
  static void F25(ScheduleSheetInstance i) { XYZ p = i.Point; }
  static void F26(ViewSchedule v) { ScheduleDefinition d = v.Definition; var a = d.GetFieldOrder(); var b = d.GetFilters(); var c = d.GetSortGroupFields(); TableData t = v.GetTableData(); v.Export("x", "y", new ViewScheduleExportOptions()); }
}
