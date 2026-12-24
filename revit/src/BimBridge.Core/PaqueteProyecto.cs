using System.Text.Json.Nodes;

namespace BimBridge.Core;

/// <summary>Lo que el exportador lee de Revit, ya en metros y en el origen elegido.</summary>
public sealed record DatosProyecto
{
    /// <summary>Campos de Información del proyecto con clave del contrato (name, number, clientName…).</summary>
    public required IReadOnlyDictionary<string, string> Informacion { get; init; }
    public required OrigenCoordenadas Origen { get; init; }
    /// <summary>Posición del origen elegido en coordenadas internas (m).</summary>
    public required Punto3 OrigenEnInterno { get; init; }
    public required double AnguloNorteReal { get; init; }
    public double? Latitud { get; init; }
    public double? Longitud { get; init; }
    public double? Elevacion { get; init; }
    public string? Lugar { get; init; }
    public double? ZonaHoraria { get; init; }
    public required IReadOnlyList<NivelExportado> Niveles { get; init; }
    public IReadOnlyList<MaterialExportado> Materiales { get; init; } = [];
    public IReadOnlyList<TipoExportado> Tipos { get; init; } = [];
    /// <summary>Ejemplares por categoría (OST_…): de aquí salen las capas que hay que crear.</summary>
    public IReadOnlyDictionary<string, int> Conteos { get; init; } = new Dictionary<string, int>();
    public IReadOnlyList<MuroExportado> Muros { get; init; } = [];
    public IReadOnlyList<AberturaExportada> Puertas { get; init; } = [];
    public IReadOnlyList<AberturaExportada> Ventanas { get; init; } = [];
    public IReadOnlyList<HuecoExportado> Huecos { get; init; } = [];
    public IReadOnlyList<LosaExportada> Suelos { get; init; } = [];
    public IReadOnlyList<LosaExportada> Techos { get; init; } = [];
    public IReadOnlyList<CubiertaExportada> Cubiertas { get; init; } = [];
    public IReadOnlyList<ColumnaExportada> Columnas { get; init; } = [];
    public IReadOnlyList<VigaExportada> Vigas { get; init; } = [];
    public IReadOnlyList<CimentacionExportada> Cimentaciones { get; init; } = [];
    public IReadOnlyList<EscaleraExportada> Escaleras { get; init; } = [];
    public IReadOnlyList<BarandillaExportada> Barandillas { get; init; } = [];
    public IReadOnlyList<HabitacionExportada> Habitaciones { get; init; } = [];
    public IReadOnlyList<EjemplarFamiliaExportado> Familias { get; init; } = [];
    public IReadOnlyList<FormaGenericaExportada> FormasGenericas { get; init; } = [];
    public IReadOnlyList<InstalacionExportada> Instalaciones { get; init; } = [];
    public IReadOnlyList<TopografiaExportada> Topografia { get; init; } = [];
    /// <summary>Cuerpos de los elementos que viajan como Forma: clave → malla.</summary>
    public IReadOnlyDictionary<string, MallaExportada> Geometrias { get; init; } = new Dictionary<string, MallaExportada>();
    public IReadOnlyList<OmitidoExportado> Omitidos { get; init; } = [];
}

/// <summary>Material de Revit. Color de 0 a 1; transparencia y brillo de 0 a 1.</summary>
public sealed record MaterialExportado(
    string UniqueId, string Nombre, string? Clase, double Rojo, double Verde, double Azul,
    double? Transparencia, double? Brillo, string? PatronSuperficie, string? PatronCorte,
    TramaExportada? TramaSuperficie = null, TramaExportada? TramaCorte = null, TexturaExportada? Textura = null,
    string? NombreTextura = null, string? MapaGenerado = null);

/// <summary>Capa de CompoundStructure, del exterior al interior (o de arriba a abajo).</summary>
public sealed record CapaExportada(string Funcion, string? MaterialUniqueId, double Espesor, bool EsNucleo);

/// <summary>Tipo de Revit (ElementType) con sus capas si las tiene.</summary>
public sealed record TipoExportado(
    string UniqueId, string Categoria, string? Familia, string Nombre, string Clase, double? Ancho,
    IReadOnlyList<CapaExportada> Capas);

/// <summary>De dónde sale el paquete (manifest.json).</summary>
public sealed record OrigenPaquete
{
    public required string VersionProductor { get; init; }
    public required string RevitVersion { get; init; }
    public required string RevitBuild { get; init; }
    public string? Idioma { get; init; }
    public required string Archivo { get; init; }
    public string? Titulo { get; init; }
    public required string IdDocumento { get; init; }
    public bool? Colaborativo { get; init; }
    public required DateTimeOffset Fecha { get; init; }
}

/// <summary>Arma model.json y manifest.json según schema/v4.</summary>
public static class PaqueteProyecto
{
    public static readonly string[] CamposInformacion =
        ["name", "number", "clientName", "address", "status", "issueDate", "author", "organizationName", "buildingName"];

