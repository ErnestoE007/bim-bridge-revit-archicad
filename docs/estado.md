# Estado por fase

## Fase 0 · Fundaciones, entorno y pruebas de viabilidad · terminada (16-oct-2026)

| Tarea | Estado |
|---|---|
| Decidir C# o pyRevit | ✓ C# .NET 8 ([ADR 0001](adr/0001-lenguaje-revit-csharp.md)) |
| Estructura del repositorio y agentes del plan | ✓ 15 agentes adaptados en `agentes/`; falta copiarlos a `.claude/agents/` (ver `agentes/README.md`) |
| Add-in base de Revit (cinta *BIM Bridge*, *Exportar* y *Probar conexión*) | ✓ Instalado en tu Revit 2026; *Probar conexión* respondió Archicad 29 build 3000 y Tapir 1.7.1 (16-oct-2026) |
| "Hola" con `ShowAlert` + `alertType: information` | ✓ Funcionó en tu equipo el 16-oct-2026 (Archicad 29, Python 3.11.9) |
| Guiones de P1, P2, P4, P5 y P6, y procedimiento de P3 | ✓ Las 6 superadas el 16-oct-2026 ([resumen](spikes/README.md)) |
| Instalar Tapir ≥ 1.7 y confirmar con `GetAddOnVersion` | ✓ `hola.py` lo comprobó antes de mostrar el aviso |
| Confirmar los nombres de API del plan | ✓ Los 26 compilan contra RevitAPI 2026 ([lista](revitlookup.md)); RevitLookup queda para mirar valores en cada fase |
| Construir el Caso Patrón en Revit | ✓ `Caso Patron.rvt`: el botón hizo 17/17 pasos y lo demás se completó a mano el 16-oct-2026 ([especificación](../caso_patron/especificacion.md), [a mano](../caso_patron/a_mano.md)). Límites conocidos: V3 usa ventana normal, pilar Ø40 rectangular, barandilla "Panel de vidrio" |
| `git init`, pre-commit y guardarraíles de git | Pendiente: tu carpeta no permite ejecutar git desde aquí |

**Criterios de aceptación:** las 6 pruebas documentadas en `docs/spikes/`, el Caso Patrón
abre en Revit 2026 y el "hola" funciona. ✓ Los tres cumplidos.

## Fase 1 · Contrato de datos, glosario y validación · terminada

| Criterio | Resultado |
|---|---|
| El `model.json` del Caso Patrón (escrito a mano) valida | ✓ `py archicad\validar_paquete.py caso_patron\caso_patron.bimbridge` |
| `referenceLine: "OutsideFace"` se rechaza antes de Archicad | ✓ `test_rechaza_referenceLine_OutsideFace` (y también `referenceLineLocation: "OutsideFace"`) |
| Zona sin `geometry` se rechaza | ✓ `test_rechaza_zona_sin_geometry` (y el `polygonCoordinates` suelto de la v3) |

Entregado: glosario, esquemas v4 de los 7 tipos de archivo + 5 de `config/`, validador de
paquete con integridad de referencias, generador de validadores de Tapir (268 comandos),
cliente que no envía nada inválido, informe JSON + HTML, `mapping_state.json` con huella
de contenido, y `config/` de ejemplo que el código lee. 97 pruebas Python y 8 de C#.

## Fase 2 · Proyecto, pisos, coordenadas y unidades · terminada (16-oct-2026)

| Tarea | Estado |
|---|---|
| Unidades con `UnitUtils.ConvertFromInternalUnits(…, UnitTypeId.Meters)` | ✓ `Exportacion/Unidades.cs` |
| Origen elegible (punto base de proyecto, reconocimiento, interno) | ✓ Diálogo al pulsar *Exportar*; marco en `Core/Coordenadas.cs` |
| Latitud, longitud, elevación y norte real → `SetGeoLocation` | ✓ Revit: `ExportadorProyecto`; Archicad: `bimbridge_ac/ubicacion.py`. Confirmado: el Caso Patrón exporta -12° y Archicad queda en 78°, igual que la vista Norte real de Revit |
| Solo niveles con `LEVEL_IS_BUILDING_STORY` pasan a pisos | ✓ Los demás salen en el resumen y en el informe como omitidos |
| Pisos sin destruir (`GetStories` → plan → confirmación → `SetStories`) | ✓ `bimbridge_ac/pisos.py`: empareja por nombre y cota, conserva los que no están en Revit, avisa si un piso existente cambiaría de posición |
| Información del proyecto → campos de Archicad | ✓ `bimbridge_ac/info_proyecto.py` con los identificadores reales de Archicad 29. Límite: con Tapir 1.7.1 el campo propio "Fecha de emisión" se crea la primera vez, pero Archicad no lo devuelve al leer, así que el informe avisa de que no puede comprobarlo; los campos *FULLNAME* los calcula Archicad y no se escriben |
| Aviso a más de 10 km | ✓ En el resumen de exportación |
| Prueba con el Caso Patrón en tu equipo | ✓ 16-oct-2026: 4 pisos exactos (-3,00 / 0,00 / 3,20 / 6,40), Ref. alero fuera, Lima, norte bien; un piso "Cubierta" creado a mano en Archicad se conservó al reimportar |

**Criterios de aceptación:** ✓ los cuatro cumplidos.

Pruebas: 121 Python y 29 C#. Uso: *Exportar* en Revit escribe
`Documentos\BIM Bridge\<modelo>.bimbridge`; en Archicad, `py -3.11 archicad\importar_proyecto.py <paquete> [--ver]`.

## Fase 3 · Atributos: capas, materiales, compuestos y perfiles · terminada (16-oct-2026)

| Tarea | Estado |
|---|---|
| Capas según `config/layers.json`, creadas si faltan | ✓ `bimbridge_ac/atributos.py`; salen de los elementos, los tipos y el conteo por categoría del manifiesto |
| Materiales de Revit → superficies y materiales de construcción | ✓ Con regla de `config/materials.json` se usa el material indicado; sin regla se crea `RVT - <nombre>` con el color de Revit |
| Rellenos | Se buscan por nombre. Si el patrón de Revit no existe en Archicad, se avisa y el material queda con el relleno por defecto (crear rellenos vectoriales necesita su geometría) |
| Compuestos de muros, losas y cubiertas | ✓ Capas, espesores, núcleo y material real de Archicad; un compuesto del usuario con el mismo nombre y otras capas no se toca (se crea `RVT - <nombre>`) |
| Categorías de zona | ✓ Una por departamento de habitación |
| Idempotente | ✓ La segunda importación no crea nada |
| Perfiles | Pasa a la fase de columnas y vigas: salen de sus secciones `profile` |
| Combinaciones de capas | Pasa a la fase de vistas: salen de las plantillas de vista |
| Prueba con el Caso Patrón en tu equipo | ✓ 17 capas, 6 compuestos; Ladrillo 25 en AC29 = Yeso 0,02 · Ladrillo 0,15 · Lana mineral 0,07 · Yeso 0,02 (mismo orden que Revit); segunda ejecución sin cambios |
| Pendiente menor | RVT - Yeso y RVT - Lana mineral quedan sin trama de corte; OST_RoofSoffit y OST_StackedWalls sin regla en `config/layers.json` |

