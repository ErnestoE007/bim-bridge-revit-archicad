using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Architecture;
using Autodesk.Revit.DB.Structure;
using static BimBridge.Revit.CasoPatron.U;

namespace BimBridge.Revit.CasoPatron;

/// <summary>Pasos que crean el modelo. Medidas tomadas de caso_patron/especificacion.md.</summary>
internal static partial class Pasos
{
    private static readonly (string Nombre, double Cota, bool Planta)[] DatosNiveles =
    {
        ("Sótano", -3.0, true), ("Planta baja", 0.0, true), ("Planta 1", 3.2, true),
        ("Planta 2", 6.4, true), ("Ref. alero", 8.9, false),
    };

    internal static void Ubicacion(Contexto cx)
    {
        var sitio = cx.Doc.SiteLocation;
        sitio.Latitude = Grados(-12.0464);
        sitio.Longitude = Grados(-77.0428);
        var lugar = cx.Doc.ActiveProjectLocation;
        var posicion = lugar.GetProjectPosition(XYZ.Zero);
        posicion.Angle = Grados(12);
        posicion.Elevation = M(150);
        lugar.SetProjectPosition(XYZ.Zero, posicion);
    }

    internal static void Niveles(Contexto cx)
    {
        var doc = cx.Doc;
        var existentes = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>()
            .OrderBy(n => n.Elevation).ToList();
        var libres = existentes.Where(n => DatosNiveles.All(d => d.Nombre != n.Name)).ToList();
        var tipoPlanta = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>()
            .First(v => v.ViewFamily == ViewFamily.FloorPlan);

        // Primero se mueven todos a una cota provisional para que renombrar no choque con otro nivel.
        foreach (var (nombre, cota, planta) in DatosNiveles)
        {
            var nivel = existentes.FirstOrDefault(n => n.Name == nombre);
            if (nivel is null && libres.Count > 0)
            {
                nivel = libres[0];
                libres.RemoveAt(0);
                nivel.Name = nombre;
            }
            nivel ??= Level.Create(doc, M(cota));
            nivel.Name = nombre;
            nivel.Elevation = M(cota);
            nivel.get_Parameter(BuiltInParameter.LEVEL_IS_BUILDING_STORY)?.Set(planta ? 1 : 0);
            cx.Niveles[nombre] = nivel;

            var tienePlanta = new FilteredElementCollector(doc).OfClass(typeof(ViewPlan)).Cast<ViewPlan>()
                .Any(v => !v.IsTemplate && v.ViewType == ViewType.FloorPlan && v.GenLevel?.Id == nivel.Id);
            if (planta && !tienePlanta)
            {
                ViewPlan.Create(doc, tipoPlanta.Id, nivel.Id);
            }
        }
        foreach (var sobrante in libres)
        {
            cx.Avisos.Add($"Niveles: la plantilla traía el nivel \"{sobrante.Name}\", que no es del Caso Patrón. Bórralo a mano.");
        }
    }

