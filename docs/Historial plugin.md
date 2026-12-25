# Historial del plugin BIM Bridge · Revit 2026 → Archicad 29

Última actualización: 24 de diciembre de 2026 (armado de toda la estructura en Revit).

Este documento resume todo lo que se ha hecho en el puente que pasa un modelo de Revit 2026 a Archicad 29: para qué
sirve, cómo se usa, qué se construyó en cada etapa, qué se probó en tu equipo, qué limitaciones se encontraron y qué
queda pendiente.

---

## 1. Qué es y cómo funciona

El puente tiene dos partes que se hablan por medio de una carpeta («paquete»):

1. **En Revit**, un complemento propio (pestaña **BIM Bridge** de la cinta) lee el modelo y escribe un paquete
   `Caso Patron.bimbridge` en `E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge\`. El paquete es una carpeta con
   archivos de texto (JSON): la información del proyecto, los niveles, los materiales, los tipos y cada elemento con
   sus medidas.
2. **En Archicad**, una paleta propia («Importar desde Revit») lee ese paquete y crea los elementos en el proyecto
   abierto usando **Tapir** (un complemento gratuito de Archicad que deja que un programa externo cree y lea
   elementos). Después de crear cada elemento lo vuelve a leer de Archicad y comprueba que quedó igual que en Revit.
   Al final escribe un informe (`report.html` y `report.json`) en la misma carpeta.

**Decisiones de base**

| Tema | Decisión |
|---|---|
| Lenguaje del lado Revit | C# (.NET 8). Aceptado por ti el 16-oct-2026. |
| Lenguaje del lado Archicad | Python 3.11 con Tapir 1.7.1, ya instalado y funcionando en tu equipo. |
| Unidades | Todo viaja en metros; tu Revit trabaja en metros. |
| Origen de coordenadas | Elegible al exportar: punto base de proyecto (por defecto), punto de reconocimiento u origen interno. |
| Repetir la importación | No duplica: el puente recuerda qué elemento de Archicad salió de cada elemento de Revit (archivos en `Documentos\BIM Bridge\estado\`). Si algo cambió en Revit, se actualiza; si lo borraste en Archicad, se vuelve a crear; si se borró en Revit, **no** se borra en Archicad (se avisa). |
| Seguridad | Nada que destruya lo que ya hay en Archicad (renombrar o mover pisos) se hace sin que marques «Entiendo y quiero aplicarlo». |

**Dónde está todo en tu equipo**

| Qué | Ruta |
|---|---|
| Código del plugin | `E:\Proyectos\Plugin Revit y Archicad\Revit a Archicad\Aplicacion - Plugin` |
| Modelo de pruebas de Revit | `E:\Proyectos\Plugin Revit y Archicad\Revit a Archicad\Caso Patron.rvt` |
| Paquete exportado | `E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge\Caso Patron.bimbridge` |
| Proyecto de Archicad de pruebas | `E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge\Caso Patron.pln` |
| Informe de la última importación | `E:\Usuarios\ernes\OneDrive\Documentos\BIM Bridge\report.html` |
| Plan de trabajo | `plan_trabajo_puente_revit2026_archicad29.md` (en la carpeta del proyecto) |
| Estado técnico por fase | `Aplicacion - Plugin\docs\estado.md` |

---

## 2. Cómo se usa hoy

1. Abre tu modelo en **Revit 2026** y tu proyecto en **Archicad 29**.
2. En Revit: pestaña **BIM Bridge** → panel **Archicad** → botón **Exportar a Archicad**.
3. Se abre una ventana de 4 pasos:
   - **1. Qué exportar:** casillas por categoría (muros, puertas, losas…), con el número de elementos de cada una.
     Hay perfiles de fábrica («Solo modelo», «Modelo + planos», «Todo») y los que guardes tú con **Guardar como
     perfil** (casillas, origen y opción IFC). **Exportar perfiles…** / **Importar perfiles…** los pasan a otros
     equipos de la oficina.
   - **2. Mapeos:** qué favorito de Archicad corresponde a cada tipo de Revit y qué objeto de biblioteca a cada
     familia. Lo que no tiene mapeo sale en ámbar. Arriba hay un buscador y la casilla **Solo sin mapear**.
   - **3. Opciones:** origen de coordenadas, carpeta de salida, «abrir la importación en Archicad al terminar» y qué
     parámetros de Revit llegan como propiedades de Archicad. Cada opción lleva debajo una línea que explica qué hace.
   - **4. Revisión y exportar:** resumen, avisos y botón **Exportar**.
4. Al terminar se abre sola en Archicad la paleta **Importar desde Revit**: vista previa de lo que va a hacer →
   **Importar** → informe con pestañas «Creado o actualizado», «Omitido» y «Errores», y un botón «Mostrar» que
   selecciona el elemento en Archicad. Cada omitido y cada error dice **qué hacer**.
5. Al acabar, la importación **guarda el proyecto de Archicad** sola (el informe lo dice: «Proyecto guardado: …»).

Botones de prueba en Revit (pestaña **BIM Bridge** → panel **Pruebas**): **Probar conexión** (comprueba que
Archicad y Tapir responden), **Construir Caso Patrón** (crea el modelo de pruebas) y **Añadir tuberías** (añade 3
tuberías y 2 conductos de prueba).

---

## 3. Lo hecho, etapa por etapa

### Fundaciones y pruebas de viabilidad · 16-oct-2026

- Complemento de Revit instalado con la pestaña **BIM Bridge**. «Probar conexión» respondió Archicad 29 y Tapir 1.7.1.
- Primer mensaje de prueba («hola») mostrado en Archicad desde Python.
- Seis pruebas de viabilidad superadas (P1 a P6): conversión de coordenadas, unidades, cómo dibuja Archicad un muro
  según su línea de referencia, apertura automática de la paleta, etc.
- **Caso Patrón:** un modelo de Revit pequeño pero completo (sótano, 2 plantas, muros de todos los tipos, curvos,
  apilados, muro cortina, puertas, ventanas, losas, cubiertas, pilares, vigas, escaleras, habitaciones, mobiliario,
  terreno…) que sirve para probar cada etapa. El botón hizo 17 de 17 pasos; lo demás se completó a mano.

### Contrato de datos · 16-oct-2026

- Se definió exactamente qué lleva el paquete (esquemas JSON, «contrato v4»). Antes de enviar nada a Archicad se
  valida el paquete y cada orden a Tapir, para que nunca llegue algo inválido.
- Informe en JSON y HTML; configuración editable en la carpeta `config\` (capas, materiales, mapeos).

### Proyecto, pisos y ubicación · 16-oct-2026

- Solo los niveles de Revit marcados como «planta de edificio» se convierten en pisos de Archicad.
- Los pisos se emparejan por nombre y cota, sin destruir los que ya existen (un piso «Cubierta» creado a mano en
  Archicad se conservó).
- Latitud, longitud, elevación y norte real pasan a Archicad (Lima, norte a 78°, igual que en Revit).
- La información del proyecto pasa a Archicad. Un valor vacío o de ejemplo de Revit nunca borra lo que hay en
  Archicad.
- **Resultado:** 4 pisos exactos (−3,00 / 0,00 / 3,20 / 6,40).

### Atributos: capas, materiales y compuestos · 16-oct-2026

- Capas según `config\layers.json`, creadas si faltan.
- Materiales de Revit → superficies y materiales de construcción de Archicad (con regla, el material indicado; sin
  regla, `RVT - <nombre>` con el color de Revit).
- Compuestos de muros, losas y cubiertas con sus capas, espesores y núcleo, en el mismo orden que en Revit.
- Categorías de zona (una por departamento de las habitaciones).
- **Resultado:** 17 capas y 6 compuestos; la segunda importación no crea nada.

### Interfaz · 16-oct-2026

- La ventana de 4 pasos de Revit y la paleta de Archicad descritas arriba.
- Se puede cancelar entre etapas y Archicad queda coherente: lo hecho queda en «Creado» y lo no hecho en «Omitido».
- **Resultado:** exportaste e importaste el Caso Patrón sin ayuda. Ya no hace falta PowerShell para importar.

### Muros · 17-oct-2026

- Las 6 líneas de ubicación de Revit se traducen a la cara correcta en Archicad.
- Estructura: favorito mapeado → compuesto → muro básico del ancho de Revit.
- Altura enlazada al piso superior cuando en Revit tiene restricción superior.
- Muros curvos (también los que Archicad da la vuelta), muros apilados (un muro por miembro) y muro cortina (como
  Forma con su cuerpo exacto).
- Comprobación de cada muro: línea ±1 mm, piso, base, altura, espesor, lado exterior, orden de capas, longitud y
  área ±0,5 %.
- **Resultado:** 18 muros + muro cortina, 0 errores.

### Puertas, ventanas y huecos · 17-oct-2026

- Cada puerta y ventana en su muro, con ancho, alto, alféizar, lado hacia el que abre y lado de la bisagra igual que
  en Revit. Huecos en muro en su sitio.
- **Resultado:** 4 puertas, 3 ventanas y el hueco, 0 errores.

### Losas, cielos rasos y cubiertas · 17-oct-2026

- Suelos y cielos rasos planos → losas nativas; con pendiente o puntos editados → Forma.
- Cubiertas a varias aguas → cubierta multiplano; de un agua → cubierta de un agua; el resto → Forma.
- Los patinillos agujerean las losas.
- **Resultado:** 6 elementos, 0 errores, áreas iguales a Revit (±0,5 %).

### Pilares, vigas y cimentaciones · 20-oct-2026

- Pilares (también girados e inclinados) y vigas con su sección, cota y justificación.
- Zapatas aisladas → pilar corto; zapatas corridas y losas de cimentación → losa.
- **Resultado:** 3 pilares y 3 vigas, 0 errores, cotas ±1 mm.

### Escaleras y barandillas · 22-oct-2026

- Tramo recto → escalera nativa de Archicad; descansos → losas.
- Si Archicad no respeta la huella de Revit (lo calcula a su manera), la escalera va como Forma con su forma exacta.
- Barandillas siempre como Forma (Tapir no crea barandillas).
- **Resultado:** la escalera recta nativa (16 contrahuellas, huella 30 cm), la escalera en U como Forma, 4
  barandillas como Forma, 0 errores.

### Habitaciones → zonas · 22-oct-2026

- Cada habitación de Revit → zona de Archicad con nombre, número, contorno por la cara de acabado y categoría.
- **Resultado:** 6 zonas, 0 errores, áreas iguales a Revit.

### Mobiliario y familias · 22-oct-2026

- Si hay mapeo a un objeto de la biblioteca de Archicad, se coloca ese objeto y se ajusta a la posición de Revit.
- Sin mapeo, va como Forma con la forma exacta de la familia (nunca una caja).
- **Resultado:** 6 elementos (5 muebles y sanitarios + la jardinera in situ) como Forma exacta, 0 errores.

### Tuberías y conductos · 22-oct-2026

- Tu licencia de Archicad 29 **no permite crear tuberías ni conductos nativos** (lo confirmó Tapir y lo confirmó
  dibujar uno a mano). Por eso van como Forma con su forma exacta en las capas «MEP - Fontanería», «MEP - HVAC» y
  «MEP - Electricidad». El diámetro, la sección y el sistema quedan en el informe.
- **Resultado:** 3 tuberías y 2 conductos, 0 errores.

### Terreno (topografía) · 22-oct-2026

- El sólido topográfico de Revit → **malla** de Archicad en la capa «Terreno», con su contorno, sus puntos de cota y
  su espesor. Los rebajes que otros elementos hacen en el terreno no se pasan.
- Comprobación: cada punto de Revit se relee de Archicad y tiene que estar a ±5 mm.
- **Resultado:** 1 malla con 4 puntos de contorno y 5 de cota (de −0,50 a 0,80 m), fondo a −1,50, 0 errores.
  Archivo `Caso Patron.pln` guardado a las 18:54 del 22-oct-2026.

### Propiedades y clasificaciones · 23-oct-2026

- Los parámetros de Revit elegidos en `config\parameters_whitelist.json` (Marca, Comentarios, Fase de creación,
  Función, Área, Volumen, Departamento…) llegan a Archicad como **propiedades** en el grupo «Revit», cada una con su
  tipo (texto, número, longitud, área, volumen). Los Sí/No de Revit llegan como texto «Sí»/«No».
- El parámetro «Código de montaje» clasifica cada elemento en un sistema de clasificación nuevo, «Revit - Código de
  montaje».
- Después de escribirlos, el puente relee cada valor de Archicad y lo compara con Revit.
- Cambiar un parámetro en Revit ya no rehace el elemento en Archicad: solo se reescribe su propiedad.
- **Resultado:** 15 parámetros en 69 elementos; 62 escritos y comprobados, 0 errores, ningún elemento rehecho.
  Los 7 restantes no son un elemento propio en Archicad (los 4 muros apilados se reparten en sus miembros, los 2
  patinillos van dentro de las losas y la escalera en U). Tu modelo no tiene códigos de montaje, así que la
  clasificación solo se probó con el paquete de pruebas. Guardado a las 20:36 del 22-oct-2026 (hora de tu equipo).

### Vistas · 28-oct-2026

- Las vistas de Revit llegan al **Mapa de Vistas** de Archicad, en la carpeta «Revit» con las subcarpetas Plantas,
  Secciones, Alzados, Detalles y Hojas de trabajo, cada una con su nombre y su escala de Revit.
- Plantas: se clona el piso que le corresponde. Los planos de techo llevan el sufijo «(plano de techo)» porque en
  Revit se llaman igual que su planta.
- Secciones y alzados: se dibuja la marca en la planta del piso más cercano a la cota 0, con la profundidad de Revit
  (los alzados sin plano lejano van con 1000 m).
- Detalles y vistas de dibujo van como Detalles y Hojas de trabajo; Archicad no deja borrarlos por API, así que en
  cada importación se reutilizan.
- **Resultado:** 16 vistas, 0 errores. Guardado a las 21:00 del 28-oct-2026.

### Anotaciones · 29-oct-2026

- Los **textos**, **etiquetas**, **líneas de detalle** (rectas y arcos) y **regiones rellenas** de cada vista de
  Revit se dibujan en Archicad en su vista: en la planta del piso, o dentro de la sección, alzado, detalle u hoja de
  trabajo que creó la etapa de vistas.
- Las etiquetas de puertas, ventanas, muros, etc. quedan **asociadas** al elemento en Archicad (si lo mueves, la
  etiqueta lo sigue).
- No se traducen: las **cotas** (Archicad las engancha a puntos de cada elemento, no a coordenadas; hay que acotar a
  mano) y las etiquetas de habitación (la zona de Archicad ya muestra su sello con nombre y área). Las vistas 3D no
  llevan anotaciones.
- Al reimportar no se duplican: lo que no cambió se deja, y lo que cambió se borra y se vuelve a dibujar.
- **Resultado:** 9 anotaciones creadas (4 textos «VIVIENDA CASO PATRÓN», 4 etiquetas de puerta y 1 de muro), 6
  omitidas (4 etiquetas de habitación y 2 cotas), 0 errores. Guardado a las 10:39 del 29-oct-2026.
- Tu Revit tiene el texto, la etiqueta de puerta y la de habitación **repetidos 4 veces** en el mismo sitio; llegan
  así a Archicad. El texto de las etiquetas llega tal como lo da Revit, con los valores pegados sin separador
  («2.10000.9000»).

### Hojas → Planos · 29-oct-2026

- Cada hoja de Revit llega como **Plano** (Layout) de Archicad, en el Libro de Planos dentro del subconjunto
  **«Revit»**, con su número (A-101…) y su nombre. Tus planos propios (Índice de Hojas, A.01 Plantas, A.02 Alzados)
  no se tocan.
- El tamaño sale del cajetín de Revit (A1 = 841 × 594 mm, A3 = 420 × 297 mm) y se usa el **Plano Maestro** de tu
  plantilla con ese tamaño y orientación (A1 Horizontal, A3 Horizontal…).
- Los datos del cajetín que se llaman igual en los dos programas pasan al Plano (hoy, «Aprobado por»).
- Cada vista colocada en la hoja llega como **dibujo** en el Plano: misma escala, mismo recorte y el modelo en el
  mismo sitio del papel que en Revit (se comprueba al milímetro tras colocarlo), con su número de detalle.
- No se traducen todavía: las **revisiones**
  (se avisa) y las vistas 3D colocadas en hojas.
- Al reimportar no se duplican: lo que no cambió se deja; si mueves una vista en la hoja de Revit, el dibujo se borra
  y se vuelve a colocar.
- **Resultado:** 4 planos (A-101 Plantas, A-201 Secciones y alzado, A-501 Detalle, A-601 Carpintería y tablas) con 6
  vistas colocadas, 3 tablas omitidas, 0 errores. Guardado a las 11:52 del 29-oct-2026.
- **Arreglo de paso:** la combinación de capas «07 Plantas - Estructural» oculta las capas de BIM Bridge y con ellas
  puestas Archicad no dejaba escribir propiedades (192 errores). Ahora, mientras dura la importación, se muestran y
  desbloquean solo las capas de los elementos de BIM Bridge y al terminar se dejan como estaban (la combinación pasa
  a llamarse «Personalizado», con las mismas capas).

### Tablas de planificación · 29-oct-2026

- Archicad no deja crear Listados desde fuera (ni Tapir ni su API), así que cada tabla de Revit llega como una **copia
  dibujada**: una hoja de trabajo **«Tabla - <nombre>»** en el Mapa de Vistas, carpeta **Revit → Tablas**, a 1:100,
  con el título, los encabezados y las celdas tal como los muestra Revit, con sus anchos de columna y altos de fila.
- Si la tabla está colocada en una hoja de Revit, aparece en su **Plano** de Archicad en el mismo sitio y sin título de
  dibujo, como en Revit.
- El texto va sin negrita; lo que en Revit se parte en dos líneas porque no cabe en su celda, aquí se estrecha (y si no
  basta, se achica) para que quepa.
- Es una **copia fija**: si cambias el modelo en Archicad, la tabla no se actualiza sola. Al volver a exportar desde
  Revit e importar, se redibuja (lo que sobra se borra; no se duplica). Los datos de cada elemento llegan aparte, como
  propiedades del grupo «Revit».
- En Revit, se exporta con el perfil **«Todo»** (el perfil «Modelo + planos» no incluye las tablas).
- **Resultado:** 5 tablas (puertas, muros, habitaciones y las dos «de planificación»), las 3 colocadas en A-601 en su
  sitio, 0 errores. Guardado a las 12:48 del 29-oct-2026.
- **Arreglos de paso:**
  - Si al importar estaba delante un Plano (por ejemplo A-601), Archicad creía que los muros y demás no existían e
    intentaba crearlos otra vez (63 errores; el modelo no se tocó). Ahora la importación pone siempre la planta baja
    delante antes de mirar qué hay.
  - En Revit 2026, leer una tabla que no se ha abierto cuenta como «modificar el documento»: se lee dentro de una
    operación que se deshace al acabar, así el .rvt queda igual.

### Propiedades: lo que faltaba · 29-oct-2026

- **Elegir los parámetros desde Revit:** en la ventana «Exportar a Archicad», paso 3, hay una tabla nueva
  «Parámetros que llegan como propiedades de Archicad». Lista los parámetros que tienen valor en tu modelo, por
  categoría, con una casilla «Va» y un buscador. Lo que marques se guarda para la próxima vez (ya no hace falta editar
  `config\parameters_whitelist.json` a mano).
- **Campos de las tablas como propiedades:** cada columna de una tabla de Revit (Anchura, Altura, Tipo…) llega
  también como propiedad del grupo «Revit» en cada elemento de esa tabla. En la tabla de parámetros aparecen
  marcados y fijos, con la nota «Está en una tabla: va siempre».
- **Campos calculados:** los campos calculados de las tablas (por ejemplo «Superficie de paso» de la tabla de
  puertas) llegan con su valor ya calculado por Revit, como propiedad de cada elemento. Revit no deja leer la fórmula,
  así que es el valor, no la fórmula: si cambias el modelo en Archicad no se recalcula; al volver a exportar sí.
- **Opciones de diseño:** cada conjunto de opciones de Revit crea un Conjunto de Opciones de Diseño en Archicad con
  el mismo nombre, cada opción una Opción de Diseño, y los elementos que en Revit están en una opción se mueven a la
  suya. Se crea además la combinación **«Revit - principales»**, con la opción principal de cada conjunto activa.
- **Propiedades IFC:** no es posible en Archicad 29 (ver limitaciones).
- **Resultado:** 63 creados o actualizados, 0 errores. La puerta lleva «Superficie de paso» 1,89 y «Anchura» 0,90;
  la cama está dentro de la opción «A - Cama al norte» del «Conjunto de opciones 1». Guardado a las 16:42 del
  29-oct-2026 (hora de tu equipo).
- **Arreglos de paso:**
  - Una Forma nueva nace en la capa por defecto de la herramienta («Unidad Modelo - Formas»), que tu combinación de
    capas tiene oculta y bloqueada, y Archicad no la terminaba de crear. Ahora, durante la importación, se abren
    todas las capas ocultas o bloqueadas y al final quedan como estaban.
  - Si Archicad rechazaba un solo valor de propiedad, se marcaban como error todas las del lote (269 errores); ahora
    el error queda solo en ese elemento.
  - Mover un elemento a una opción de diseño ya no hace que se rehaga en la siguiente importación.

### Revisiones de las hojas · 30-oct-2026

- Archicad 29 no deja crear Emisiones ni Cambios de su Gestor de Revisiones desde fuera (Tapir solo los lee), así que
  las revisiones llegan **dibujadas**: cada hoja de Revit con revisiones lleva en su Plano una tabla **«Revisiones»**
  con Nº, fecha y descripción (y «Emitida por» / «Emitida a» si se rellenaron en Revit), en el orden de Revit.
- La tabla se coloca donde el cajetín de Revit tiene su tabla de revisiones; si el cajetín no la tiene (como tu
  «A1 vacío»), va en la esquina superior derecha del papel, a 10 mm del borde. Además queda como hoja de trabajo
  «Tabla - Revisiones <número de hoja>» en Revit → Tablas.
- Las **nubes de revisión** de las vistas de Revit llegan como polilíneas cerradas con festones hacia fuera, del
  mismo tamaño de festón que en Revit; su etiqueta va como texto. Tu modelo no tiene nubes: se probó dibujando una de
  prueba en la planta baja (y se borró).
- Es una copia fija, como las tablas: al volver a exportar e importar se redibuja sin duplicarse.
- **Resultado:** tabla de A-101 (revisiones 2 y 3) en su sitio, 0 errores. Guardado a las 13:25 del 30-oct-2026.

### Vía híbrida: fases, modelos vinculados y vistas como DWG/PDF · 30-oct-2026

- **Fases.** Cada elemento lleva tres propiedades nuevas del grupo «Revit»: **Fase de creación**, **Fase de derribo**
  (si se derriba) y **Estado de reforma** (Existente, Derribo o Nuevo, según la última fase del proyecto). Archicad
  no deja poner el estado de reforma desde fuera, así que el informe explica el paso a mano: Edición → Buscar y
  seleccionar…, criterio «Estado de reforma» igual a Nuevo (o Derribo, o Existente), y con todo seleccionado poner
  ese estado en la paleta Reforma. En tu modelo los 63 elementos son «Nuevo» (todo está en «Nueva construcción»).
- **Modelos vinculados.** En el paso 1 del asistente de Revit hay una casilla nueva, «modelos vinculados». Cada
  vínculo cargado viaja dentro del paquete (carpeta `links`) con su geometría ya en el sitio del anfitrión. Al
  importar, BIM Bridge **guarda tu proyecto**, crea junto a él la carpeta «Caso Patron - vínculos» con un archivo
  de Archicad por vínculo («Caso Patron - Estructura vecina.pln»), importa ahí el vínculo, vuelve a tu proyecto y lo
  coloca como **módulo vinculado** (Archivo → Contenido Externo → Gestor de Módulos Vinculados) en la capa
  «Revit - Modelos vinculados». Al volver a importar, el módulo se actualiza sin duplicarse. Los proyectos sin
  guardar o de Teamwork no pueden hacerlo: se avisa.
- **Vistas que no se traducen enteras.** Las 3D viajan como **PDF** y las que tienen cotas como **DWG** (con sus
  cotas), en la carpeta `external` del paquete. Tapir no coloca dibujos externos: el informe dice la ruta de cada
  uno para ponerlo a mano con Archivo → Contenido Externo → Colocar Dibujo Externo…
- **Resultado:** la «Estructura vecina» (3 muros) llegó en su sitio como módulo vinculado; {3D} como PDF y la
  planta baja como DWG; 0 errores; tu proyecto quedó guardado a las 15:44 del 30-oct-2026.
- **Muros cortina y barandillas por IFC.** En el paso 3 del asistente de Revit hay una casilla nueva, «Muros cortina
  y barandillas por IFC». Marcada, Revit los exporta en un IFC propio dentro del paquete (`ifc\elementos.ifc`) en vez
  de como Forma, y Archicad los fusiona como **objetos IFC** con sus paneles, montantes y barrotes dentro. Llegan a su
  piso, en la capa de BIM Bridge de su categoría («Muros - Exteriores», «Barandillas») y con sus parámetros de Revit
  como propiedades. Al pasar a IFC se borran las Formas de antes; al volver a importar, se borra lo fusionado la vez
  anterior y se fusiona de nuevo, sin duplicar.
- **Resultado del IFC:** el muro cortina y las 4 barandillas llegaron como 5 objetos IFC exactamente donde estaban
  sus Formas (diferencia máxima 4 mm); 0 errores; la segunda importación dejó el mismo número de elementos (232). Tu
  proyecto quedó guardado a las 16:11 del 30-oct-2026. La fusión deja en la lista de capas dos capas vacías que
  inventa el traductor IFC de Archicad («A-GLAZ-CURT-OTLN.Modelo IFC» y «A-FLOR-HRAL-OTLN.Modelo IFC»); se pueden
  borrar a mano en Opciones → Atributos del Elemento → Capas (Vistas de Modelo)….

### Reimportación incremental · 31-oct-2026

- Al volver a importar, cada elemento se compara con lo que se importó la vez anterior: lo que no cambió **no se
  toca** (ni su geometría, ni sus propiedades, ni el IFC, ni el modelo vinculado, que ya no se reabre si su paquete
  es igual). Solo se actualiza lo que cambió en Revit.
- **Lo borrado en Revit:** la vista previa lo lista al final («Ya no están en Revit: 1 puertas») con una casilla
  **«Borrar también en Archicad»**. Sin marcarla no se borra nada y el informe lo deja anotado con su botón
  «Mostrar»; marcada, se borra. Solo se propone borrar lo de categorías que sí exportaste esta vez.
- **Lo editado a mano en Archicad:** al acabar cada importación se guarda cómo quedó cada elemento (tamaño, piso y
  capa). Si al reimportar alguien lo había cambiado a mano y ese elemento también cambió en Revit (o se va a
  borrar), la vista previa avisa antes de importar de que se perderá lo editado.
- **Teamwork:** antes de cambiar o borrar, se reservan esos elementos; si otro usuario los tiene, se avisa.
- **Prueba en tu PC** (con una copia del paquete en la que se movieron 3 muros y se quitó la puerta P1, sin tocar
  tu .rvt): se actualizaron exactamente esos 3 muros y se borró la puerta; los otros 185 elementos quedaron sin
  cambios; 0 errores. Después se importó tu paquete real y todo volvió a quedar como en Revit (la puerta P1 se
  creó de nuevo). Tu proyecto quedó guardado a las 14:09 del 31-oct-2026.

### Interfaz completa · 31-oct-2026

- **Perfiles de la oficina** (Revit, paso 1): escribe un nombre y pulsa **Guardar como perfil**; guarda las
  casillas marcadas, el origen y la opción IFC. **Borrar perfil** lo quita (los de fábrica no se borran).
  **Exportar perfiles…** crea un archivo para pasarlo a otros equipos, que lo cargan con **Importar perfiles…**.
- **Editor de mapeos** (paso 2): buscador por categoría, familia, tipo, favorito o sugerencia; casilla **Solo sin
  mapear** y botón **Quitar filtro**; dice cuántas filas se ven («Mostrando 4 de 21 filas»).
- **Ayuda**: cada opción del paso 3 tiene una línea que dice qué hace; el paso 4 resume perfil, grupos, parámetros,
  origen, IFC y cómo funciona la reimportación. En Archicad, cada fila de «Omitido» y «Errores» dice **qué hacer**
  (por ejemplo «No hace falta hacer nada: el hueco se recorta en su losa»), y las casillas de la vista previa
  explican qué pasa si no se marcan.
- **Guardar al acabar**: la importación guarda el .pln siempre (antes solo cuando había modelos vinculados). Si el
  proyecto no tiene nombre, lo avisa; en Teamwork recuerda usar Enviar y recibir.
- Textos al día: huecos en suelo ya se exportan, los muros cortina y barandillas mencionan la vía IFC, y la
  ventana es algo más alta.
- **Prueba en tu PC:** se guardó y borró un perfil de prueba, se filtraron los mapeos, se exportó con el perfil
  «Todo» y se importó: 191 elementos sin cambios, 22 omitidos (todos con su «qué hacer»), 0 errores. Tu proyecto
  quedó guardado a las 15:01 del 31-oct-2026. No quedó nada de prueba.

### Prueba con un proyecto real: Casa Larrea · 15-nov-2026

Se exportó tu proyecto `Modelo grande\Casa_Larrea_GDA_2025.rvt` (con su estructura vinculada) y su modelo de
instalaciones `Modelo grande\MEP\MEP_Casa_Larrea_GDA_2025.rvt`, y se importaron en dos archivos nuevos de esa
misma carpeta: **Casa Larrea - BIM Bridge.pln** y **Casa Larrea MEP - BIM Bridge.pln** (cada uno con sus vínculos
en la carpeta «… - vínculos»). Caso Patron.pln no se tocó. El proyecto tiene unos 370 elementos, no 20 000: la
prueba con un modelo de ese tamaño sigue pendiente.

| Medida | Antes | Después |
|---|---|---|
| Exportar desde Revit | 2 min, se paraba con un aviso de Revit | 1 min, sin avisos |
| Tamaño del paquete (model.json) | 42 MB | 13 MB |
| Primera importación de la arquitectura | 292 s, 27 errores | 0 errores (406 elementos, como vínculo en un archivo nuevo) |
| Reimportar sin cambios | 245 s, 1 error | 17 s, 0 errores |
| Instalaciones + arquitectura vinculada | se paraba (pisos) | 236 s, 0 errores |
| Memoria de Archicad | de 3 a 7 GB | igual: Archicad no la devuelve hasta cerrar |

Lo que falló y se arregló:

- Un aviso de una familia de Revit («Base sketch for extrusion is invalid») abría un diálogo que paraba la
  exportación. Ahora los avisos se cuentan y se descartan mientras se exporta.
- Losas con varias partes sueltas: Archicad solo admite un contorno por losa; ahora es una losa por parte.
- Parámetros que solo se diferencian en mayúsculas («Area» y «area») chocaban en Archicad; ahora el segundo se
  llama «area (2)».
- El campo «Fecha de emisión» de Info Proyecto daba error en cada reimportación (Archicad no deja leerlo); ahora se
  recuerda.
- Al reimportar se leía la malla entera de cada Forma para ver si la habías editado a mano (70 s); ahora basta su
  caja.
- Las Formas pesadas se envían a Archicad en tandas, para que una sola llamada no tarde minutos.
- Nuevas categorías: luminarias, interruptores, tomacorrientes, equipos eléctricos, rociadores, mobiliario fijo,
  equipos especializados, vegetación y entorno, y accesorios de bandejas y tubos.
- El modelo de instalaciones tiene «NPT 0.00» y «Nivel 1» a la misma cota y eso paraba toda la importación. Ahora van
  en un solo piso y la vista previa lo explica.
- Ese modelo no tiene elementos propios (solo vistas, planos y tablas sobre la arquitectura vinculada), y la
  arquitectura vinculada llegaba vacía. Ahora cada vínculo lleva todas las categorías de modelo, salvo las que tú
  desmarques.

Lo más lento que queda: las 12 Formas del mueble «Cabinet-Mobile» (unos 30 000 vértices cada una) tardan unos 9 s cada
una en crearse. Si en el paso 2 de Revit las mapeas a un objeto de Archicad, eso desaparece.

Herramienta nueva para medir: `archicad\medir_importacion.py` importa un paquete sin la paleta y apunta cuánto tarda
cada etapa (resultado en «<paquete> - medicion.txt»).

### Tramas y texturas de los materiales · 16-nov-2026

Cada material de Revit llega ahora a Archicad con lo que se ve de él:

- **Trama de corte** (la de los muros cortados en planta y sección): se copia línea por línea el patrón de Revit
  (ángulos, separaciones, corrimientos y trazos) y se crea en Archicad como «RVT - <nombre del patrón>». Los patrones
  de dibujo miden lo mismo en el papel; los de modelo, lo mismo en la obra. El relleno sólido de Revit usa el sólido
  de Archicad.
- **Trama de superficie** (la que se ve en 3D y alzados, como el despiece de un porcelanato): igual, asignada a la
  superficie.
- **Imagen (textura)**: la imagen de la apariencia de Revit se copia en el paquete (carpeta `textures`), entra en la
  biblioteca del proyecto de Archicad (BIM Bridge/Texturas, con «RVT_» delante del nombre) y se pone en la superficie
  con el tamaño real que tiene en Revit. Si Revit no encuentra la imagen en el equipo, el material llega solo con
  su color y el informe lo dice.
- Los materiales que ya estaban en un .pln de importaciones anteriores se completan: se les pone la trama y la imagen
  sin tocar lo demás. Repetir la importación no vuelve a cambiar nada.

Prueba con Casa Larrea (reimportando en «Casa Larrea - BIM Bridge.pln»): 4 tramas creadas (diagonal de los bloques,
despieces 60x120, 29x120 y 60x60), 6 imágenes (bloque de hormigón, enlucido y los cuatro porcelanatos Graiman),
9 materiales completados, 0 errores, 33 s. La segunda vez: nada que cambiar, 21 s.

Ajuste en la comprobación de Tapir: Archicad devuelve tramas de tipo «Image» que la definición de Tapir no recogía.

### Estructura vinculada de Casa Larrea · 15-nov-2026 (noche)

La estructura (EST_Casa_Larrea_GDA_2025.rvt, vinculada en Revit) había llegado solo con 30 losas, porque se importó
antes del arreglo de categorías de los vínculos. Se volvió a exportar e importar: 74 pilares, 907 vigas y 26
cimentaciones nuevas, 0 errores, 4,3 min en total. Quedan en «Casa Larrea - BIM Bridge - vínculos\
EST_Casa_Larrea_GDA_2025.pln», colocado como módulo vinculado.

Dos cosas aprendidas:
- Si el archivo vinculado está abierto en el mismo Revit, Revit descarga el vínculo y la exportación no lo ve. Hay
  que cerrarlo y, en Insertar → Gestionar vínculos, pulsar «Volver a cargar».
- La combinación de capas «03 Arquitectura 100» ocultaba «Estructura - Vigas» y «Estructura - Cimentación», y el
  módulo se veía sin vigas. Ahora la importación muestra las capas que usa cada vínculo.

Las armaduras (aceros) aún no viajan: Archicad 29 no tiene herramienta de armaduras.

Estructura desfasada (16-nov-2026): la estructura salía un piso más arriba. Archicad coloca el módulo vinculado
emparejando los pisos por número de orden, no por altura, y el archivo del vínculo tenía pisos propios (CIMIENTOS,
2.1) que el proyecto no tiene. Ahora el archivo del vínculo usa exactamente los pisos del proyecto, y lo que estaba
en CIMIENTOS o en 2.1 cae en el piso de debajo a su altura real. Reimportado: 0 errores, pilares de -3,65 a 6,00 m,
vigas del Nivel 3 a 6,00 m. Los archivos viejos quedaron en «_anterior desfasado 15-nov».

### Texturas y tramas iguales a Revit · 23-dic-2026

La imagen de un material se ve ahora en Archicad como en Revit, también cuando en Revit está retocada:

- **Brillo, mezcla con el color (atenuación de la imagen), tinte, inversión y desplazamiento**: Archicad no tiene esos
  ajustes, así que el plugin los aplica a una copia de la imagen. La imagen original no se toca. Hay una copia por
  cada combinación distinta. Muchos materiales de la biblioteca de Autodesk traen el brillo rebajado (por ejemplo,
  los bloques de hormigón de Casa Larrea, al 86,5 %) y hasta ahora llegaban más claros.
- **Giro**: se enviaba en radianes y Archicad lo espera en grados, por lo que ninguna imagen salía girada. Corregido.
- **Cambiar la imagen de un material ya importado**: Archicad se quedaba con la imagen vieja aunque decía que la había
  cambiado. Ahora se crea la superficie de nuevo con su nombre de siempre, los materiales pasan a usarla y la vieja
  queda como «… (imagen anterior)», por si la pusiste a mano en algún elemento. El informe la nombra.
- **Dibujos que calcula Revit** (madera, ruido, cuadros…): no son una imagen y no pueden viajar. El informe avisa de
  cada material y la superficie lleva solo su color.

Pruebas, siempre en copias (carpeta «Pruebas texturas»):
- 11 muros de prueba, uno por ajuste, medidos en Revit: el color calculado queda a 3 niveles de 255 como mucho. En
  Archicad, los 11 comparados a la vista con la imagen de Revit: mismos ajustes, mismo sentido de giro.
- Tramas de Casa Larrea (diagonal de los bloques, 60x120, 29x120 y 60x60) y una de prueba con corrimiento: las líneas
  de Archicad caen encima de las que define Revit en escala, ángulo y corrimiento.
- Casa Larrea: 0 errores; al importar otra vez no cambia ningún material.
- Caso Patrón: 0 errores y ningún material cambia la segunda vez. Se probó sin la etapa de planos: al abrir el plano
  A-101 de «Caso Patron.pln», Archicad se queda esperando sin fin, incluso en una copia sin importar nada. Los otros
  tres planos abren bien. Causa sin averiguar; no depende de las texturas.

Límites: el relieve no viaja, y Archicad decide en qué punto de cada muro empieza el dibujo.

### Armado de acero de toda la estructura en Revit · 24-dic-2026

- Botón: Revit 2026 → pestaña **BIM Bridge** → panel **Estructura** → botón **Armar acero** (antes «Armar columnas»).
- Arma columnas rectangulares y redondas, vigas y riostras, nervios de losa, zapatas aisladas y corridas, losas macizas,
  losas de cimentación, muros y cisternas, y escaleras. Cada clase tiene su pestaña.
- En todas puedes elegir desde el inicio, o cambiar después, los diámetros, cantidades, separaciones, estribos por zonas
  (por ejemplo tercios), refuerzos, ganchos, traslapos y recubrimiento. Lo ya armado se abre con los valores que tiene.
- Botón **Planilla de hierros**: crea en Revit la tabla de varillas con largos y pesos, y el resumen por diámetro.
- Se eligió qué armar mirando los planos y el acero de la estructura de Casa Larrea.
- Probado en una copia de Casa Larrea, con losas, muros, columna redonda y escalera añadidos: se armó todo, dos veces y
  con valores distintos, sin errores y sin duplicar varillas. Tu archivo original no se tocó.
- En ese modelo hay nervios dibujados dos o tres veces en el mismo sitio, o metidos dentro de otros. El plugin arma solo
  uno y te dice cuáles sobran, porque duplicarían el acero.
- Si un elemento ya tiene acero puesto a mano, solo se cambia si marcas su fila, y antes pregunta.
- Lo automático usa mínimos de ACI 318 para zonas sísmicas, escritos sin poder contrastarlos con el texto de la norma ni
  con la ecuatoriana (NEC). No comprueba cargas: el armado definitivo lo calcula y firma el ingeniero estructural.
- Todavía no arma columnas inclinadas, elementos curvos ni zapatas escalonadas, y el acero no pasa a Archicad.

---

## 4. Limitaciones encontradas (no dependen del plugin)

| Tema | Qué pasa | Cómo lo resuelve el puente |
|---|---|---|
| Tuberías y conductos | Tu licencia de Archicad no crea MEP nativo. | Van como Forma exacta; el contrato ya lleva eje, sección y sistema por si algún día la licencia lo permite. |
| Altura de zonas | Tapir no deja fijar la altura de una zona. | Sale del favorito «Zona Genérica» (3,00 m); se avisa si Revit tiene otra (3,20 m). |
| Huella de escaleras | Archicad calcula la huella a su manera. | Si no cuadra con Revit, la escalera va como Forma exacta. |
| Barandillas | Tapir no crea barandillas. | Van como Forma exacta. |
| Capa de los huecos | Archicad no deja cambiar la capa de un hueco. | Queda en la capa de la herramienta Hueco. |
| Pilares inclinados | Archicad los corta en horizontal; Revit en perpendicular. | Se avisa. |
| Objetos de biblioteca | Algunos no respetan el ancho, fondo o alto pedidos. | Se mide tras colocarlo y se avisa si no cuadra. |
| Cotas | Archicad engancha las cotas a puntos de cada elemento; Tapir no las crea a partir de coordenadas. | Se omiten con aviso: hay que acotar a mano. |
| Hojas de trabajo y detalles | Archicad no deja borrarlos por API. | Se reutilizan en cada importación. |
| Tablas de planificación | Ni Tapir ni la API de Archicad crean Listados Interactivos. | Cada tabla llega dibujada en 2D en su hoja de trabajo y en su plano (copia fija), y los datos como propiedades. |
| Ventana delante al importar | Archicad solo «ve» los elementos de la ventana que está delante. | La importación pone la planta baja delante antes de empezar. |
| Título de los dibujos | Archicad pone título a cada dibujo de un Plano. | Las tablas se colocan sin título, como en Revit. |
| Planos | Archicad solo deja cambiar el tamaño en los Planos Maestros y no coloca el dibujo donde se le pide (depende de la vista). | Se elige el Maestro del tamaño de la hoja y, tras colocar cada dibujo, se lleva a su sitio y se comprueba. |
| Capas ocultas o bloqueadas | Archicad no deja cambiar ni terminar de crear elementos en capas ocultas o bloqueadas por la combinación de capas. | Todas se abren durante la importación y luego quedan como estaban. |
| Revisiones | Archicad no deja crear Emisiones ni Cambios por API (Tapir solo los lee). | Cada hoja lleva su tabla de revisiones dibujada en el Plano y las nubes van como polilíneas con festones. |
| Propiedades IFC | La orden de Tapir para escribir propiedades IFC solo existe para Archicad 25 a 27. | No se trasladan; los mismos datos llegan como propiedades del grupo «Revit». |
| Fases | Archicad no tiene fases sino estado de reforma por elemento, y Tapir no deja ponerlo. | Cada elemento lleva su fase y su estado de reforma como propiedad; el informe explica cómo ponerlo con Buscar y seleccionar. |
| Cambiar de proyecto | Archicad abre otro proyecto sin preguntar y descarta lo que no esté guardado. | Antes de abrir el archivo de un vínculo, BIM Bridge guarda tu proyecto (y lo vuelve a guardar al final). |
| IFC fusionado | Archicad crea capas propias al fusionar un IFC y no deja borrar capas por API. Con la base de coordenadas por defecto de Revit, el IFC llegaba girado y desplazado. | Los objetos se pasan a la capa de BIM Bridge (las capas del IFC quedan vacías). Revit exporta el IFC con la misma base que el origen elegido. |
| Dibujos externos | Tapir no coloca DWG ni PDF. | Se exportan en el paquete y el informe da la ruta para colocarlos a mano. |
| Opciones de diseño | Archicad no deja borrar conjuntos ni opciones por API. | Se buscan por nombre y se reutilizan en cada importación. |
| Fórmulas de campos calculados | Revit no deja leer la fórmula de un campo calculado. | Llega el valor calculado (copia fija, se actualiza al volver a exportar). |
| Propiedades | Archicad exige un valor por defecto y que la propiedad esté «disponible» para la clasificación del elemento; entiende los números solo con punto decimal; las propiedades Sí/No no aceptan valores desde fuera. | Se crean con valor por defecto, disponibles para todas las clasificaciones, los números se envían con punto y los Sí/No van como texto. |

**Cosas de tu modelo de Revit que se trasladan tal cual:** hay 4 muros apilados idénticos superpuestos en x = 14, el
hueco en muro y el patinillo están duplicados (ID 168507/168788 y 168514/168795), y la escalera recta arranca a
−0,17 y llega a +2,50 con 16 contrahuellas.

---

## 5. Pruebas automáticas

Cada cambio se comprueba con pruebas que corren solas, en tu equipo y en el mío:

- **Lado Archicad (Python):** 339 pruebas, con un Archicad simulado que imita lo medido en las pruebas de
  viabilidad (P4 a P25).
- **Lado Revit (C#):** 161 pruebas.

Las pruebas de viabilidad y sus resultados están en `Aplicacion - Plugin\docs\spikes\`.

---

## 6. Lo que falta (según el plan)

| Etapa | Qué hará |
|---|---|
| Modelos grandes | Casa Larrea probada (≈370 elementos). Falta uno de más de 20 000 elementos. |
| Entrega final | Un solo instalador para cualquier computadora, manual y venta por suscripción. |
| Prueba con usuarios | Que 3 personas de tu oficina exporten, importen y lean el informe sin ayuda. |

Pendiente menor: copiar los agentes de `agentes\` a `.claude\agents\` (no se puede hacer desde aquí) e iniciar git
en la carpeta del plugin.