Uso: *Exportar* en Revit (ahora incluye materiales y tipos con capas) y en Archicad
`py -3.11 archicad\importar_atributos.py <paquete> [--ver]`.

## Fase 4 · Interfaz base · terminada (16-oct-2026)

| Tarea | Estado |
|---|---|
| Revit: ventana «Exportar a Archicad», 4 pasos con «Paso X de 4» | ✓ `Interfaz/AsistenteExportar.xaml`; la lógica está en `BimBridge.Core/Interfaz/AsistenteModelo.cs` y se prueba sin Revit |
| Paso 1 · Qué exportar | ✓ Casillas por categoría en Modelo / Vistas y planos / Tablas / Datos, con conteo; perfiles «Solo modelo», «Modelo + planos», «Todo» |
| Paso 2 · Mapeos | ✓ Tipo → favorito y familia → objeto GDL; ámbar si falta; sugerencia del favorito u objeto más parecido de tu Archicad abierto; importar y exportar JSON. Se guardan en `config/` |
| Paso 3 · Opciones | ✓ Origen, carpeta de salida y «abrir la importación en Archicad al terminar» (P6 superada) |
| Paso 4 · Revisión y exportar | ✓ Resumen, avisos, progreso por etapa y Cancelar. El paquete se escribe aparte y solo sustituye al anterior al final |
| Archicad: paleta «Importar desde Revit» (`ShowScriptUI`) | ✓ `archicad/importar_desde_revit.py`: elegir paquete → vista previa → importar con progreso y Cancelar → informe con pestañas Hecho / Omitido / Errores y botón «Mostrar» |
| Lo destructivo pide confirmación | ✓ Renombrar o mover pisos existentes exige marcar «Entiendo y quiero aplicarlo» |
| Cancelar deja Archicad consistente | ✓ Se para entre etapas; lo hecho queda en «Creado» y lo no hecho en «Omitido» |
| Teclado y contraste ≥ 4,5:1 | ✓ Colores del sistema de diseño; el ámbar va de fondo con texto #92400E. La revisión con teclado en tu equipo queda para la Fase 19 (interfaz completa) |
| Prueba en tu equipo (exportar e importar el Caso Patrón sin ayuda) | ✓ 16-oct-2026: exportó, la paleta se abrió sola e importó sin errores. Corregido: la paleta se cerraba si Revit quedaba delante; el texto de ejemplo de Revit («Nombre de proyecto») vaciaba el nombre en Archicad (ahora un valor vacío nunca borra) |

Hoy las casillas de elementos (puertas, ventanas…) se cuentan pero sus elementos llegan en sus fases.
Las preferencias del asistente quedan en `%AppData%\BimBridge\preferencias.json`.

## Fase 5 · Muros · terminada (17-oct-2026)