    /// <summary>
    /// Fase 18 · las categorías que se eligieron al exportar (y la clave de vínculos): Archicad solo propone borrar
    /// lo que falta de una categoría que sí se exportó, no lo que simplemente no se pidió esta vez.
    /// </summary>
    public static void AnadirCategorias(JsonObject modelo, IEnumerable<string> categorias) =>
        modelo["exportedCategories"] = new JsonArray(categorias.Order(StringComparer.Ordinal).Select(c => (JsonNode)c!).ToArray());

    public static JsonObject Modelo(DatosProyecto datos)
    {
        var proyecto = new JsonObject();
        foreach (var campo in CamposInformacion)
        {
            if (datos.Informacion.TryGetValue(campo, out var valor) && (campo == "name" || !string.IsNullOrWhiteSpace(valor)))
            {
                proyecto[campo] = valor;
            }
        }
        proyecto["name"] ??= "";

        var ubicacion = new JsonObject
        {
            ["origin"] = datos.Origen.ValorContrato(),
            ["originInInternal"] = Punto(datos.OrigenEnInterno),
            ["angleToTrueNorth"] = Redondear(datos.AnguloNorteReal, 9),
        };
        if (datos.Latitud is { } lat) ubicacion["latitude"] = Redondear(lat, 9);
        if (datos.Longitud is { } lon) ubicacion["longitude"] = Redondear(lon, 9);
        if (datos.Elevacion is { } elev) ubicacion["elevation"] = Redondear(elev, 6);
        if (!string.IsNullOrWhiteSpace(datos.Lugar)) ubicacion["placeName"] = datos.Lugar;
        if (datos.ZonaHoraria is { } zona) ubicacion["timeZone"] = zona;

        var niveles = new JsonArray();
        foreach (var nivel in datos.Niveles)
        {
            niveles.Add(new JsonObject
            {
                ["uniqueId"] = nivel.UniqueId,
                ["name"] = nivel.Nombre,
                ["elevation"] = Redondear(nivel.Cota, 6),
                ["isBuildingStory"] = nivel.EsPlantaDeEdificio,
            });
        }

        var materiales = new JsonArray();
        foreach (var m in datos.Materiales)
        {
            var material = new JsonObject
            {
                ["uniqueId"] = m.UniqueId,
                ["name"] = m.Nombre,
                ["color"] = new JsonObject { ["red"] = Redondear(m.Rojo, 4), ["green"] = Redondear(m.Verde, 4), ["blue"] = Redondear(m.Azul, 4) },
            };
            if (!string.IsNullOrWhiteSpace(m.Clase)) material["materialClass"] = m.Clase;
            if (m.Transparencia is { } t) material["transparency"] = Redondear(t, 4);
            if (m.Brillo is { } b) material["shininess"] = Redondear(b, 4);
            material["surfaceForegroundPattern"] = m.PatronSuperficie;
            material["cutForegroundPattern"] = m.PatronCorte;
            if (m.TramaSuperficie is { } ts) material["surfacePattern"] = Tramas.Json(ts);
            if (m.TramaCorte is { } tc) material["cutPattern"] = Tramas.Json(tc);
            if (m.Textura is { } tx) material["texture"] = Tramas.Json(tx);
            if (m.NombreTextura is { } nt) material["textureName"] = nt;
            if (m.MapaGenerado is { } mg) material["proceduralMap"] = mg;
            materiales.Add(material);
        }

        var tipos = new JsonArray();
        foreach (var t in datos.Tipos)
        {
            var tipo = new JsonObject
            {
                ["uniqueId"] = t.UniqueId,
                ["category"] = t.Categoria,
                ["name"] = t.Nombre,
                ["kind"] = t.Clase,
            };
            if (!string.IsNullOrWhiteSpace(t.Familia)) tipo["familyName"] = t.Familia;
            if (t.Ancho is { } ancho) tipo["width"] = Redondear(ancho, 6);
            if (t.Capas.Count > 0)
            {
                var capas = new JsonArray();
                foreach (var c in t.Capas)
                {
                    capas.Add(new JsonObject
                    {
                        ["function"] = c.Funcion,
                        ["materialUniqueId"] = c.MaterialUniqueId,
                        ["thickness"] = Redondear(c.Espesor, 6),
                        ["isCore"] = c.EsNucleo,
                    });
                }
                tipo["layers"] = capas;
            }
            tipos.Add(tipo);
        }

        var elementos = new JsonObject();
        if (datos.Muros.Count > 0)
        {
            elementos["walls"] = new JsonArray(datos.Muros.Select(m => (JsonNode)Muro(m)).ToArray());
        }
        if (datos.Puertas.Count > 0)
        {
            elementos["doors"] = new JsonArray(datos.Puertas.Select(a => (JsonNode)Abertura(a)).ToArray());
        }
        if (datos.Ventanas.Count > 0)
        {
            elementos["windows"] = new JsonArray(datos.Ventanas.Select(a => (JsonNode)Abertura(a)).ToArray());
        }
        if (datos.Huecos.Count > 0)
        {
            elementos["openings"] = new JsonArray(datos.Huecos.Select(h => (JsonNode)Hueco(h)).ToArray());
        }
        if (datos.Suelos.Count > 0)
        {
            elementos["floors"] = new JsonArray(datos.Suelos.Select(l => (JsonNode)Losa(l)).ToArray());
        }
        if (datos.Techos.Count > 0)
        {
            elementos["ceilings"] = new JsonArray(datos.Techos.Select(l => (JsonNode)Losa(l)).ToArray());
        }
        if (datos.Cubiertas.Count > 0)
        {
            elementos["roofs"] = new JsonArray(datos.Cubiertas.Select(c => (JsonNode)Cubierta(c)).ToArray());
        }
        if (datos.Columnas.Count > 0)
        {
            elementos["columns"] = new JsonArray(datos.Columnas.Select(c => (JsonNode)Columna(c)).ToArray());
        }
        if (datos.Vigas.Count > 0)
        {
            elementos["beams"] = new JsonArray(datos.Vigas.Select(v => (JsonNode)Viga(v)).ToArray());
        }
        if (datos.Cimentaciones.Count > 0)
        {
            elementos["foundations"] = new JsonArray(datos.Cimentaciones.Select(c => (JsonNode)Cimentacion(c)).ToArray());
        }
        if (datos.Escaleras.Count > 0)
        {
            elementos["stairs"] = new JsonArray(datos.Escaleras.Select(e => (JsonNode)Escalera(e)).ToArray());
        }
        if (datos.Barandillas.Count > 0)
        {
            elementos["railings"] = new JsonArray(datos.Barandillas.Select(b => (JsonNode)Barandilla(b)).ToArray());
        }
        if (datos.Habitaciones.Count > 0)
        {
            elementos["rooms"] = new JsonArray(datos.Habitaciones.Select(h => (JsonNode)Habitacion(h)).ToArray());
        }
        if (datos.Familias.Count > 0)
        {
            elementos["familyInstances"] = new JsonArray(datos.Familias.Select(f => (JsonNode)Familia(f)).ToArray());
        }
        if (datos.FormasGenericas.Count > 0)
        {
            elementos["genericForms"] = new JsonArray(datos.FormasGenericas.Select(f => (JsonNode)FormaGenerica(f)).ToArray());
        }
        if (datos.Topografia.Count > 0)
        {
            elementos["topography"] = new JsonArray(datos.Topografia.Select(t => (JsonNode)Topografia(t)).ToArray());
        }
        if (datos.Instalaciones.Count > 0)
        {
            elementos["mep"] = new JsonArray(datos.Instalaciones.Select(i => (JsonNode)Instalacion(i)).ToArray());
        }
        if (datos.Omitidos.Count > 0)
        {
            elementos["skipped"] = new JsonArray(datos.Omitidos.Select(o => (JsonNode)new JsonObject
            {
                ["uniqueId"] = o.UniqueId, ["category"] = o.Categoria, ["reason"] = o.Motivo,
            }).ToArray());
        }

        var modelo = new JsonObject
        {
            ["schemaVersion"] = Contrato.VersionEsquema,
            ["project"] = proyecto,
            ["location"] = ubicacion,
            ["levels"] = niveles,
            ["materials"] = materiales,
            ["types"] = tipos,
        };
        if (datos.Geometrias.Count > 0)
        {
            var geometrias = new JsonObject();
            foreach (var (clave, malla) in datos.Geometrias.OrderBy(p => p.Key, StringComparer.Ordinal))
            {
                geometrias[clave] = new JsonObject
                {
                    ["vertices"] = new JsonArray(malla.Vertices.Select(v => (JsonNode)Punto(v)).ToArray()),
                    ["faces"] = new JsonArray(malla.Caras.Select(c => (JsonNode)new JsonArray(c.Select(i => (JsonNode)i).ToArray())).ToArray()),
                    ["isClosed"] = malla.Cerrada,
                };
            }
            modelo["geometries"] = geometrias;
        }
        modelo["elements"] = elementos;
        return modelo;
    }

