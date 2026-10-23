using Autodesk.Revit.DB;
using static BimBridge.Revit.CasoPatron.U;

namespace BimBridge.Revit.CasoPatron;

/// <summary>Pasos que crean vistas, anotaciones, tablas y hojas.</summary>
internal static partial class Pasos
{
    internal static void Vistas(Contexto cx)
    {
        var doc = cx.Doc;
        foreach (var nivel in new[] { "Planta baja", "Planta 1" })
        {
            var planta = PlantaDe(doc, cx.Nivel(nivel));
            Renombrar(planta, nivel);
            planta.Scale = 100;
            cx.Elementos["vista-" + nivel] = planta;
        }

        cx.Elementos["vista-A-A"] = Seccion(cx, "A-A", "Section", new XYZ(1, 0, 0), 6, 2, 16);
        cx.Elementos["vista-B-B"] = Seccion(cx, "B-B", "Section", new XYZ(0, 1, 0), 3, 4, 12);

        // La plantilla métrica trae los cuatro alzados; se usa el sur.
        var alzado = Vista<ViewSection>(doc, v => v.ViewType == ViewType.Elevation && (v.Name.Contains("Sur") || v.Name.Contains("South") || v.Name == "Alzado Sur"));
        if (alzado is null)
        {
            cx.Avisos.Add("Vistas: la plantilla no trae alzado sur; crea \"Alzado Sur\" a 1:100 a mano.");
        }
        else
        {
            Renombrar(alzado, "Alzado Sur");
            alzado.Scale = 100;
            cx.Elementos["vista-alzado"] = alzado;
        }

        cx.Elementos["vista-detalle"] = Seccion(cx, "Detalle encuentro muro-losa", "Detail", new XYZ(1, 0, 0), 0.5, 0, 1.2, escala: 5, cotaCentro: 3.2, alto: 1.0);

        var dibujo = Vista<ViewDrafting>(doc, v => v.Name == "Carpintería");
        if (dibujo is null)
        {
            var tipo = TipoVista(doc, ViewFamily.Drafting);
            dibujo = ViewDrafting.Create(doc, tipo.Id);
            dibujo.Name = "Carpintería";
        }
        dibujo.Scale = 10;
        cx.Elementos["vista-dibujo"] = dibujo;
    }