| Tarea | Estado |
|---|---|
| Línea de ubicación → cara exterior | ✓ `archicad/bimbridge_ac/muros.py`: se dibuja siempre con `Outside` y desfase 0 (P4); la cara exterior sale de la línea de Revit, el ancho, las capas y `Wall.Orientation` (las 6 líneas) |
| Estructura | ✓ Favorito mapeado si existe en Archicad; si no, el compuesto de la etapa de atributos; si no, básico del ancho de Revit |
| Altura real | ✓ Restricción superior → enlazado al piso de Archicad (`relativeTopStory`); unido a cubierta o losa → altura fija hasta la Z más alta, con aviso |
| Curvos | ✓ `arcAngle` con signo; la normal exterior se toma en el punto medio del arco. Archicad 29 no guarda arcos horarios (los da la vuelta sin voltear el muro): esos se dibujan desde la otra cara con el compuesto «X (invertido)» |
| Apilados | ✓ Un muro por miembro, con su tipo, base y altura |
| Cortina | ✓ Forma con el cuerpo de paneles y montantes (malla en coordenadas del modelo). La opción IFC queda para la vía híbrida (Fase 17) |
| Piso y capa | ✓ Piso por nombre del nivel (o el de debajo si el nivel no es planta); capa por `config/layers.json` |
| `mapping_state.json` | ✓ En `Documentos\BIM Bridge\estado\`: repetir no duplica; lo cambiado en Revit se modifica; lo borrado a mano en Archicad se vuelve a crear; lo borrado en Revit no se borra en Archicad (se avisa) |
| Comprobación tras crear | ✓ Línea ±1 mm, piso, base, altura, espesor, lado exterior (por la planta del muro) y orden de capas; longitud y área de una cara al 0,5 % |
| Revit | ✓ `Exportacion/ExportadorMuros.cs`; la lógica sin Revit en `BimBridge.Core/Muros.cs` |
| Prueba en tu equipo con el Caso Patrón | ✓ 17-oct-2026: 18 muros + muro cortina sin errores; las 6 líneas de ubicación, los 2 volteados y los 2 curvos pasan la comprobación ±1 mm, lado exterior y longitud 0,5 %. Planta baja y Planta 1 revisadas a ojo. Corregido en la prueba: tipo de muro apilado (OST_StackedWalls) fuera del paquete; relectura con `fields`; nombres de cantidades del informe; arcos horarios. Pendiente opcional: superponer el DWG de Revit |

## Fase 6 · Puertas, ventanas y huecos · probada en tu equipo (17-oct-2026)

| Tarea | Estado |
|---|---|
| P7 · cómo coloca Archicad 29 una puerta | ✓ `centerOffset` desde el inicio del muro sobre su cara exterior (arco en curvos); `oSide` falso abre a la derecha de inicio→fin; bisagra en el fin si `oSide` ≠ `reflected`; sin `sillHeight` queda en 0,10 (`docs/spikes/resultados/P7.json`) |
| Revit | ✓ `Exportacion/ExportadorAberturas.cs`: anfitrión, centro, distancia sobre el muro, ancho y alto (ejemplar → tipo → geometría, con su fuente), alféizar, volteos y los vectores `FacingOrientation` / `HandOrientation`. Huecos en muro con su contorno en el alzado del muro; patinillos y huecos de suelo con su contorno en planta |
| Archicad | ✓ `archicad/bimbridge_ac/aberturas.py`, nueva etapa «Puertas, ventanas y huecos» tras los muros: proyecta el centro de Revit sobre el muro tal como quedó en Archicad, elige lado y bisagra por los vectores, alféizar desde la base del muro, favorito mapeado → «Puerta/Ventana genérica» → herramienta por defecto, capa por `config/layers.json` |
| Huecos en muro | ✓ `CreateOpenings` en el centro del hueco, en el eje del muro, a la cota de su borde inferior. Patinillos y huecos de suelo se omiten con motivo: llegan con las losas |
| Comprobación tras crear | ✓ Posición, ancho, alto, alféizar, lado de apertura y bisagra ±1 mm |
| `mapping_state.json` | ✓ Repetir no duplica; si cambia la puerta o su muro, se borra y se vuelve a crear |
| Prueba en tu equipo con el Caso Patrón | ✓ 17-oct-2026: 4 puertas, 3 ventanas y el hueco en muro sin errores; las 4 puertas abren hacia el mismo lado y con la bisagra en el mismo lado que en Revit; ventanas y hueco en su sitio. Corregido: Archicad no deja cambiar la capa de un hueco (se queda en la de la herramienta Hueco). Tu Revit tiene el hueco en muro y el patinillo repetidos (ID 168507/168788 y 168514/168795) |

## Fase 7 · Losas, cielos rasos y cubiertas · probada en tu equipo (17-oct-2026)

- Revit: `ExportadorLosas.cs` (suelos, cielos rasos y cubiertas con contorno, huecos, área de Revit y caja 3D);
  Archicad: `bimbridge_ac/losas.py`, etapa «Losas, cielos rasos y cubiertas» de la paleta.
- Prueba P8 (`spikes/p8_losas_cubiertas.py`): `level` de CreateSlabs/CreateRoofs es cota absoluta; Archicad corta
  los aleros perpendiculares al faldón (Revit a plomo): la comprobación de la caja lo descuenta.
- Suelo y cielo raso planos → losa nativa (referencia arriba / abajo). Con pendiente o puntos editados → Forma.
- Cubierta con todos los bordes a la misma pendiente → multiplano; con un solo borde con pendiente → de un agua;
  el resto (extrusión, pendientes distintas) → Forma. El boceto de Revit es la línea del alero: alero 0.
- Los patinillos que atraviesan una losa la agujerean; un hueco repetido (misma caja ±1 mm) no se duplica.
- Resultado en tu equipo: 6 creados, 0 errores, áreas iguales a las de Revit (±0,5 %), cajas de las cubiertas
  dentro de 1 cm.
- Corregido tras la prueba: el tipo del cielo raso no viajaba en el paquete (`ExportadorAtributos` toma ahora la
  categoría del ejemplar). Compilado y probado el 20-oct-2026: el compuesto «Yeso 1,5» llega con el cielo raso.
- Los patinillos no agujerean cubiertas (solo losas y cielos rasos).

## Fase 8 · Pilares, vigas y cimentaciones · probada en tu equipo (20-oct-2026)

- Revit: `ExportadorEstructura.cs` (pilares arquitectónicos y estructurales, vigas, zapatas aisladas y corridas,
  losas de cimentación; sección de la geometría original; armaduras solo se cuentan y avisan).
  Archicad: `bimbridge_ac/estructura.py`, etapa «Columnas, vigas y cimentaciones».
- Pruebas P9, P9b y P9c (`spikes/p9_*.py`, `spikes/p9c_seccion_inclinada.py`): `coordinates.z` de CreateColumns
  y `zCoordinate` de CreateBeams son cotas absolutas; `slantDirectionAngle` es absoluto (0 → cabeza hacia +y);
  en un pilar inclinado la sección gira en planta `axisRotationAngle + slantDirectionAngle` (P9c, sección
  0,3 × 0,6, seis casos que cuadran al milímetro). Archicad corta los pilares inclinados en horizontal; Revit, en
  perpendicular al eje: se avisa y la caja se compara con la que debe tener en Archicad.
- Zapata aislada → pilar corto; zapata corrida y losa de cimentación → losa con la cara superior a su cota.
- Justificación Y «Origen» de las vigas rectangulares = centro (sin aviso). Z «Origen» → «Superior» con aviso.
- Resultado en tu equipo: 3 pilares (uno girado 30°, uno inclinado) y 3 vigas, 0 errores; cotas ±1 mm y cajas
  ±1 cm contra Revit. Su Caso Patrón no tiene cimentaciones (probadas solo con el paquete sintético).

## Fase 9 · Escaleras y barandillas · probada en tu equipo (22-oct-2026)

- Revit: `ExportadorEscaleras.cs` (tramos rectos con su eje sacado de la huella en planta, contrahuellas y cotas
  absolutas; descansos con contorno, cota de la cara superior y espesor; cuerpo de respaldo en `geometryKey`;
  barandillas siempre con su cuerpo, pasamanos incluidos). Archicad: `bimbridge_ac/escaleras.py`, etapa
  «Escaleras y barandillas».
- Prueba P10 (`spikes/p10_escaleras.py`): la línea base de CreateStairs es el borde IZQUIERDO al subir; una
  polilínea en U reparte los peldaños a su manera, así que cada tramo recto es una escalera recta y cada descanso
  una losa. Las medidas se releen con propiedades (texto con coma decimal); GetDetailsOfElements no lee escaleras.
- Prueba P10b (`spikes/p10b_huella.py`): CreateStairs ignora `treadDepth`; Archicad calcula la huella con sus reglas
  a partir de la contrahuella (con «huella fija» en los valores por defecto aún es peor). Si la línea de paso
  releída no cuadra con Revit, los tramos y descansos de esa escalera se borran y va como Forma con su cuerpo
  exacto, con aviso; la siguiente importación va directa a Forma.
- Tramos curvos o compensados → Forma. Barandillas → Forma (Tapir no crea barandillas).
- Resultado en tu equipo: recta Sótano → Planta baja nativa (16 contrahuellas, huella 30 cm, como en Revit);
  la U (contrahuella 16,8 cm, huella 28 cm; Archicad la daba de 29,6 cm) como Forma; 4 barandillas como Forma;
  0 errores. Ojo: en su Revit la escalera recta arranca a −0,17 y llega a +2,50 (no de −3,00 a 0,00) y tiene 16
  contrahuellas en vez de 17: es así en el modelo de Revit y se traslada tal cual.

## Fase 10 · Habitaciones → zonas · probada en tu equipo (22-oct-2026)

- Revit: `ExportadorHabitaciones.cs` (contorno por la cara de acabado con sus huecos, nombre, número, departamento,
  ocupación, área, límite superior y desfase, punto de etiqueta). Archicad: `bimbridge_ac/zonas.py`, etapa
  «Habitaciones → zonas».
- Prueba P11 (`spikes/p11_zonas.py`): una zona manual mide exactamente su polígono («Área Medida»). Tapir no deja
  fijar altura ni cota: salen del favorito («Zona Genérica»: cota del piso, 3,00 m). Por eso la altura distinta de
  Revit es aviso, no error. La categoría de zona sale del departamento (o de la ocupación) y la crea la etapa
  Atributos. Si cambia el nombre o el contorno, la zona se borra y se crea de nuevo.
- Comprobación: nombre, número y área medida dentro del 0,5 % contra el área de Revit.
- Resultado en tu equipo: 6 zonas en Planta baja, 0 errores, áreas iguales a Revit (22,21 · 22,15 · 22,57 · 7,56 ·
  14,88 · 30,80 m²). Tres habitaciones llevan un hueco pequeño (un pilar dentro); Archicad calcula 22,10 m² en
  Estar al descontar con su regla, se avisa. Altura 3,00 m (favorito) frente a 3,20 m en Revit, avisado.

## Fase 11 · Mobiliario y familias · probada en tu equipo (22-oct-2026)

- Revit: `ExportadorMobiliario.cs` (mobiliario, aparatos sanitarios y modelos genéricos). Cada ejemplar viaja con
  punto de inserción, giro, simetría, la caja de la familia y SIEMPRE su cuerpo exacto (`familia-<UniqueId>`); las
  familias in situ van a `genericForms` solo con su cuerpo; las anidadas, dentro de la que las contiene; los tipos se
  añaden al paquete. Grupos y opciones de diseño todavía no viajan. Archicad: `bimbridge_ac/mobiliario.py`, etapa
  «Mobiliario y familias».
- Prueba P12 (`spikes/p12_objetos.py`): la biblioteca de AC29 en español tiene 3504 objetos; los primeros que salen al
  buscar «mesa», «sofá», «cama» o «inodoro» son macros que no se pueden colocar. CreateObjects no aplica `dimensions`;
  A, B y ZZYZX se cambian con SetGDLParametersOfElements y no todos los objetos los respetan (la mesa de comedor fija
  fondo y alto, el sofá fija el alto, la silla ata A con B). El origen de cada objeto está en un sitio distinto
  (centro, esquina, centro de un lado).
- Regla: objeto GDL solo si hay mapeo y el nombre existe en GetAvailableLibraryParts (si no, aviso y Forma). Tras
  crearlo se mide su caja y se mueve (MoveElements) hasta que su centro y su base coinciden con el cuerpo de Revit;
  si el tamaño no cuadra, aviso. P12b (`spikes/p12b_colocar.py`) lo confirma en Archicad: centro y base al milímetro.
- Sin mapeo: Forma con el cuerpo exacto (nunca una caja). El piso de Archicad sale de la altura media del cuerpo, no
  del nivel de Revit (en su Revit la mesa, la silla y el sofá cuelgan del Sótano y están en Planta baja), con aviso.
- Resultado en tu equipo: 5 muebles y sanitarios + la jardinera in situ, los 6 como Forma exacta en Planta baja, 0
  errores, cajas iguales a las de Revit.

## Fase 11 · Tuberías y conductos (MEP) · probada en tu equipo (22-oct-2026)

- Prueba P13 (`spikes/p13_mep.py`): en tu Archicad 29, CreateMEPRoutingElements y CreateMEPElements responden
  «Failed to place» con cualquier dato (con y sin sección, tabla de preferencias o sistema), y dibujar a mano con
  Diseño → Herramientas de Ingeniería MEP → Tuberías → Recorrido de Tuberías da «Algunos tipos de elementos no se
  pueden crear en Archicad»: la licencia no incluye MEP. La biblioteca MEP y los 12 sistemas MEP sí están cargados.
- Por eso todo va como Forma con el cuerpo exacto de Revit, en «MEP - Fontanería» (tuberías, uniones, accesorios),
  «MEP - HVAC» (conductos, rejillas, equipos) o «MEP - Electricidad» (bandejas, tubos), según `config/layers.json`.
  La sección, el largo y el sistema de Revit quedan en el informe. Si algún día la licencia incluye MEP, el contrato
  ya trae eje, sección y sistema para crear tuberías nativas.
- Revit: `ExportadorInstalaciones.cs` (tuberías, conductos, flexibles, uniones, accesorios, rejillas, equipos
  mecánicos, bandejas y tubos eléctricos) → `elements.mep` con cuerpo (`mep-<UniqueId>`), eje, sección y sistema.
  Botón nuevo BIM Bridge → Pruebas → «Añadir tuberías»: añade al Caso Patrón ya construido 3 tuberías (agua fría
  horizontal y montante, desagüe Ø110) y 2 conductos (400 × 300 y Ø250) en Planta baja sin tocar lo demás.
- Archicad: `bimbridge_ac/instalaciones.py`, etapa «Tuberías y conductos». El piso sale de la altura media del cuerpo.
- Resultado en tu equipo: 5 de 5 como Forma exacta (cajas iguales a Revit al milímetro), 0 errores, guardado
  16:39. Siguiente del plan: topografía.

## Fase 12 · Terreno (topografía) · probada en tu equipo (22-oct-2026)
- Prueba P14 (`spikes/p14_mallas.py`): en una malla de Archicad las z de `polygonCoordinates` y `sublines` son
  relativas al piso y a `level`; un punto de cota suelto se manda como línea de nivel de un solo punto; el fondo con
  faldón queda a cota del piso + level − skirtLevel.
- Revit: `ExportadorTopografia.cs` → `elements.topography`. Del sólido topográfico se toma la cara superior: el
  contorno son sus aristas exteriores y los puntos de cota los demás vértices. Los recortes que hacen otros elementos
  en el terreno (huecos, rebajes) no se pasan. Espesor del tipo; subdivisiones como malla propia. La superficie
  topográfica antigua usa sus puntos de borde y sus puntos (1,00 m de espesor, con aviso).
- Archicad: `bimbridge_ac/terreno.py`, etapa «Terreno», capa «Terreno». El piso sale de la altura media de la
  superficie (el del Caso Patrón cuelga del Sótano en Revit y va a Planta baja, con aviso). Comprobación: cada punto
  de Revit se relee de Archicad y tiene que estar a ±5 mm.
- Resultado en tu equipo: 1 malla con 4 puntos de contorno y 5 de cota (−0,50 a 0,80 m), fondo a −1,50, 0 errores,
  todos los puntos dentro de ±5 mm. Guardado 18:54.

## Fase 13 · Propiedades, clasificaciones y datos BIM · probada en tu equipo (23-oct-2026)
- Pruebas P15 y P15b (`spikes/p15_propiedades.py`, `spikes/p15b_definiciones.py`): CreatePropertyDefinitions falla
  («failed to create the property») si no lleva valor por defecto. Una propiedad propia solo admite valor en los
  elementos cuya clasificación está en su disponibilidad. SetPropertyValuesOfElements recibe texto: los números con
  punto («12,5» se queda en 12). Al releer, números con punto («12.500») y longitudes, áreas y volúmenes con coma
  («2,75»). Las propiedades Sí/No no aceptan «true» ni «Sí». Sistemas de clasificación y clasificar: funcionan.
- Revit: `ExportadorParametros.cs` lee los parámetros de `config/parameters_whitelist.json` (comunes + por categoría;
  en el ejemplar y, si no está, en el tipo) de cada elemento del paquete → `parameters` en cada elemento y
  `parameterDefinitions` en el modelo. Longitud, área y volumen en m, m², m³; las listas (Función) y las referencias
  (Fase de creación) como el texto de Revit.
- Archicad: `bimbridge_ac/propiedades.py`, etapa «Propiedades y clasificaciones», la última. Grupo de propiedades
  «Revit»; cada parámetro es una propiedad de su tipo (texto, entero, número, longitud, área, volumen; los Sí/No como
  texto «Sí»/«No»), disponible para todas las clasificaciones. El «Código de montaje» clasifica el elemento en el
  sistema «Revit - Código de montaje». Valores en lotes de 500; después se releen y se comparan con Revit.
- Cambiar un parámetro en Revit ya no rehace el elemento en Archicad: solo se reescribe su propiedad.
- Resultado en tu equipo: 15 parámetros en 69 elementos; 62 escritos y comprobados, 0 errores, ningún elemento
  rehecho. 7 sin escribir porque no son un elemento propio en Archicad (los 4 muros apilados se reparten en sus
  miembros, los 2 patinillos van dentro de las losas y la escalera en U). Tu modelo no tiene códigos de montaje: la
  clasificación está probada solo con el paquete de pruebas. Guardado 20:36.
- Pendiente: elegir los parámetros desde la ventana de Revit (hoy se editan en `config/parameters_whitelist.json`),
  opciones de diseño, propiedades IFC y campos calculados como expresiones.

## Fase 14 · Vistas y anotaciones · probada en tu equipo (28 y 29-oct-2026)
- Vistas (`vistas.py`, `ExportadorVistas.cs`, views.json): 16 vistas, 0 errores, en Mapa de Vistas → «Revit»/{Plantas,
  Secciones, Alzados, Detalles, Hojas de trabajo}. P16d: GetViewSettings devuelve renovationFilterGuid como
  {"guid": …} → `validacion_tapir._corregir`. P16e: la raíz del PublicViewMap envuelve la carpeta del proyecto;
  `carpeta()` baja a ella. Guardado 21:00 del 28-oct.
- Prueba P17 (`spikes/p17_anotaciones.py`): CreateTexts (coordenada + floorIndex, altura en mm), CreateLabels (exige
  texto; con parentElementId es asociativa y Archicad lleva begCoordinate al elemento), CreateLineElements, CreateArcs y
  CreateHatches dibujan en la ventana activa (planta, sección u hoja de trabajo); DeleteElements también. En una sección
  x = distancia a lo largo de su derecha desde el origen del modelo, y = cota absoluta. GetDetailsOfElements de Line,
  Arc y Hatch no cumple el esquema publicado de Tapir: se lee sin validar.
- Revit: `ExportadorAnotaciones.cs` + `Anotaciones.cs` (ProyectorVista planta/corte/dibujo) → `views[].annotations`
  con texto, etiqueta, cota, línea de detalle y región rellena.
- Archicad: `bimbridge_ac/anotaciones.py`, etapa «Anotaciones». Estado de mapeo con `kind: annotation` y `place`
  (`piso:N` o `db:<guid>`); al reimportar se deja lo igual y se borra y rehace lo cambiado. Se omiten las cotas y las
  etiquetas de habitación.
- Resultado en tu equipo: 9 creadas (4 textos, 5 etiquetas asociadas), 6 omitidas (4 etiquetas de habitación, 2 cotas),
  0 errores. Guardado 10:39 del 29-oct. Su Revit tiene texto/etiquetas repetidos 4 veces; el texto de etiqueta de Revit
  llega con los valores pegados («2.10000.9000»).
- Siguiente del plan: hojas → planos (Layouts) → hecho en la Fase 15.

## Fase 15 · Hojas → Planos · probada en tu equipo (29-oct-2026)
- Prueba P18 (`spikes/p18_planos.py`, resultados P18/P18b/P18c/P18_borrar.json): CreateLayout recibe tamaño y
  márgenes en MILÍMETROS (no metros); masterNavigatorItemId elige el Maestro; CreateLayoutSubset lo crea pero responde
  «could not resolve its navigator item id» (se busca por nombre) y los subconjuntos no se pueden borrar por API.
  Dibujos: coordenadas en metros desde la esquina inferior izquierda del papel; clipPolygon en coordenadas del Plano;
  `pos` leído = donde cae el origen del modelo de la vista. CreateDrawings NO deja el origen en una posición
  predecible (en el Caso Patrón, position + (15,40; 3,29) m/escala en plantas y (30,25; 21,99) m/escala en
  secciones): tras crearlo se fija `pos` con SetDetailsOfElements, que no mueve el recorte. Los dibujos solo se borran
  con su Plano delante (ChangeWindow windowType Layout). SetLayoutSettings rechaza el tamaño («Size can only be
  changed on master layouts»): solo nombre, número y customData.
- Revit: `ExportadorHojas.cs` + `Hojas.cs` → sheets.json con cajetín, parámetros, carpetas del navegador, vistas
  colocadas (marco, número de detalle, título, `viewOrigin` = origen del plano 2D de la vista en la hoja por ajuste
  afín de 3 puntos), tablas y revisiones. Perfil «Modelo + planos».
- Archicad: `bimbridge_ac/planos.py`, etapa «Planos» (última). Estado de mapeo con `kind: layout` y `kind: drawing`
  (`place` = `db:<plano>`, origen = vista del Mapa de Vistas). Un dibujo que no queda en su sitio se registra como
  pendiente para rehacerlo sin duplicarlo.
- `bimbridge_ac/capas.py`: con la combinación «07 Plantas - Estructural» todas las capas de BIM Bridge estaban
  ocultas/bloqueadas y SetPropertyValuesOfElements fallaba en los 192 valores. Durante `importar()` se muestran y
  desbloquean (CreateLayers overwriteExisting) las capas de lo ya importado y al final se restauran.
- Resultado en tu equipo: 4 planos, 6 dibujos, 3 tablas omitidas, 0 errores; propiedades 62 elementos sin errores.
  Guardado 11:52 del 29-oct. Se borró a mano el subconjunto «P18 subconjunto» de la prueba.
- Siguiente del plan: tablas de planificación (hecho, Fase 16).

## Fase 16 · Tablas de planificación · probada en tu equipo (29-oct-2026)
- Sin API para Listados Interactivos (nivel C del plan): cada ViewSchedule va a `schedules/<nombre>.json` (definición:
  campos, filtros, orden, totales; y celdas formateadas con anchos de columna y altos de fila en metros de papel).
  Revit: `Tablas.cs` + `ExportadorTablas.cs`; categoría `OST_Schedules` en el catálogo (perfil «Todo»).
- Revit 2026: GetTableData/GetCellText de una tabla no regenerada falla en un comando ReadOnly («Changes are disabled
  for the active document»): ExportarCommand pasa a TransactionMode.Manual y lee vistas, hojas y tablas dentro de una
  transacción que se deshace (RollBack). BuiltInCategory/BuiltInParameter son Int64 en 2026: nada de `(int)` al
  convertirlos.
- Archicad: `bimbridge_ac/tablas.py`. Cada tabla se presenta a Vistas, Anotaciones y Planos como una vista
  «Schedule» (`bimbridgeTable`): hoja de trabajo «Tabla - <nombre>» en Revit/Tablas a 1:100 (papel × 100), líneas y
  textos con claves `uid#parte` (estado con sufijo `#…`; las que desaparecen se borran), y en su Plano con la esquina
  superior izquierda donde estaba en Revit (`outline` de la instancia). Texto `bold: false`; ancho estimado 0,7 ×
  altura por letra; si no cabe, widthFactor ≥ 0,75 y luego se reduce la altura.