    private static JsonObject Muro(MuroExportado m)
    {
        var muro = new JsonObject
        {
            ["uniqueId"] = m.UniqueId,
            ["category"] = "OST_Walls",
            ["route"] = m.Ruta,
            ["kind"] = m.Clase,
            ["typeUniqueId"] = m.TipoUniqueId,
            ["levelUniqueId"] = m.NivelUniqueId,
            ["locationCurve"] = Curva(m.Curva),
            ["locationLine"] = m.LineaUbicacion,
            ["width"] = Redondear(m.Ancho, 6),
            ["orientation"] = Punto(m.Orientacion),
            ["flipped"] = m.Volteado,
            ["baseOffset"] = Redondear(m.DesfaseBase, 6),
            ["height"] = Redondear(m.Altura, 6),
            ["topLevelUniqueId"] = m.NivelSuperiorUniqueId,
            ["topOffset"] = Redondear(m.DesfaseSuperior, 6),
            ["heightSource"] = m.FuenteAltura,
            ["isStructural"] = m.Estructural,
        };
        if (m.ElementId is { } id) muro["elementId"] = id;
        if (m.PadreApiladoUniqueId is { } padre) muro["stackedParentUniqueId"] = padre;
        if (!string.IsNullOrWhiteSpace(m.Familia)) muro["familyName"] = m.Familia;
        if (!string.IsNullOrWhiteSpace(m.NombreTipo)) muro["typeName"] = m.NombreTipo;
        if (m.ClaveGeometria is { } clave) muro["geometryKey"] = clave;
        muro["mark"] = string.IsNullOrWhiteSpace(m.Marca) ? null : m.Marca;
        muro["comments"] = string.IsNullOrWhiteSpace(m.Comentarios) ? null : m.Comentarios;
        return muro;
    }