    internal static void Anotaciones(Contexto cx)
    {
        var doc = cx.Doc;
        var planta = (ViewPlan)cx.Elemento<View>("vista-Planta baja");
        if (cx.Existente("texto") is null)
        {
            var tipoTexto = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).FirstElementId();
            cx.Registrar("texto", TextNote.Create(doc, planta.Id, P(1, 9), "VIVIENDA CASO PATRÓN", tipoTexto));
        }
        if (cx.Existente("etiqueta-P1") is null)
        {
            var p1 = cx.Elemento<FamilyInstance>("P1");
            var etiqueta = IndependentTag.Create(doc, planta.Id, new Reference(p1), false, TagMode.TM_ADDBY_CATEGORY, TagOrientation.Horizontal, P(3, -1));
            cx.Registrar("etiqueta-P1", etiqueta);
        }
        if (cx.Existente("etiqueta-estar") is null)
        {
            var estar = cx.Elemento<Element>("habitacion-1");
            var etiqueta = doc.Create.NewRoomTag(new LinkElementId(estar.Id), new UV(M(3), M(5)), planta.Id);
            cx.Registrar("etiqueta-estar", etiqueta);
        }
    }

    internal static void Tablas(Contexto cx)
    {
        Tabla(cx, "Tabla de puertas", BuiltInCategory.OST_Doors, porTipo: false, totalEn: null,
            BuiltInParameter.ALL_MODEL_MARK, BuiltInParameter.ELEM_TYPE_PARAM, BuiltInParameter.DOOR_WIDTH, BuiltInParameter.DOOR_HEIGHT);
        Tabla(cx, "Tabla de muros", BuiltInCategory.OST_Walls, porTipo: true, totalEn: BuiltInParameter.HOST_AREA_COMPUTED,
            BuiltInParameter.ELEM_TYPE_PARAM, BuiltInParameter.CURVE_ELEM_LENGTH, BuiltInParameter.HOST_AREA_COMPUTED);
        Tabla(cx, "Tabla de habitaciones", BuiltInCategory.OST_Rooms, porTipo: false, totalEn: BuiltInParameter.ROOM_AREA,
            BuiltInParameter.ROOM_NUMBER, BuiltInParameter.ROOM_NAME, BuiltInParameter.ROOM_AREA, BuiltInParameter.ROOM_DEPARTMENT);
    }

    internal static void Hojas(Contexto cx)
    {
        var doc = cx.Doc;
        var cajetines = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_TitleBlocks)
            .Cast<FamilySymbol>().ToList();
        if (cajetines.Count == 0)
        {
            throw new PasoImposible("la plantilla no trae cajetines");
        }
        var a1 = cajetines.FirstOrDefault(c => Contiene(c, "A1")) ?? cajetines[0];
        var a3 = cajetines.FirstOrDefault(c => Contiene(c, "A3")) ?? cajetines[0];
        if (!Contiene(a1, "A1") || !Contiene(a3, "A3"))
        {
            cx.Avisos.Add($"Hojas: no hay cajetines A1 y A3 en la plantilla; se usó \"{cajetines[0].FamilyName}\". Cámbialo a mano.");
        }

        var a101 = Hoja(cx, "A-101", "Plantas", a1);
        Colocar(cx, a101, "vista-Planta baja", 0.25, 0.30);
        Colocar(cx, a101, "vista-Planta 1", 0.60, 0.30);
        var a201 = Hoja(cx, "A-201", "Secciones y alzado", a1);
        Colocar(cx, a201, "vista-A-A", 0.25, 0.40);
        Colocar(cx, a201, "vista-B-B", 0.60, 0.40);
        Colocar(cx, a201, "vista-alzado", 0.40, 0.15);
        var a501 = Hoja(cx, "A-501", "Detalle", a3);
        Colocar(cx, a501, "vista-detalle", 0.20, 0.15);
        var a601 = Hoja(cx, "A-601", "Carpintería y tablas", a3);
        Colocar(cx, a601, "vista-dibujo", 0.10, 0.20);
        var y = 0.27;
        foreach (var tabla in new[] { "Tabla de puertas", "Tabla de muros", "Tabla de habitaciones" })
        {
            if (cx.Elementos.TryGetValue(tabla, out var t) && !new FilteredElementCollector(doc, a601.Id).OfClass(typeof(ScheduleSheetInstance))
                    .Cast<ScheduleSheetInstance>().Any(s => s.ScheduleId == t.Id))
            {
                ScheduleSheetInstance.Create(doc, a601.Id, t.Id, P(0.22, y));
            }
            y -= 0.08;
        }

        if (a101.GetAdditionalRevisionIds().Count == 0)
        {
            var revisiones = new List<ElementId>();
            foreach (var (fecha, descripcion) in new[] { ("15-10-2026", "Emisión para revisión"), ("16-10-2026", "Corrección de huecos") })
            {
                var r = Revision.Create(doc);
                r.RevisionDate = fecha;
                r.Description = descripcion;
                revisiones.Add(r.Id);
            }
            a101.SetAdditionalRevisionIds(revisiones);
        }
    }

    // --- ayudas ------------------------------------------------------------------------------

    private static T? Vista<T>(Document doc, Func<T, bool> filtro) where T : View =>
        new FilteredElementCollector(doc).OfClass(typeof(T)).Cast<T>().FirstOrDefault(v => !v.IsTemplate && filtro(v));

    private static ViewFamilyType TipoVista(Document doc, ViewFamily familia) =>
        new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().FirstOrDefault(v => v.ViewFamily == familia)
        ?? throw new PasoImposible($"la plantilla no tiene un tipo de vista {familia}");

    private static void Renombrar(View vista, string nombre)
    {
        if (vista.Name != nombre && Vista<View>(vista.Document, v => v.Name == nombre && v.ViewType == vista.ViewType) is null)
        {
            vista.Name = nombre;
        }
    }

    /// <summary>Sección o detalle que corta en vertical a lo largo de <paramref name="direccion"/>, centrada en (cx, cy).</summary>
    private static ViewSection Seccion(Contexto cx, string nombre, string tipo, XYZ direccion, double centroX, double centroY, double largo,
        int escala = 50, double cotaCentro = 3.0, double alto = 14.0)
    {
        var doc = cx.Doc;
        var existente = Vista<ViewSection>(doc, v => v.Name == nombre);
        if (existente is not null)
        {
            return existente;
        }
        var arriba = XYZ.BasisZ;
        var hacia = direccion.CrossProduct(arriba);
        // BoundingBoxXYZ.Transform devuelve una copia: se prepara aparte y se asigna entera.
        var ejes = Transform.Identity;
        ejes.Origin = P(centroX, centroY, cotaCentro);
        ejes.BasisX = direccion;
        ejes.BasisY = arriba;
        ejes.BasisZ = hacia;
        var caja = new BoundingBoxXYZ
        {
            Transform = ejes,
            Min = new XYZ(-M(largo / 2), -M(alto / 2), 0),
            Max = new XYZ(M(largo / 2), M(alto / 2), M(10)),
        };
        var familia = tipo == "Detail" ? ViewFamily.Detail : ViewFamily.Section;
        var vista = familia == ViewFamily.Detail
            ? ViewSection.CreateDetail(doc, TipoVista(doc, familia).Id, caja)
            : ViewSection.CreateSection(doc, TipoVista(doc, familia).Id, caja);
        vista.Name = nombre;
        vista.Scale = escala;
        return vista;
    }

    private static void Tabla(Contexto cx, string nombre, BuiltInCategory categoria, bool porTipo, BuiltInParameter? totalEn,
        params BuiltInParameter[] campos)
    {
        var doc = cx.Doc;
        var existente = Vista<ViewSchedule>(doc, v => v.Name == nombre);
        if (existente is not null)
        {
            cx.Elementos[nombre] = existente;
            return;
        }
        var tabla = ViewSchedule.CreateSchedule(doc, new ElementId(categoria));
        tabla.Name = nombre;
        var definicion = tabla.Definition;
        var disponibles = definicion.GetSchedulableFields();
        foreach (var bip in campos)
        {
            var campo = disponibles.FirstOrDefault(f => f.ParameterId == new ElementId(bip));
            if (campo is null)
            {
                cx.Avisos.Add($"Tablas: \"{nombre}\" no admite el campo {bip}; añádelo a mano.");
                continue;
            }
            var anadido = definicion.AddField(campo);
            if (porTipo && bip == BuiltInParameter.ELEM_TYPE_PARAM)
            {
                definicion.AddSortGroupField(new ScheduleSortGroupField(anadido.FieldId) { ShowFooter = true });
            }
            if (totalEn == bip)
            {
                anadido.DisplayType = ScheduleFieldDisplayType.Totals;
            }
        }
        if (totalEn is not null)
        {
            definicion.ShowGrandTotal = true;
        }
        cx.Elementos[nombre] = tabla;
    }

    private static ViewSheet Hoja(Contexto cx, string numero, string nombre, FamilySymbol cajetin)
    {
        var doc = cx.Doc;
        var hoja = Vista<ViewSheet>(doc, h => h.SheetNumber == numero);
        if (hoja is null)
        {
            hoja = ViewSheet.Create(doc, cajetin.Id);
            hoja.SheetNumber = numero;
            hoja.Name = nombre;
        }
        return hoja;
    }

    private static void Colocar(Contexto cx, ViewSheet hoja, string claveVista, double x, double y)
    {
        if (!cx.Elementos.TryGetValue(claveVista, out var vista))
        {
            cx.Avisos.Add($"Hojas: no se colocó {claveVista} en {hoja.SheetNumber} porque no se creó.");
            return;
        }
        if (Viewport.CanAddViewToSheet(cx.Doc, hoja.Id, vista.Id))
        {
            Viewport.Create(cx.Doc, hoja.Id, vista.Id, P(x, y));
        }
    }
}