- P19 (`spikes/p19_titulo_dibujo.py`): `titleLibraryPartIndex: -1` en SetDetailsOfElements quita el título del
  dibujo (se relee 0 y sin titleElementId). Las tablas se colocan sin título.
- P20 (`spikes/diag_existencia.py`): GetElementsByType solo ve la base de datos de la ventana activa. Con un Plano
  delante, todo lo importado parecía borrado y se intentaba recrear (63 errores, nada borrado). `preparar()` e
  `importar()` llaman a `vistas.abrir_planta` antes de leer o crear elementos. Comprobado reimportando con A-601
  delante: 0 errores.
- Resultado en tu equipo: 5 tablas, 3 colocadas en A-601, 0 errores. Guardado 12:48 del 29-oct.
- Siguiente del plan: lo que queda de propiedades (hecho, ver abajo).

## Fase 13 (resto) · Elección de parámetros, campos de tablas, calculados y opciones de diseño · probada en tu equipo (29-oct-2026)
- Revit, paso 3 del asistente: tabla «Parámetros que llegan como propiedades de Archicad» (`AsistenteModelo.FilasParametros`,
  `ListaElegida()`), con los parámetros con valor del modelo (`LectorModelo`: muestra de 30 ejemplares + sus tipos).
  Los campos de tablas (`PaqueteTablas.CamposPorCategoria`) van siempre. La elección se guarda en
  `config/parameters_whitelist.json` de la instalación (`ListaBlanca.Texto()`).