    private static JsonObject Abertura(AberturaExportada a)
    {
        var abertura = new JsonObject
        {
            ["uniqueId"] = a.UniqueId,
            ["category"] = a.Categoria,
            ["route"] = "N",
            ["typeUniqueId"] = a.TipoUniqueId,
            ["familyName"] = a.Familia,
            ["typeName"] = a.NombreTipo,
        };
        if (a.ElementId is { } id) abertura["elementId"] = id;
        if (a.NivelUniqueId is { } nivel) abertura["levelUniqueId"] = nivel;
        abertura["hostUniqueId"] = a.AnfitrionUniqueId;
        abertura["location"] = Punto(a.Ubicacion);
        abertura["distanceAlongHost"] = Redondear(a.DistanciaAnfitrion, 6);
        abertura["width"] = Redondear(a.Ancho, 6);
        abertura["height"] = Redondear(a.Alto, 6);
        abertura["widthSource"] = a.FuenteAncho;
        abertura["heightSource"] = a.FuenteAlto;
        abertura["sillHeight"] = Redondear(a.Alfeizar, 6);
        abertura["facingFlipped"] = a.CaraVolteada;
        abertura["handFlipped"] = a.ManoVolteada;
        abertura["mirrored"] = a.Espejada;
        abertura["facingOrientation"] = Punto(a.Cara);
        abertura["handOrientation"] = Punto(a.Mano);
        abertura["mark"] = string.IsNullOrWhiteSpace(a.Marca) ? null : a.Marca;
        abertura["comments"] = string.IsNullOrWhiteSpace(a.Comentarios) ? null : a.Comentarios;
        return abertura;
    }

    private static JsonObject Hueco(HuecoExportado h)
    {
        var hueco = new JsonObject
        {
            ["uniqueId"] = h.UniqueId,
            ["category"] = h.Categoria,
            ["route"] = "N",
        };
        if (h.ElementId is { } id) hueco["elementId"] = id;
        if (h.NivelUniqueId is { } nivel) hueco["levelUniqueId"] = nivel;
        hueco["hostUniqueId"] = h.AnfitrionUniqueId;
        hueco["boundary"] = new JsonObject
        {
            ["points"] = new JsonArray(h.Contorno.Select(p => (JsonNode)Punto(p)).ToArray()),
        };
        hueco["isRectangular"] = h.EsRectangular;
        if (h.CotaInferior is { } abajo) hueco["bottomElevation"] = Redondear(abajo, 6);
        if (h.CotaSuperior is { } arriba) hueco["topElevation"] = Redondear(arriba, 6);
        return hueco;
    }

    private static JsonObject Losa(LosaExportada l)
    {
        var losa = new JsonObject
        {
            ["uniqueId"] = l.UniqueId,
            ["category"] = l.Categoria,
            ["route"] = l.Ruta,
            ["typeUniqueId"] = l.TipoUniqueId,
            ["levelUniqueId"] = l.NivelUniqueId,
        };
        if (l.ElementId is { } id) losa["elementId"] = id;
        if (!string.IsNullOrWhiteSpace(l.Familia)) losa["familyName"] = l.Familia;
        if (!string.IsNullOrWhiteSpace(l.NombreTipo)) losa["typeName"] = l.NombreTipo;
        losa["outline"] = new JsonArray(l.Contorno.Select(b => (JsonNode)Bucle(b)).ToArray());
        losa["offset"] = Redondear(l.Desfase, 6);
        losa["referenceFace"] = l.CaraReferencia;
        losa["thickness"] = Redondear(l.Espesor, 6);
        losa["isShapeEdited"] = l.FormaEditada;
        if (l.Pendiente is { } pendiente) losa["slopeAngle"] = Redondear(pendiente, 9);
        losa["isStructural"] = l.Estructural;
        if (l.ClaveGeometria is { } clave) losa["geometryKey"] = clave;
        if (l.Area is { } area) losa["area"] = Redondear(area, 6);
        if (l.Caja is { } caja) losa["boundingBox"] = Caja(caja);
        losa["mark"] = string.IsNullOrWhiteSpace(l.Marca) ? null : l.Marca;
        losa["comments"] = string.IsNullOrWhiteSpace(l.Comentarios) ? null : l.Comentarios;
        return losa;
    }