    internal static void Tipos(Contexto cx)
    {
        var doc = cx.Doc;
        var yeso = Material(doc, "Yeso");
        var ladrillo = Material(doc, "Ladrillo");
        var lana = Material(doc, "Lana mineral");
        var hormigon = Material(doc, "Hormigón");
        var teja = Material(doc, "Teja");

        var basico = new FilteredElementCollector(doc).OfClass(typeof(WallType)).Cast<WallType>().First(w => w.Kind == WallKind.Basic);
        Intentar(cx, "ladrillo25", () => cx.Tipos["ladrillo25"] = TipoCompuesto(doc, basico, "Ladrillo 25", 1, 2,
            (0.015, MaterialFunctionAssignment.Finish1, yeso), (0.15, MaterialFunctionAssignment.Structure, ladrillo),
            (0.07, MaterialFunctionAssignment.Insulation, lana), (0.015, MaterialFunctionAssignment.Finish2, yeso)));
        Intentar(cx, "tabique10", () => cx.Tipos["tabique10"] = TipoCompuesto(doc, basico, "Tabique 10", 1, 1,
            (0.015, MaterialFunctionAssignment.Finish1, yeso), (0.07, MaterialFunctionAssignment.Structure, ladrillo),
            (0.015, MaterialFunctionAssignment.Finish2, yeso)));
        Intentar(cx, "zocalo", () => cx.Tipos["zocalo"] = TipoCompuesto(doc, basico, "Hormigón 30", 0, 0, (0.30, MaterialFunctionAssignment.Structure, hormigon)));

        var losa = new FilteredElementCollector(doc).OfClass(typeof(FloorType)).Cast<FloorType>().First(f => !f.IsFoundationSlab);
        Intentar(cx, "losa20", () => cx.Tipos["losa20"] = TipoCompuesto(doc, losa, "Losa HA 20", 0, 0, (0.20, MaterialFunctionAssignment.Structure, hormigon)));
        var techo = new FilteredElementCollector(doc).OfClass(typeof(CeilingType)).Cast<CeilingType>()
            .FirstOrDefault(c => c.GetCompoundStructure() is not null)
            ?? throw new PasoImposible("la plantilla no tiene un techo compuesto");
        Intentar(cx, "cielo", () => cx.Tipos["cielo"] = TipoCompuesto(doc, techo, "Yeso 1,5", 0, 0, (0.015, MaterialFunctionAssignment.Finish1, yeso)));
        var cubierta = new FilteredElementCollector(doc).OfClass(typeof(RoofType)).Cast<RoofType>()
            .First(r => r.GetCompoundStructure() is not null);
        Intentar(cx, "cubierta", () => cx.Tipos["cubierta"] = TipoCompuesto(doc, cubierta, "Teja 25", 0, 0, (0.25, MaterialFunctionAssignment.Structure, teja)));

        var cortina = new FilteredElementCollector(doc).OfClass(typeof(WallType)).Cast<WallType>().FirstOrDefault(w => w.Kind == WallKind.Curtain);
        if (cortina is not null)
        {
            cx.Tipos["cortina"] = Duplicar(doc, cortina, "Fachada vidrio 1,5 m").Id;
        }
        else
        {
            cx.Avisos.Add("Tipos: la plantilla no trae muro cortina; crea \"Fachada vidrio 1,5 m\" a mano.");
        }

        // La API no deja editar los miembros de un muro apilado: se duplica uno de la plantilla.
        var apilado = new FilteredElementCollector(doc).OfClass(typeof(WallType)).Cast<WallType>().FirstOrDefault(w => w.Kind == WallKind.Stacked);
        if (apilado is not null)
        {
            cx.Tipos["apilado"] = Duplicar(doc, apilado, "Zócalo hormigón + ladrillo").Id;
            cx.Avisos.Add("Tipos: en \"Zócalo hormigón + ladrillo\" pon a mano Hormigón 30 hasta 1,00 m y Ladrillo 25 encima.");
        }
        else
        {
            cx.Avisos.Add("Tipos: la plantilla no trae muro apilado; crea \"Zócalo hormigón + ladrillo\" a mano y dibuja el muro de (14,0) a (14,8).");
        }
    }

    internal static void Muros(Contexto cx)
    {
        var pb = cx.Nivel("Planta baja");
        var p1 = cx.Nivel("Planta 1");
        var p2 = cx.Nivel("Planta 2");
        Muro(cx, "muro-sur", L(0, 0, 12, 0), "ladrillo25", pb, p1, WallLocationLine.WallCenterline, false);
        Muro(cx, "muro-este", L(12, 0, 12, 8), "ladrillo25", pb, p1, WallLocationLine.FinishFaceExterior, false);
        Muro(cx, "muro-norte", L(12, 8, 0, 8), "ladrillo25", pb, p1, WallLocationLine.FinishFaceInterior, true);
        Muro(cx, "muro-oeste", L(0, 8, 0, 0), "ladrillo25", pb, p1, WallLocationLine.CoreExterior, false);
        Muro(cx, "tabique-1", L(6, 0, 6, 8), "tabique10", pb, p1, WallLocationLine.CoreCenterline, false);
        Muro(cx, "tabique-2", L(0, 4, 6, 4), "tabique10", pb, p1, WallLocationLine.CoreInterior, true);
        if (cx.Tipos.ContainsKey("apilado"))
        {
            Muro(cx, "apilado", L(14, 0, 14, 8), "apilado", pb, p1, WallLocationLine.WallCenterline, false);
        }
        if (cx.Tipos.ContainsKey("cortina"))
        {
            Muro(cx, "cortina", L(0, 12, 6, 12), "cortina", pb, p1, WallLocationLine.WallCenterline, false);
        }
        // Curvos en Planta 1, centro (6,8) y radio 3: uno antihorario de 0° a 90° y otro horario de 180° a 90°.
        var antihorario = Arc.Create(P(9, 8, 3.2), P(6, 11, 3.2), P(6 + 3 * Math.Cos(Math.PI / 4), 8 + 3 * Math.Sin(Math.PI / 4), 3.2));
        var horario = Arc.Create(P(3, 8, 3.2), P(6, 11, 3.2), P(6 - 3 * Math.Cos(Math.PI / 4), 8 + 3 * Math.Sin(Math.PI / 4), 3.2));
        Muro(cx, "curvo-antihorario", antihorario, "ladrillo25", p1, p2, WallLocationLine.WallCenterline, false);
        Muro(cx, "curvo-horario", horario, "ladrillo25", p1, p2, WallLocationLine.WallCenterline, false);
    }