- Campos de tablas → propiedades: `propertyName` en cada campo de `schedule.schema.json`; `ListaBlanca.Con(...)` los
  añade a la lista.
- Campos calculados: Revit no expone la fórmula ni la fila de cada elemento. `ExportadorTablas.Calculados` duplica la
  tabla dentro de la transacción que se deshace, la desagrupa (IsItemized, sin orden ni totales), añade «Comentarios»
  con `BIMBRIDGE:<UniqueId>` en cada elemento y lee cada fila (formato sin símbolo, precisión 1e-6). FieldId se
  compara por `IntegerValue` (son objetos nuevos en cada llamada). Problemas → `%TEMP%\BimBridge_calculados.txt`.
- Opciones de diseño: `ExportadorOpciones.cs` (conjunto por OPTION_SET_ID, IsPrimary, nombre sin «<principal>») →
  `designOptions` del modelo y `designOptionUniqueId` en cada elemento. Archicad: `bimbridge_ac/opciones.py`, etapa
  «Opciones de diseño» tras Propiedades: CreateDesignOptionSets / CreateDesignOptions (id `R<n>`) /
  MoveElementsToDesignOptions y combinación «Revit - principales». No hay borrado por API: se reutilizan por nombre.
  `designOptionUniqueId` es campo volátil del hash (no rehace el elemento).