    private static JsonObject Cubierta(CubiertaExportada c)
    {
        var cubierta = new JsonObject
        {
            ["uniqueId"] = c.UniqueId,
            ["category"] = "OST_Roofs",
            ["route"] = c.Ruta,
            ["typeUniqueId"] = c.TipoUniqueId,
            ["levelUniqueId"] = c.NivelUniqueId,
            ["kind"] = c.Clase,
        };
        if (c.ElementId is { } id) cubierta["elementId"] = id;
        if (!string.IsNullOrWhiteSpace(c.Familia)) cubierta["familyName"] = c.Familia;
        if (!string.IsNullOrWhiteSpace(c.NombreTipo)) cubierta["typeName"] = c.NombreTipo;
        cubierta["baseOffset"] = Redondear(c.DesfaseBase, 6);
        cubierta["thickness"] = Redondear(c.Espesor, 6);
        if (c.Bordes.Count > 0)
        {
            cubierta["edges"] = new JsonArray(c.Bordes.Select(b =>
            {
                var borde = new JsonObject { ["curve"] = Curva(b.Curva), ["definesSlope"] = b.DefinePendiente };
                if (b.Pendiente is { } pendiente) borde["slopeAngle"] = Redondear(pendiente, 9);
                borde["overhang"] = Redondear(b.Alero, 6);
                borde["offset"] = Redondear(b.Desfase, 6);
                return (JsonNode)borde;
            }).ToArray());
        }
        if (c.Huecos.Count > 0) cubierta["holes"] = new JsonArray(c.Huecos.Select(b => (JsonNode)Bucle(b)).ToArray());
        if (c.ClaveGeometria is { } clave) cubierta["geometryKey"] = clave;
        if (c.Caja is { } caja) cubierta["boundingBox"] = Caja(caja);
        cubierta["mark"] = string.IsNullOrWhiteSpace(c.Marca) ? null : c.Marca;
        cubierta["comments"] = string.IsNullOrWhiteSpace(c.Comentarios) ? null : c.Comentarios;
        return cubierta;
    }

    internal static JsonObject Bucle(BucleExportado b)
    {
        var bucle = new JsonObject { ["points"] = new JsonArray(b.Puntos.Select(p => (JsonNode)Punto(p)).ToArray()) };
        if (b.Arcos.Count > 0)
        {
            bucle["arcs"] = new JsonArray(b.Arcos.Select(a => (JsonNode)new JsonObject
            {
                ["begIndex"] = a.Inicio, ["endIndex"] = a.Fin, ["arcAngle"] = Redondear(a.Angulo, 9),
            }).ToArray());
        }
        return bucle;
    }

    private static JsonObject Base(string uniqueId, long? elementId, string categoria, string ruta, string tipo,
        string nivel, string? familia, string? nombreTipo)
    {
        var e = new JsonObject
        {
            ["uniqueId"] = uniqueId,
            ["category"] = categoria,
            ["route"] = ruta,
            ["typeUniqueId"] = tipo,
            ["levelUniqueId"] = nivel,
        };
        if (elementId is { } id) e["elementId"] = id;
        if (!string.IsNullOrWhiteSpace(familia)) e["familyName"] = familia;
        if (!string.IsNullOrWhiteSpace(nombreTipo)) e["typeName"] = nombreTipo;
        return e;
    }

    private static void Final(JsonObject e, string? material, string? clave, CajaExportada? caja, string? marca, string? comentarios)
    {
        if (material is not null) e["materialUniqueId"] = material;
        if (clave is not null) e["geometryKey"] = clave;
        if (caja is not null) e["boundingBox"] = Caja(caja);
        e["mark"] = string.IsNullOrWhiteSpace(marca) ? null : marca;
        e["comments"] = string.IsNullOrWhiteSpace(comentarios) ? null : comentarios;
    }

    private static JsonObject Seccion(SeccionExportada s) => s.Forma == "circular"
        ? new JsonObject { ["shape"] = "circular", ["diameter"] = Redondear(s.Ancho, 6) }
        : new JsonObject { ["shape"] = "rectangular", ["width"] = Redondear(s.Ancho, 6), ["depth"] = Redondear(s.Fondo, 6) };

    private static JsonObject Columna(ColumnaExportada c)
    {
        var e = Base(c.UniqueId, c.ElementId, c.Categoria, c.Ruta, c.TipoUniqueId, c.NivelUniqueId, c.Familia, c.NombreTipo);
        e["location"] = Punto(c.Ubicacion);
        e["rotation"] = Redondear(c.Giro, 9);
        e["section"] = Seccion(c.Seccion);
        e["baseOffset"] = Redondear(c.DesfaseBase, 6);
        e["height"] = Redondear(c.Altura, 6);
        e["topLevelUniqueId"] = c.NivelSuperiorUniqueId;
        if (c.DesfaseSuperior is { } arriba) e["topOffset"] = Redondear(arriba, 6);
        if (c.Inclinado is { } eje) e["slanted"] = Curva(eje);
        e["isStructural"] = c.Estructural;
        Final(e, c.MaterialUniqueId, c.ClaveGeometria, c.Caja, c.Marca, c.Comentarios);
        return e;
    }