    internal static void PuertasYVentanas(Contexto cx)
    {
        var doc = cx.Doc;
        var pb = cx.Nivel("Planta baja");
        var puerta = TipoFamilia(doc, BuiltInCategory.OST_Doors, "90 x 210", 0.9, 2.1,
            BuiltInParameter.DOOR_WIDTH, BuiltInParameter.DOOR_HEIGHT, s => true);
        var ventana = TipoFamilia(doc, BuiltInCategory.OST_Windows, "120 x 120", 1.2, 1.2,
            BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.WINDOW_HEIGHT, s => true);
        var sinAncho = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_Windows)
            .Cast<FamilySymbol>().FirstOrDefault(s => s.get_Parameter(BuiltInParameter.WINDOW_WIDTH) is null);
        if (sinAncho is null)
        {
            cx.Avisos.Add("Puertas y ventanas: no hay una ventana sin WINDOW_WIDTH; V3 usa la ventana normal. Cámbiala a una corredera cuyo ancho no sea WINDOW_WIDTH.");
        }

        // (clave, muro, distancia, voltear cara, voltear mano)
        var puertas = new[] { ("P1", "muro-sur", 3.0, false, false), ("P2", "muro-sur", 9.0, true, false),
                              ("P3", "tabique-1", 2.0, false, true), ("P4", "tabique-1", 6.0, true, true) };
        foreach (var (marca, muro, d, cara, mano) in puertas)
        {
            Abertura(cx, marca, puerta, muro, d, 0.0, pb, cara, mano);
        }
        Abertura(cx, "V1", ventana, "muro-este", 2.0, 0.9, pb, false, false);
        Abertura(cx, "V2", ventana, "muro-norte", 4.0, 0.9, pb, false, false);
        Abertura(cx, "V3", sinAncho ?? ventana, "muro-oeste", 4.0, 1.0, pb, false, false);
    }

    internal static void Huecos(Contexto cx)
    {
        // Los huecos no tienen Comentarios: se reconocen por su anfitrión (o por no tenerlo, el patinillo).
        var huecos = new FilteredElementCollector(cx.Doc).OfClass(typeof(Opening)).Cast<Opening>().ToList();
        var este = cx.Elemento<Wall>("muro-este");
        var previoEste = huecos.FirstOrDefault(h => h.Host?.Id == este.Id);
        if (previoEste is not null)
        {
            cx.Elementos["hueco-este"] = previoEste;
        }
        else
        {
            // Los puntos van en el eje del muro; en la cara exterior Revit no corta el anfitrión.
            var haciaDentro = -este.Orientation * (este.Width / 2);
            cx.Elementos["hueco-este"] = cx.Doc.Create.NewOpening(este, P(12, 5, 0.5) + haciaDentro, P(12, 6, 2.5) + haciaDentro);
        }
        var previoPatinillo = huecos.FirstOrDefault(h => h.Host is null);
        if (previoPatinillo is not null)
        {
            cx.Elementos["patinillo"] = previoPatinillo;
        }
        else
        {
            var perfil = Arreglo(Rect(8, 5, 9, 6));
            var hueco = cx.Doc.Create.NewOpening(cx.Nivel("Planta baja"), cx.Nivel("Planta 2"), perfil);
            hueco.get_Parameter(BuiltInParameter.WALL_TOP_OFFSET)?.Set(M(3.2));
            cx.Registrar("patinillo", hueco);
        }
    }

    internal static void LosasYTecho(Contexto cx)
    {
        var doc = cx.Doc;
        if (cx.Existente("losa-p1") is null)
        {
            // Lado norte en arco de 60° de (12,8) a (0,8): radio 12, flecha 12·(1 − cos 30°).
            var flecha = 12 * (1 - Math.Cos(Math.PI / 6));
            var exterior = new CurveLoop();
            exterior.Append(L(0, 0, 12, 0, 3.2));
            exterior.Append(L(12, 0, 12, 8, 3.2));
            exterior.Append(Arc.Create(P(12, 8, 3.2), P(0, 8, 3.2), P(6, 8 + flecha, 3.2)));
            exterior.Append(L(0, 8, 0, 0, 3.2));
            var losa = Floor.Create(doc, new List<CurveLoop> { exterior, Rect(8, 5, 9, 6, 3.2) }, cx.Tipo("losa20"), cx.Nivel("Planta 1").Id);
            cx.Registrar("losa-p1", losa);
        }
        if (cx.Existente("losa-pendiente") is null)
        {
            var flechaPendiente = L(14.5, 1.5, 18.5, 1.5);
            var losa = Floor.Create(doc, new List<CurveLoop> { Rect(14.5, 0, 18.5, 3) }, cx.Tipo("losa20"),
                cx.Nivel("Planta baja").Id, false, flechaPendiente, Math.Tan(Grados(5)));
            cx.Registrar("losa-pendiente", losa);
        }
        if (cx.Existente("techo") is null)
        {
            var techo = Ceiling.Create(doc, new List<CurveLoop> { Rect(0.125, 0.125, 5.95, 7.875) }, cx.Tipo("cielo"), cx.Nivel("Planta baja").Id);
            techo.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM)?.Set(M(2.7));
            cx.Registrar("techo", techo);
        }
    }

    internal static void Cubiertas(Contexto cx)
    {
        var tipo = cx.Doc.GetElement(cx.Tipo("cubierta")) as RoofType
            ?? throw new PasoImposible("el tipo \"cubierta\" no es un tipo de cubierta");
        if (cx.Existente("cubierta-cuatro-aguas") is null)
        {
            // Alero de 0,5 m: en una cubierta dibujada (no por muros) set_Overhang no vale, así que la huella ya lo incluye.
            var c = CubiertaPlanta(cx, Rect(-0.5, -0.5, 12.5, 8.5), cx.Nivel("Planta 2"), tipo, 3.0, _ => true, 30);
            cx.Registrar("cubierta-cuatro-aguas", c);
        }
        if (cx.Existente("cubierta-garaje") is null)
        {
            // Solo el borde sur (y = −0,5 con el alero) define pendiente.
            var sur = M(-0.5);
            var c = CubiertaPlanta(cx, Rect(13.5, -0.5, 18.5, 8.5), cx.Nivel("Planta baja"), tipo, 3.2,
                curva => Math.Abs(curva.GetEndPoint(0).Y - sur) < 1e-6 && Math.Abs(curva.GetEndPoint(1).Y - sur) < 1e-6, 15);
            cx.Registrar("cubierta-garaje", c);
        }
    }

    internal static void MuroUnido(Contexto cx)
    {
        if (cx.Existente("muro-unido") is not null)
        {
            return;
        }
        var p2 = cx.Nivel("Planta 2");
        var muro = Wall.Create(cx.Doc, L(0, 0, 0, -4), cx.Tipo("ladrillo25"), p2.Id, M(3.0), 0, false, false);
        cx.Registrar("muro-unido", muro);
#if !REVIT2025
        // La API de Revit 2025 no une muros a cubiertas: allí el muro del modelo de pruebas queda sin unir.
        muro.AddAttachment(cx.Elemento<FootPrintRoof>("cubierta-cuatro-aguas").Id, AttachmentLocation.Top);
#endif
    }

    internal static void Estructura(Contexto cx)
    {
        var doc = cx.Doc;
        var pb = cx.Nivel("Planta baja");
        var p1 = cx.Nivel("Planta 1");
        var p2 = cx.Nivel("Planta 2");
        var pilares = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_StructuralColumns)
            .Cast<FamilySymbol>().ToList();
        var vigas = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_StructuralFraming)
            .Cast<FamilySymbol>().ToList();
        if (pilares.Count == 0 || vigas.Count == 0)
        {
            throw new PasoImposible("la plantilla no trae familias de pilar y viga estructurales. Carga un pilar de hormigón "
                + "rectangular, uno circular y una viga de hormigón rectangular, y vuelve a pulsar el botón");
        }

        var rect = pilares.FirstOrDefault(s => Contiene(s, "rect")) ?? pilares[0];
        var circ = pilares.FirstOrDefault(s => Contiene(s, "circ") || Contiene(s, "redond") || s.Name.Contains('Ø'));
        if (circ is null)
        {
            cx.Avisos.Add("Pilares y vigas: no hay pilar circular cargado; el pilar Ø40 usa el rectangular.");
        }
        foreach (var s in new[] { rect, circ ?? rect, vigas[0] })
        {
            if (!s.IsActive)
            {
                s.Activate();
            }
        }
        doc.Regenerate();

        if (cx.Existente("pilar-girado") is null)
        {
            var pilar = doc.Create.NewFamilyInstance(P(3, 2), rect, pb, StructuralType.Column);
            pilar.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_PARAM)?.Set(p1.Id);
            ElementTransformUtils.RotateElement(doc, pilar.Id, Line.CreateBound(P(3, 2), P(3, 2, 1)), Grados(30));
            cx.Registrar("pilar-girado", pilar);
        }
        if (cx.Existente("pilar-circular") is null)
        {
            var pilar = doc.Create.NewFamilyInstance(P(9, 2), circ ?? rect, pb, StructuralType.Column);
            pilar.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_PARAM)?.Set(p1.Id);
            cx.Registrar("pilar-circular", pilar);
        }
        if (cx.Existente("pilar-inclinado") is null)
        {
            var pilar = doc.Create.NewFamilyInstance(Line.CreateBound(P(3, 6, 0), P(3.8, 6, 3.2)), rect, pb, StructuralType.Column);
            cx.Registrar("pilar-inclinado", pilar);
        }
        var datosVigas = new[] { ("viga-1", L(3, 2, 9, 2, 3.2), p1), ("viga-2", L(3, 2, 3, 6, 3.0), p1), ("viga-3", L(0, 4, 12, 4, 6.4), p2) };
        foreach (var (clave, eje, nivel) in datosVigas)
        {
            if (cx.Existente(clave) is null)
            {
                cx.Registrar(clave, doc.Create.NewFamilyInstance(eje, vigas[0], nivel, StructuralType.Beam));
            }
        }
        cx.Avisos.Add("Pilares y vigas: comprueba que las secciones sean 30 × 30, Ø40 y 25 × 50 (dependen de la familia cargada).");
    }

    internal static void Escaleras(Contexto cx)
    {
        var sotano = cx.Nivel("Sótano");
        var pb = cx.Nivel("Planta baja");
        var p1 = cx.Nivel("Planta 1");
        // Recta: 17 contrahuellas, 16 huellas de 0,28. En U: 9 + 9 con descanso entre los tramos.
        Escalera(cx, "escalera-recta", sotano, pb, 17, new[] { L(20, 0.5, 20, 0.5 + 16 * 0.28) }, conBarandilla: true);
        Escalera(cx, "escalera-u", pb, p1, 18, new[] { L(22.5, 0.5, 22.5, 0.5 + 8 * 0.28), L(24.5, 0.5 + 8 * 0.28, 24.5, 0.5) },
            conBarandilla: false);
    }

    private static void Escalera(Contexto cx, string clave, Level base_, Level superior, int contrahuellas, Line[] ejes, bool conBarandilla)
    {
        var doc = cx.Doc;
        if (cx.Existente(clave) is Stairs previa)
        {
            if (conBarandilla)
            {
                Barandilla(cx, previa);
            }
            return;
        }
        using var ambito = new StairsEditScope(doc, $"Caso Patrón · {clave}");
        var id = ambito.Start(base_.Id, superior.Id);
        using (var t = new Transaction(doc, $"Caso Patrón · tramos de {clave}"))
        {
            t.Start();
            var escalera = (Stairs)doc.GetElement(id);
            escalera.DesiredRisersNumber = contrahuellas;
            // Con la huella del tipo, el número de contrahuellas de cada tramo no cuadraría con el largo dibujado.
            escalera.ActualTreadDepth = M(0.28);
            var creados = new List<StairsRun>();
            var cota = 0.0;
            foreach (var eje in ejes)
            {
                // La z del eje es la cota de arranque del tramo, relativa a la base de la escalera:
                // el segundo tramo arranca donde terminó el primero.
                var trasladado = (Line)eje.CreateTransformed(Transform.CreateTranslation(new XYZ(0, 0, cota)));
                var tramo = StairsRun.CreateStraightRun(doc, id, trasladado, StairsRunJustification.Center);
                tramo.ActualRunWidth = M(1.0);
                creados.Add(tramo);
                cota = tramo.TopElevation;
            }
            if (creados.Count == 2)
            {
                // Descanso dibujado entre los dos tramos (x 22,0 a 25,0), a la cota donde termina el primero.
                var y0 = ejes[0].GetEndPoint(1).Y;
                var contorno = Rect(22.0, 0, 25.0, 1.0);
                contorno.Transform(Transform.CreateTranslation(new XYZ(0, y0, creados[0].TopElevation)));
                StairsLanding.CreateSketchedLanding(doc, id, contorno, creados[0].TopElevation);
            }
            escalera.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.Set(Contexto.Marca + clave);
            t.Commit();
        }
        ambito.Commit(new Constructor.AvisosAlRegistro(cx, "Escaleras y barandilla"));

        if (conBarandilla)
        {
            Barandilla(cx, (Stairs)doc.GetElement(id));
        }
    }

    /// <summary>
    /// El tipo de escalera de la plantilla ya crea sus barandillas al cerrar la edición; solo se
    /// cambian al tipo de 900 mm. Si no trajo ninguna, se crean.
    /// </summary>
    private static void Barandilla(Contexto cx, Stairs escalera)
    {
        var doc = cx.Doc;
        var tipos = new FilteredElementCollector(doc).OfClass(typeof(RailingType)).Cast<RailingType>().ToList();
        var tipo = tipos.FirstOrDefault(r => r.Name.Contains("900")) ?? tipos.FirstOrDefault()
            ?? throw new PasoImposible("la plantilla no trae tipos de barandilla");
        using var t = new Transaction(doc, "Caso Patrón · barandilla");
        t.Start();
        var existentes = escalera.GetAssociatedRailings();
        if (existentes.Count == 0)
        {
            Railing.Create(doc, escalera.Id, tipo.Id, RailingPlacementPosition.Treads);
        }
        else
        {
            foreach (var id in existentes)
            {
                doc.GetElement(id).ChangeTypeId(tipo.Id);
            }
        }
        if (!tipo.Name.Contains("900"))
        {
            cx.Avisos.Add($"Escaleras y barandilla: no hay barandilla de 900 mm; se usó \"{tipo.Name}\".");
        }
        t.Commit();
    }

    internal static void Habitaciones(Contexto cx)
    {
        var doc = cx.Doc;
        var pb = cx.Nivel("Planta baja");
        var p1 = cx.Nivel("Planta 1");
        var planta = PlantaDe(doc, pb);
        // Las líneas de separación no guardan Comentarios: se buscan por categoría en la planta baja.
        var separacionesPrevias = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_RoomSeparationLines)
            .WhereElementIsNotElementType().Cast<CurveElement>().Any(l => l.LevelId == pb.Id);
        if (!separacionesPrevias)
        {
            var plano = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, P(0, 0, 0)));
            var lineas = doc.Create.NewRoomBoundaryLines(plano,
                Arreglo(new Curve[] { L(6, 4, 12, 4), L(8, 0, 8, 4), L(14, 0, 18, 0), L(18, 0, 18, 8), L(18, 8, 14, 8) }), planta);
            if (lineas.Size == 0)
            {
                throw new PasoImposible("Revit no creó las líneas de separación de habitaciones");
            }
        }
        doc.Regenerate();

        var salas = new[]
        {
            ("1", "Estar", 3.0, 6.0, "Social"), ("2", "Cocina", 3.0, 2.0, "Servicio"), ("3", "Dormitorio", 9.0, 6.0, "Privado"),
            ("4", "Baño", 7.0, 2.0, "Servicio"), ("5", "Estudio", 10.0, 2.0, "Privado"), ("6", "Garaje", 16.0, 4.0, "Servicio"),
        };
        foreach (var (numero, nombre, x, y, departamento) in salas)
        {
            var clave = "habitacion-" + numero;
            if (cx.Existente(clave) is not null)
            {
                continue;
            }
            var sala = doc.Create.NewRoom(pb, new UV(M(x), M(y)));
            sala.Number = numero;
            sala.Name = nombre;
            sala.get_Parameter(BuiltInParameter.ROOM_DEPARTMENT)?.Set(departamento);
            sala.get_Parameter(BuiltInParameter.ROOM_FINISH_FLOOR)?.Set("Porcelanato");
            sala.get_Parameter(BuiltInParameter.ROOM_UPPER_LEVEL)?.Set(p1.Id);
            sala.get_Parameter(BuiltInParameter.ROOM_UPPER_OFFSET)?.Set(0.0);
            cx.Registrar(clave, sala);
        }
    }

    internal static void Toposolido(Contexto cx)
    {
        if (cx.Existente("toposolido") is not null)
        {
            return;
        }
        var tipo = new FilteredElementCollector(cx.Doc).OfClass(typeof(ToposolidType)).FirstElementId();
        var puntos = new List<XYZ>
        {
            P(-10, -10, -0.5), P(30, -10, -0.2), P(30, 20, 0.3), P(-10, 20, 0.0),
            P(5, 5, -0.1), P(15, 10, 0.4), P(25, 15, 0.8), P(0, 15, 0.1), P(20, 0, -0.3),
        };
        cx.Registrar("toposolido", Toposolid.Create(cx.Doc, puntos, tipo, cx.Nivel("Sótano").Id));
    }

    // --- ayudas ------------------------------------------------------------------------------

    private static ElementId Material(Document doc, string nombre)
    {
        var existente = new FilteredElementCollector(doc).OfClass(typeof(Material)).FirstOrDefault(m => m.Name == nombre);
        return existente?.Id ?? Autodesk.Revit.DB.Material.Create(doc, nombre);
    }

    private static ElementType Duplicar(Document doc, ElementType origen, string nombre)
    {
        var existente = new FilteredElementCollector(doc).OfClass(origen.GetType()).Cast<ElementType>().FirstOrDefault(t => t.Name == nombre);
        return existente ?? origen.Duplicate(nombre);
    }

    /// <summary>
    /// Crea un tipo sin que su fallo arrastre a los demás: el error queda en el resumen y los pasos
    /// que necesiten ese tipo dirán que falta.
    /// </summary>
    private static void Intentar(Contexto cx, string clave, Action crear)
    {
        try
        {
            crear();
        }
        catch (Autodesk.Revit.Exceptions.ApplicationException ex)
        {
            cx.Errores.Add($"Materiales y tipos ({clave}): {ex.Message}");
        }
        catch (ArgumentException ex)
        {
            cx.Errores.Add($"Materiales y tipos ({clave}): {ex.Message}");
        }
    }

    private static ElementId TipoCompuesto(Document doc, HostObjAttributes origen, string nombre, int capasExteriores, int capasInteriores,
        params (double Espesor, MaterialFunctionAssignment Funcion, ElementId Material)[] capas)
    {
        var tipo = (HostObjAttributes)Duplicar(doc, origen, nombre);
        var lista = capas.Select(c => new CompoundStructureLayer(M(c.Espesor), c.Funcion, c.Material)).ToList();
        // Se parte de la estructura del tipo original: así conserva los remates (EndCap) válidos
        // para su categoría. Una estructura nueva lleva los de muro y losas o cubiertas la rechazan.
        var estructura = origen.GetCompoundStructure() ?? CompoundStructure.CreateSimpleCompoundStructure(lista);
        estructura.SetLayers(lista);
        estructura.SetNumberOfShellLayers(ShellLayerType.Exterior, capasExteriores);
        estructura.SetNumberOfShellLayers(ShellLayerType.Interior, capasInteriores);
        tipo.SetCompoundStructure(estructura);
        return tipo.Id;
    }

    private static void Muro(Contexto cx, string clave, Curve curva, string tipo, Level nivel, Level superior, WallLocationLine linea, bool volteado)
    {
        if (cx.Existente(clave) is Wall previo)
        {
            cx.Elementos[clave] = previo;
            return;
        }
        var muro = Wall.Create(cx.Doc, curva, cx.Tipo(tipo), nivel.Id, M(3.2), 0, false, false);
        Poner(muro, BuiltInParameter.WALL_HEIGHT_TYPE, superior.Id);
        // En el muro cortina la línea de ubicación es de solo lectura.
        Poner(muro, BuiltInParameter.WALL_KEY_REF_PARAM, (int)linea);
        // Cambiar la línea de ubicación desplaza la curva: se devuelve a las coordenadas de la especificación.
        ((LocationCurve)muro.Location).Curve = curva;
        if (volteado)
        {
            muro.Flip();
        }
        cx.Registrar(clave, muro);
    }

    private static FamilySymbol TipoFamilia(Document doc, BuiltInCategory categoria, string nombre, double ancho, double alto,
        BuiltInParameter paramAncho, BuiltInParameter paramAlto, Func<FamilySymbol, bool> filtro)
    {
        var simbolos = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(categoria).Cast<FamilySymbol>().ToList();
        var existente = simbolos.FirstOrDefault(s => s.Name == nombre);
        var origen = simbolos.FirstOrDefault(s => s.get_Parameter(paramAncho) is not null && filtro(s))
            ?? throw new PasoImposible($"la plantilla no trae familias de {(categoria == BuiltInCategory.OST_Doors ? "puerta" : "ventana")}");
        var tipo = existente ?? (FamilySymbol)origen.Duplicate(nombre);
        Fijar(tipo, M(ancho), paramAncho, BuiltInParameter.FAMILY_WIDTH_PARAM);
        Fijar(tipo, M(alto), paramAlto, BuiltInParameter.FAMILY_HEIGHT_PARAM);
        if (!tipo.IsActive)
        {
            tipo.Activate();
        }
        return tipo;
    }

    private static void Poner(Element e, BuiltInParameter bip, ElementId valor)
    {
        if (e.get_Parameter(bip) is { IsReadOnly: false } p)
        {
            p.Set(valor);
        }
    }

    private static void Poner(Element e, BuiltInParameter bip, int valor)
    {
        if (e.get_Parameter(bip) is { IsReadOnly: false } p)
        {
            p.Set(valor);
        }
    }

    private static void Fijar(Element e, double valor, params BuiltInParameter[] candidatos)
    {
        foreach (var bip in candidatos)
        {
            var p = e.get_Parameter(bip);
            if (p is { IsReadOnly: false })
            {
                p.Set(valor);
                return;
            }
        }
    }

    private static void Abertura(Contexto cx, string marca, FamilySymbol tipo, string clMuro, double distancia, double alfeizar,
        Level nivel, bool voltearCara, bool voltearMano)
    {
        if (cx.Existente(marca) is not null)
        {
            return;
        }
        var muro = cx.Elemento<Wall>(clMuro);
        var curva = ((LocationCurve)muro.Location).Curve;
        var punto = curva.Evaluate(M(distancia) / curva.Length, true);
        cx.Doc.Regenerate();
        var ejemplar = cx.Doc.Create.NewFamilyInstance(punto, tipo, muro, nivel, StructuralType.NonStructural);
        ejemplar.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.Set(marca);
        if (alfeizar > 0)
        {
            ejemplar.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)?.Set(M(alfeizar));
        }
        if (voltearCara)
        {
            ejemplar.flipFacing();
        }
        if (voltearMano)
        {
            ejemplar.flipHand();
        }
        cx.Registrar(marca, ejemplar);
    }

    private static FootPrintRoof CubiertaPlanta(Contexto cx, CurveLoop contorno, Level nivel, RoofType tipo, double desfase,
        Func<Curve, bool> definePendiente, double pendienteGrados)
    {
        // La huella se dibuja a la cota del nivel; dibujada en z = 0 Revit no la asocia al nivel.
        var huella = CurveLoop.CreateViaTransform(contorno, Transform.CreateTranslation(new XYZ(0, 0, nivel.Elevation)));
        // El arreglo de salida tiene que llegar creado: con null la API lanza ArgumentNullException.
        var modelo = new ModelCurveArray();
        var cubierta = cx.Doc.Create.NewFootPrintRoof(Arreglo(huella), nivel, tipo, out modelo)
            ?? throw new PasoImposible($"Revit no creó la cubierta en \"{nivel.Name}\"");
        cx.Doc.Regenerate();
        cubierta.get_Parameter(BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM)?.Set(M(desfase));
        foreach (ModelCurve mc in modelo)
        {
            var define = definePendiente(mc.GeometryCurve);
            cubierta.set_DefinesSlope(mc, define);
            if (define)
            {
                cubierta.set_SlopeAngle(mc, Math.Tan(Grados(pendienteGrados)));
            }
        }
        return cubierta;
    }

    private static ViewPlan PlantaDe(Document doc, Level nivel) =>
        new FilteredElementCollector(doc).OfClass(typeof(ViewPlan)).Cast<ViewPlan>()
            .FirstOrDefault(v => !v.IsTemplate && v.ViewType == ViewType.FloorPlan && v.GenLevel?.Id == nivel.Id)
        ?? throw new PasoImposible($"no hay planta para el nivel \"{nivel.Name}\"");

    private static bool Contiene(Element e, string texto) =>
        (e.Name + " " + ((e as FamilySymbol)?.FamilyName ?? "")).Contains(texto, StringComparison.OrdinalIgnoreCase);
}