- IFC: SetIFCPropertiesOfElements de Tapir es solo AC25–27 → no posible en AC29.
- Arreglos: `capas.accesibles(c)` abre todas las capas ocultas/bloqueadas durante la importación (una Forma nueva
  nace en «Unidad Modelo - Formas», oculta y bloqueada en «07 Plantas - Estructural», y CreateMorphs fallaba con
  «failed to set its edge type»). SetPropertyValuesOfElements sin validar la respuesta: los fallos quedan por
  elemento. Spikes: `diag_huerfanos.py` (Formas/objetos fuera del estado; `borrar`), `diag_capas.py`,
  `diag_propiedad.py`.
- Resultado en tu equipo: 63 creados o actualizados, 0 errores; puertas con «Superficie de paso» 1,89 y «Anchura»
  0,90; la cama en «Conjunto de opciones 1 · A - Cama al norte». Guardado 16:42 del 29-oct. Pruebas: Python 291,
  C# 111.
- Siguiente del plan: revisiones en las hojas (hecho, ver abajo).

## Revisiones de las hojas · probadas en tu equipo (30-oct-2026)
- Tapir 1.7.x solo LEE revisiones (GetDocumentRevisions, GetRevisionIssues, GetRevisionChanges…): no hay forma de
  crear Emisiones ni Cambios. Las revisiones van como tabla dibujada: `tablas.de_revisiones(hojas)` crea una tabla
  sintética por hoja (Nº, Fecha, Descripción, Emitida por/a si hay) que pasa por Vistas, Anotaciones y Planos como
  las de Revit. UniqueId sintético = el de la hoja con su número de elemento XOR 0xFFFFFFFF (el contrato exige forma
  Revit). `lugar_revisiones`: donde `revisionSchedule` (nuevo en sheets.json: ScheduleSheetInstance con
  IsTitleblockRevisionSchedule) o esquina superior derecha del papel a 10 mm.