    private static JsonObject Viga(VigaExportada v)
    {
        var e = Base(v.UniqueId, v.ElementId, "OST_StructuralFraming", v.Ruta, v.TipoUniqueId, v.NivelUniqueId, v.Familia, v.NombreTipo);
        e["axis"] = Curva(v.Eje);
        e["section"] = Seccion(v.Seccion);
        e["rotation"] = Redondear(v.Giro, 9);
        e["zJustification"] = v.JustificacionZ;
        e["yJustification"] = v.JustificacionY;
        e["zOffset"] = Redondear(v.DesfaseZ, 6);
        e["yOffset"] = Redondear(v.DesfaseY, 6);
        Final(e, v.MaterialUniqueId, v.ClaveGeometria, v.Caja, v.Marca, v.Comentarios);
        return e;
    }

    private static JsonObject Cimentacion(CimentacionExportada c)
    {
        var e = Base(c.UniqueId, c.ElementId, "OST_StructuralFoundation", c.Ruta, c.TipoUniqueId, c.NivelUniqueId, c.Familia, c.NombreTipo);
        e["kind"] = c.Clase;
        e["thickness"] = Redondear(c.Espesor, 6);
        e["topElevation"] = Redondear(c.CotaSuperior, 6);
        if (c.Ubicacion is { } p) e["location"] = Punto(p);
        if (c.Clase == "isolated") e["rotation"] = Redondear(c.Giro, 9);
        if (c.Ancho is { } ancho) e["width"] = Redondear(ancho, 6);
        if (c.Largo is { } largo) e["length"] = Redondear(largo, 6);
        if (c.MuroUniqueId is not null) e["hostWallUniqueId"] = c.MuroUniqueId;
        if (c.Contorno.Count > 0) e["outline"] = new JsonArray(c.Contorno.Select(b => (JsonNode)Bucle(b)).ToArray());
        Final(e, c.MaterialUniqueId, c.ClaveGeometria, c.Caja, c.Marca, c.Comentarios);
        return e;
    }

    private static JsonObject Escalera(EscaleraExportada s)
    {
        var e = Base(s.UniqueId, s.ElementId, "OST_Stairs", s.Ruta, s.TipoUniqueId, s.NivelUniqueId, s.Familia, s.NombreTipo);
        if (s.NivelSuperiorUniqueId is not null) e["topLevelUniqueId"] = s.NivelSuperiorUniqueId;
        e["baseElevation"] = Redondear(s.CotaBase, 6);
        e["topElevation"] = Redondear(s.CotaSuperior, 6);
        e["actualRiserHeight"] = Redondear(s.Contrahuella, 6);
        e["actualTreadDepth"] = Redondear(s.Huella, 6);
        if (s.Tramos.Count > 0)
        {
            e["runs"] = new JsonArray(s.Tramos.Select(t => (JsonNode)new JsonObject
            {
                ["uniqueId"] = t.UniqueId,
                ["path"] = new JsonArray(Punto(t.Inicio), Punto(t.Fin)),
                ["width"] = Redondear(t.Ancho, 6),
                ["riserCount"] = t.Contrahuellas,
                ["baseElevation"] = Redondear(t.CotaBase, 6),
                ["topElevation"] = Redondear(t.CotaSuperior, 6),
            }).ToArray());
        }
        if (s.Descansos.Count > 0)
        {
            e["landings"] = new JsonArray(s.Descansos.Select(d => (JsonNode)new JsonObject
            {
                ["uniqueId"] = d.UniqueId,
                ["outline"] = Bucle(d.Contorno),
                ["elevation"] = Redondear(d.Cota, 6),
                ["thickness"] = Redondear(d.Espesor, 6),
            }).ToArray());
        }
        Final(e, null, s.ClaveGeometria, s.Caja, s.Marca, s.Comentarios);
        return e;
    }

    private static JsonObject Barandilla(BarandillaExportada b)
    {
        var e = Base(b.UniqueId, b.ElementId, "OST_StairsRailing", "G", b.TipoUniqueId, b.NivelUniqueId, b.Familia, b.NombreTipo);
        e["path"] = new JsonArray(b.Camino.Select(c => (JsonNode)Curva(c)).ToArray());
        e["height"] = Redondear(b.Altura, 6);
        e["hostUniqueId"] = b.AnfitrionUniqueId;
        Final(e, null, b.ClaveGeometria, b.Caja, b.Marca, b.Comentarios);
        return e;
    }

    private static JsonObject Habitacion(HabitacionExportada h)
    {
        var e = new JsonObject
        {
            ["uniqueId"] = h.UniqueId,
            ["category"] = "OST_Rooms",
            ["route"] = "N",
            ["levelUniqueId"] = h.NivelUniqueId,
        };
        if (h.ElementId is { } id) e["elementId"] = id;
        e["name"] = h.Nombre;
        e["number"] = h.Numero;
        e["department"] = string.IsNullOrWhiteSpace(h.Departamento) ? null : h.Departamento;
        e["occupancy"] = string.IsNullOrWhiteSpace(h.Ocupacion) ? null : h.Ocupacion;
        e["boundaryLocation"] = h.Limite;
        e["boundary"] = new JsonArray(h.Contorno.Select(b => (JsonNode)Bucle(b)).ToArray());
        e["area"] = Redondear(h.Area, 4);
        e["perimeter"] = Redondear(h.Perimetro, 4);
        e["volume"] = h.Volumen is { } v ? Redondear(v, 4) : null;
        e["baseOffset"] = Redondear(h.DesfaseBase, 6);
        e["upperLimitUniqueId"] = h.LimiteSuperiorUniqueId;
        e["limitOffset"] = Redondear(h.DesfaseLimite, 6);
        e["unboundedHeight"] = Redondear(h.AlturaSinLimite, 6);
        if (h.PuntoEtiqueta is { } p) e["labelPoint"] = Punto(p);
        e["comments"] = string.IsNullOrWhiteSpace(h.Comentarios) ? null : h.Comentarios;
        return e;
    }

    private static JsonObject Familia(EjemplarFamiliaExportado f)
    {
        var e = Base(f.UniqueId, f.ElementId, f.Categoria, "G", f.TipoUniqueId, f.NivelUniqueId, f.Familia, f.NombreTipo);
        // Base omite los nombres vacíos, pero el contrato los exige en un ejemplar de familia.
        e["familyName"] = f.Familia;
        e["typeName"] = f.NombreTipo;
        e["location"] = Punto(f.Ubicacion);
        e["rotation"] = Redondear(f.Giro, 9);
        e["mirrored"] = f.Espejado;
        e["facingFlipped"] = f.CaraInvertida;
        e["handFlipped"] = f.ManoInvertida;
        e["size"] = Punto(f.Tamano);
        e["hostUniqueId"] = f.AnfitrionUniqueId;
        if (f.GrupoUniqueId is { } grupo) e["groupUniqueId"] = grupo;
        if (f.OpcionDisenoUniqueId is { } opcion) e["designOptionUniqueId"] = opcion;
        e["geometryKey"] = f.ClaveGeometria;
        e["mark"] = string.IsNullOrWhiteSpace(f.Marca) ? null : f.Marca;
        e["comments"] = string.IsNullOrWhiteSpace(f.Comentarios) ? null : f.Comentarios;
        return e;
    }

    private static JsonObject FormaGenerica(FormaGenericaExportada f)
    {
        var e = new JsonObject { ["uniqueId"] = f.UniqueId, ["category"] = f.Categoria, ["route"] = "G" };
        if (f.ElementId is { } id) e["elementId"] = id;
        if (!string.IsNullOrWhiteSpace(f.Familia)) e["familyName"] = f.Familia;
        if (f.NivelUniqueId is { } nivel) e["levelUniqueId"] = nivel;
        if (f.GrupoUniqueId is { } grupo) e["groupUniqueId"] = grupo;
        e["isInPlace"] = true;
        // El cuerpo ya va en coordenadas del modelo: transformación identidad.
        e["transform"] = new JsonObject
        {
            ["origin"] = Punto(new Punto3(0, 0, 0)),
            ["basisX"] = Punto(new Punto3(1, 0, 0)),
            ["basisY"] = Punto(new Punto3(0, 1, 0)),
            ["basisZ"] = Punto(new Punto3(0, 0, 1)),
        };
        e["geometryKey"] = f.ClaveGeometria;
        e["comments"] = string.IsNullOrWhiteSpace(f.Comentarios) ? null : f.Comentarios;
        return e;
    }

    private static JsonObject Topografia(TopografiaExportada t)
    {
        var e = new JsonObject { ["uniqueId"] = t.UniqueId, ["category"] = t.Categoria, ["route"] = "N" };
        if (t.ElementId is { } id) e["elementId"] = id;
        if (!string.IsNullOrWhiteSpace(t.NombreTipo)) e["typeName"] = t.NombreTipo;
        if (t.NivelUniqueId is { } nivel) e["levelUniqueId"] = nivel;
        e["boundary"] = new JsonArray(t.Contorno.Select(p => (JsonNode)Punto(p)).ToArray());
        e["points"] = new JsonArray(t.Puntos.Select(p => (JsonNode)Punto(p)).ToArray());
        if (t.Espesor is { } espesor and > 0) e["thickness"] = Redondear(espesor, 6);
        if (t.SubdivisionDe is { } host) e["subdivisionOfUniqueId"] = host;
        e["comments"] = string.IsNullOrWhiteSpace(t.Comentarios) ? null : t.Comentarios;
        return e;
    }