- Nubes: `RevisionCloud` → anotación `revisionCloud` (curvas del boceto, revisionNumber, arcLength de
  RevisionSettings.RevisionCloudSpacing). Archicad: CreatePolylines cerrada; cada tramo en festones de arcLength ×
  escala, arcAngle 2π/3 con signo = sentido del contorno (positivo = a la derecha de la cuerda; antihorario → fuera).
  P21 (`spikes/p21_nube.py`) lo comprobó en su Archicad. Etiqueta de una nube → texto suelto.
- Resultado: tabla de A-101 en su sitio, 0 errores; guardado 13:25. Pruebas: Python 293, C# 111.
- Siguiente del plan: vía híbrida (Fase 17).

## Fase 17 · Vía híbrida: fases, vinculados, DWG/PDF e IFC · probada en tu equipo (30-oct-2026)
- Fases: `Fases.cs` + `ExportadorFases` → parámetros «Fase de creación», «Fase de derribo», «Estado de reforma»
  (respecto a la última fase) y `model.phases`. Tapir no fija el estado de reforma (SetDetailsOfElements no lo
  tiene; renovationFilterGuid solo se lee): `propiedades.pasos_reforma` lo explica en el informe.
- Vinculados: `ExportadorVinculos` (RevitLinkInstance cargados, no reflejados) → `MarcoOrigen.DeVinculo` compone el
  marco del anfitrión con GetTotalTransform; cada ejemplar se exporta con `ExportarPaquete` en
  `links/<nombre>.bimbridge` (sin vistas/planos/tablas) y `model.links` lo lista. `contrato.leer_paquete` ignora
  `links/`. Archicad (`vinculos.py`, etapa «Modelos vinculados», fuera de `capas.accesibles`): SaveProject →
  copia del .pln anfitrión en «<proyecto> - vínculos/<vínculo>.pln» (vaciada la 1ª vez) → OpenProject → importación
  anidada (estado e informe propios en esa carpeta) → SaveProject → OpenProject anfitrión → CreateHotlinkNodes
  (AllStories) + CreateHotlinkInstances (0,0,0, piso 0, adjustLevelDiffs false, capa «Revit - Modelos vinculados»)
  o UpdateHotlinks si ya estaba (estado de mapeo, categoría OST_RvtLinks) → SaveProject.
- P22 (`spikes/p22_vinculo.py`): OpenProject descarta lo no guardado SIN preguntar; la paleta ScriptUI sobrevive al
  cambio de proyecto; el módulo .pln en el origen deja cada muro en su piso y cota exactos; el ejemplar nace en la
  capa por defecto (bloqueada). `spikes/diag_vinculos.py` lista módulos y muros vinculados.
- DWG/PDF: `VistaExportada.FormatoExterno` (3D → pdf, con cotas → dwg); `ExportadorVistasExternas` exporta a
  `external/` antes de escribir views.json (`externalFile`). Archicad: `vistas.externo` → omitido ruta H con la ruta
  (Archivo → Contenido Externo → Colocar Dibujo Externo…). El DWG de una planta con vínculo trae además el DWG del
  vínculo (xref) y un .pcp.
- Resultado: Estructura vecina (3 muros) colocada y actualizada sin duplicar; {3D}.pdf y Planta baja.dwg; 0
  errores; .pln guardado 15:44.
- IFC (casilla del paso 3, `Preferencias.PorIfc`): muros cortina y barandillas salen de `walls`/`railings` a
  `elements.ifc` (`Ifc.cs`: GlobalId = `ExportUtils.GetExportId` comprimido) y `ExportadorIfc` escribe
  `ifc/elementos.ifc` (IFC2x3 CV2, vista 3D aislada en transacción deshecha, opción `SitePlacement` =
  `BaseIfc(origen)`: Project/Shared/Internal). Los vínculos nunca van por IFC. Archicad (`ifc.py`, etapa «Elementos
  por IFC» antes de propiedades): borra lo previo (Forma o IFC, y las piezas `uid#ifc-N`) → IFCFileOperation merge →
  diferencia de GetAllElements → GetIFCIdsOfElements.externalIFCId subido por IfcRelAggregates/IfcRelNests hasta el
  GlobalId de Revit → capa de `capa_para` con SetDetailsOfElements → estado. `importacion._sin_los_de_ifc` quita
  esos uid de los «eliminados» de muros y escaleras.
- P23 (`spikes/p23_ifc.py`): merge = 1 Objeto por elemento IFC (el muro cortina con su panel dentro y externalIFCId
  del panel); capas nuevas «….Modelo IFC»; con la base por defecto llegaba girado ~12° y +3 m en z; con
  SitePlacement=Project coincide con las Formas (≤4 mm). Revierte reabriendo el .pln.
- Resultado IFC: 5 objetos, 0 errores, reimportación sin duplicar (232 elementos); .pln guardado 16:11. Pruebas:
  Python 312, C# 124.

## Fase 18 · Reimportación incremental · probada en tu equipo (31-oct-2026)
- Ya existía: huella por elemento en mapping_state (nuevo/cambiado/sin cambios), ModifyWalls en muros y borrar y
  recrear en el resto. Añadido:
- `eliminados.py` (etapa «Eliminados en Revit», tras terreno): estado `kind=element` cuyo uid (sin `#…`) no está en
  ningún `uniqueId` del paquete (recorrido recursivo, también tramos dentro de escaleras y `links`), de una categoría
  cubierta (`model.exportedCategories` de Revit ∪ las presentes; OST_Stairs cubre Run/Landings, VINCULOS →
  OST_RvtLinks) y vivo. Casilla «Borrar también en Archicad» en la vista previa (`plan_eliminados.borrar`);
  DeleteElements y lo que ya no existe (puertas de un muro borrado) cuenta como borrado. `sin_los_borrables` quita
  los avisos «ya no están» de cada etapa.
- Editado a mano: `archicadHash` en mapping_state (caja 3D al mm, tipo, piso, capa) al final de la importación
  (`_guardar_huellas`); en preparar se compara para lo que va a «actualizar» (introspección `_a_cambiar`) o borrar.
- Teamwork: `ReserveElements` de lo que cambia o se borra si `isTeamwork` (sin probar: no hay Teamwork).
- Sin reescrituras: propiedades relee y salta lo que ya coincide (`sin_cambios`); IFC lleva `ifcData` (huella del
  DATA sin IFCOWNERHISTORY) y no se fusiona si nada cambió; vínculos llevan sha256 de su model.json y no se reabren.