    private static JsonObject Instalacion(InstalacionExportada i)
    {
        var e = new JsonObject { ["uniqueId"] = i.UniqueId, ["category"] = i.Categoria, ["route"] = "G", ["system"] = i.Sistema };
        if (i.ElementId is { } id) e["elementId"] = id;
        if (!string.IsNullOrWhiteSpace(i.Familia)) e["familyName"] = i.Familia;
        if (!string.IsNullOrWhiteSpace(i.NombreTipo)) e["typeName"] = i.NombreTipo;
        if (i.NivelUniqueId is { } nivel) e["levelUniqueId"] = nivel;
        if (i.Eje is { } eje) e["axis"] = Curva(eje);
        if (i.Seccion is { } seccion) e["section"] = Seccion(seccion);
        e["systemName"] = string.IsNullOrWhiteSpace(i.NombreSistema) ? null : i.NombreSistema;
        e["geometryKey"] = i.ClaveGeometria;
        e["mark"] = string.IsNullOrWhiteSpace(i.Marca) ? null : i.Marca;
        e["comments"] = string.IsNullOrWhiteSpace(i.Comentarios) ? null : i.Comentarios;
        return e;
    }

    private static JsonObject Curva(Curva3 c)
    {
        var curva = new JsonObject
        {
            ["type"] = c.EsArco ? "arc" : "line",
            ["start"] = Punto(c.Inicio),
            ["end"] = Punto(c.Fin),
        };
        if (c.EsArco)
        {
            curva["center"] = Punto(c.Centro!.Value);
            curva["radius"] = Redondear(c.Radio!.Value, 6);
            curva["normal"] = Punto(c.Normal!.Value);
            curva["arcAngle"] = Redondear(c.Angulo!.Value, 9);
        }
        return curva;
    }

    private static JsonObject Caja(CajaExportada c) => new() { ["min"] = Punto(c.Min), ["max"] = Punto(c.Max) };

    internal static JsonObject Curva(Curva2 c)
    {
        var curva = new JsonObject
        {
            ["type"] = c.EsArco ? "arc" : "line",
            ["start"] = Punto(c.Inicio),
            ["end"] = Punto(c.Fin),
        };
        if (c.EsArco)
        {
            curva["center"] = Punto(c.Centro!.Value);
            curva["radius"] = Redondear(c.Radio!.Value, 6);
            curva["arcAngle"] = Redondear(c.Angulo!.Value, 9);
        }
        return curva;
    }

    public static JsonObject Manifiesto(OrigenPaquete origen, OrigenCoordenadas coordenadas, int niveles,
        IReadOnlyDictionary<string, int>? conteos = null)
    {
        var revit = new JsonObject { ["versionNumber"] = origen.RevitVersion, ["versionBuild"] = origen.RevitBuild };
        if (!string.IsNullOrWhiteSpace(origen.Idioma)) revit["language"] = origen.Idioma;
        var fuente = new JsonObject { ["fileName"] = origen.Archivo, ["documentUniqueId"] = origen.IdDocumento };
        if (!string.IsNullOrWhiteSpace(origen.Titulo)) fuente["title"] = origen.Titulo;
        if (origen.Colaborativo is { } colaborativo) fuente["isWorkshared"] = colaborativo;

        return new JsonObject
        {
            ["schemaVersion"] = Contrato.VersionEsquema,
            ["producer"] = new JsonObject { ["name"] = "BimBridge.Revit", ["version"] = origen.VersionProductor },
            ["revit"] = revit,
            ["source"] = fuente,
            ["exportedAt"] = origen.Fecha.ToString("yyyy-MM-ddTHH:mm:sszzz"),
            ["coordinateOrigin"] = coordenadas.ValorContrato(),
            ["units"] = new JsonObject { ["length"] = Contrato.UnidadLongitud, ["angle"] = Contrato.UnidadAngulo },
            ["counts"] = Conteos(niveles, conteos),
        };
    }

    private static JsonObject Conteos(int niveles, IReadOnlyDictionary<string, int>? conteos)
    {
        var resultado = new JsonObject { ["levels"] = niveles };
        foreach (var (categoria, n) in (conteos ?? new Dictionary<string, int>()).OrderBy(p => p.Key, StringComparer.Ordinal))
        {
            resultado[categoria] = n;
        }
        return resultado;
    }

    /// <summary>Nombre de carpeta válido en Windows a partir del título del modelo.</summary>
    public static string NombreCarpeta(string titulo)
    {
        var invalidos = new HashSet<char>(Path.GetInvalidFileNameChars()) { '<', '>', ':', '"', '/', '\\', '|', '?', '*' };
        var limpio = new string(titulo.Select(c => invalidos.Contains(c) || char.IsControl(c) ? '_' : c).ToArray()).Trim(' ', '.');
        return (limpio.Length == 0 ? "modelo" : limpio) + ".bimbridge";
    }

    private static JsonObject Punto(Punto2 p) => new() { ["x"] = Redondear(p.X, 6), ["y"] = Redondear(p.Y, 6) };

    private static JsonObject Punto(Punto3 p) =>
        new() { ["x"] = Redondear(p.X, 6), ["y"] = Redondear(p.Y, 6), ["z"] = Redondear(p.Z, 6) };

    private static double Redondear(double valor, int decimales) => Math.Round(valor, decimales) + 0.0;
}