- P24 (`spikes/p24_prueba_incremental.py`): copia del paquete con 3 muros movidos y la puerta P1 quitada → 3 muros
  updated + 1 deleted, 185 unchanged, 0 errores; reimportar el real lo devolvió. .pln guardado 14:09. Pruebas:
  Python 317, C# 125.
- Siguiente: interfaz completa (Fase 19) — hecha, ver abajo.


## Fase 19 · Interfaz completa · probada en tu equipo (31-oct-2026)
- `PerfilesOficina` (Core): perfiles con nombre (marcadas, origen, PorIfc) en %AppData%\BimBridge\perfiles.json,
  Exportar/Importar JSON `{version, perfiles}`; no admite nombres de fábrica. AsistenteModelo: NombresPerfiles
  observable, GuardarPerfil/BorrarPerfil/ImportarPerfiles, `ClavesDelPerfil` (Preferencias.Desmarcadas relativo al
  perfil, también los propios).
- Paso 2: `FiltroMapeos`, `SoloSinMapear`, `MapeoVisible`, `TextoFiltroMapeos`; la ventana filtra con
  CollectionViewSource y solo refresca al cambiar el filtro (la fila no desaparece mientras se escribe).
- Ayuda de una línea en paso 3; Resumen por grupos con perfil, parámetros, IFC y reimportación. Catálogo:
  OST_FloorOpening ExportaHoy=true. Ventana 960×760.
- Archicad: `informe.pista()` rellena `hint` de todo skipped/error sin pista (tabla PISTAS + genéricas); la paleta
  la muestra («Qué hacer: …»). `importacion.guardar_proyecto` al final de cada importación (también cancelada):
  SaveProject salvo sin título (skipped con pista) o Teamwork; `informe.guardado` sale en la pantalla final.
- Ojo: Python 3.11 no admite «\\» dentro de una expresión de f-string (rompió la paleta en su PC): compilar con
  python3.11 -m py_compile antes de desplegar.
- Prueba: perfil guardado/borrado, filtro, exportar «Todo», importar → 191 sin cambios, 22 omitidos con pista,
  0 errores, .pln 15:01. Pruebas: Python 319, C# 128.
- Pendiente del plan: prueba con 3 usuarios reales; modelos grandes; entrega final (instalador único).


## Texturas y tramas iguales a Revit · probada en tu equipo (23-dic-2026)
- `AjustesImagen` (Core): brillo → atenuación con el color → tinte, todo en luz lineal; inversión también en luz lineal;
  `Correr` pasa el desplazamiento de los ejes del muro a los de la imagen girada. Clave de la combinación en el nombre
  del archivo (`<imagen>_<clave>.png`). Orden inversión + brillo juntos: sin medir.
- Contrato: `texture.rotation` en radianes, positivo = horario (como Revit); `proceduralMap` en el material.
- Archicad: `Textura.datos` da `rotationAngle` en GRADOS (Tapir lo pasa tal cual; también horario).
- `CreateSurfaces` con `overwriteExisting` no cambia la imagen de una superficie que ya tiene otra (Tapir 1.7.1
  conserva `texture.fileLoc` y responde bien). `_apartar` renombra la vieja a «… (imagen anterior)» por attributeId,
  se crea la nueva y `_pasar_materiales` reasigna `cutSurfaceIndex`.
- Archicad ancla la textura a un origen común del proyecto, no a cada muro: el desfase entre muros es distinto que en Revit.
- Tramas: líneas calculadas con FillGrid superpuestas a `CreateHatches`: coinciden las 4 de Casa Larrea y una con
  ángulo 30°, corrimiento y trazos.
- Abierto: `ChangeWindow` al plano A-101 de Caso Patron.pln no vuelve (> 9 min, Archicad ocupando un núcleo), también
  en una copia recién hecha. A-201, A-501 y A-601 abren en 1 s.


## Armado de acero en Revit · probado en tu equipo (24-dic-2026)
- Botones «Armar acero» y «Planilla de hierros» (pestaña BIM Bridge, panel Estructura). `BimBridge.Core/Armado`: una clase
  `TipoArmado` por elemento (campos, propuesta, revisión, barras y mallas en el marco del cuerpo); `ArmadoModelo` agrupa
  iguales y alimenta la ventana, que saca pestañas, listas y columnas de los campos. `BimBridge.Revit/Armado`:
  `LectorArmado` (medidas, apoyos, zapata y columna vecinas), `ConstructorArmado`, `ArmadorModelo`, `PlanillaHierros`.
- Añadir un elemento nuevo = otra clase en `TipoArmado.Todos` y su lectura en `LectorArmado`.
- Mínimos sismorresistentes de ACI 318, el valor más estricto donde depende de la carga. NO comprueba cargas. Ni ACI ni
  NEC-SE-HM están contrastadas con el documento: no se pudieron leer esos capítulos.
- Lo elegido se guarda en Comentarios («BIM Bridge · armado de <clase> · d=16; …»). Se avisa si incumple, pero deja armar. El
  acero ajeno solo se reemplaza si se marca la fila, con confirmación.
- Losas y muros: armadura por área. El resto: `Rebar.CreateFromCurves` con `BarTerminationsData`.
- `doc.Regenerate()` después de cada elemento: sin él, el fallo interno de la malla de un muro dejó con largo 0 TODAS las
  varillas de la transacción (planilla a 0 kg). No poner `REBAR_SYSTEM_LAYOUT_RULE` en la armadura por área.
- Elementos repetidos en el mismo sitio o tapados del todo por otro (volumen 0 tras unir) no se arman y se listan.
- `UnitTypeId.General` no admite precisión en las tablas: usar `UnitTypeId.Fixed`.
- Banco: `revit/tests/BimBridge.Revit.Banco` (sin WPF, compila sin Revit). `BIMBRIDGE_BANCO=tarea|modelo|salida`; tareas
  analizar, armar, armar-extras, revisar. Trabaja siempre sobre una copia.
- Prueba (24-dic): copia de Casa Larrea más losas, muros, columna redonda y escalera: 1.000 elementos armados dos veces con
  valores distintos, 0 errores, relectura igual en todos; peso de Revit a menos de un 5 % del calculado. 15 nervios fuera por
  repetidos o tapados. En la ventana: cambiar el Ø de abajo de 30 vigas ya armadas solo cambió ese dato. Pruebas C#: 186.
  Después de la prueba grande cambió la piel de las vigas (se parte a 12 m) y cambiar un Ø en lo ya armado.
- Límites: sin columnas inclinadas, elementos curvos ni zapatas escalonadas; los traslapos de columna se dibujan en la misma
  posición que la varilla de abajo; sin estribos dentro de la zapata. La armadura no viaja todavía a Archicad.
