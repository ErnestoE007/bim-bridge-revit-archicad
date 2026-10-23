# Caso Patrón · lo que queda a mano

El botón *Construir Caso Patrón* ya hizo los 17 pasos. Esto es lo que la API de Revit no
puede crear sola. Haz las partes en orden y **guarda (Ctrl+S) al terminar cada una**.
Los nombres de menú son los de Revit 2026 en español; si alguno no coincide exactamente,
busca el más parecido y sigue.

Todo se hace en `Caso Patron.rvt`, vista **Planta baja** salvo que se diga otra cosa.

---

## 1. Muro apilado (2 minutos)

1. Selecciona el muro de (14,0) a (14,8) (el que está a la derecha de la casa).
2. En Propiedades, pulsa **Editar tipo**.
3. En *Estructura*, pulsa **Editar…**.
4. La fila 1 es la parte de arriba del muro y la fila 2 la de abajo. En la fila 1 elige **Ladrillo 25** y deja su altura en **Variable**.
5. En la fila 2 elige **Hormigón 30** (si no está, deja el hormigón que haya) y escribe altura **1** (en metros).
6. Pulsa **Aceptar** dos veces.

## 2. Mobiliario (5 minutos)

En la pestaña **Arquitectura → Componente → Colocar un componente**. Si una familia no
aparece en la lista, pulsa **Cargar familia** y búscala en la biblioteca (carpeta *Mobiliario*
o *Fontanería*).

1. **Mesa - Rectangular** en el **Estar** (cuarto de arriba a la izquierda). La posición exacta no importa, solo la habitación.
2. **Silla - Madera (1)** junto a la mesa.
3. **Sofá** en el Estar. Con el sofá seleccionado, pulsa **Girar** (tecla RO) y escribe **45**.
4. **Inodoro con mochila-3D** en el **Baño** (cuarto pequeño de abajo a la derecha, junto al muro del medio).
5. La **cama** se pone en el paso 4, no ahora.

## 3. Grupo "Mesa con silla" (1 minuto)

1. Selecciona la mesa y la silla (Ctrl + clic).
2. En la cinta, pulsa **Crear grupo**.
3. Escribe el nombre **Mesa con silla** y pulsa **Aceptar**.

## 4. Opciones de diseño y cama (5 minutos)

1. Pestaña **Gestionar → Opciones de diseño**.
2. En *Conjunto de opciones*, pulsa **Nuevo**. Revit crea un conjunto con una opción principal.
3. Selecciona la opción principal, pulsa **Cambiar nombre** y escribe **A - Cama al norte**.
4. Pulsa **Nueva** (en *Opción*) y renombra la nueva como **B - Cama al este**.
5. Selecciona **A - Cama al norte** y pulsa **Editar seleccionada**. Cierra el diálogo.
6. Coloca una **cama** en el **Dormitorio** (cuarto grande de arriba a la derecha) y gírala **90**.
7. Vuelve a **Gestionar → Opciones de diseño** y pulsa **Finalizar edición**.

## 5. Jardinera in situ (3 minutos)

1. **Arquitectura → Componente → Modelar in situ**.
2. Categoría **Mobiliario** (o *Modelo genérico*), nombre **Jardinera**.
3. Pulsa **Extrusión** y dibuja un rectángulo de 1,00 × 0,40 m fuera de la casa, justo debajo del muro de abajo, en la parte izquierda.
4. En Propiedades pon *Final de extrusión* = **0.5** (en metros).
5. Pulsa el ✓ verde dos veces (**Finalizar modo de edición** y **Finalizar modelo**).

## 6. Cubierta por extrusión en Planta 1 (4 minutos)

1. Abre la vista **Alzado Sur**.
2. **Arquitectura → Cubierta → Cubierta por extrusión**.
3. Cuando pida plano de trabajo, elige **Designar un plano** y pulsa sobre la cara del muro sur.
4. Elige nivel **Planta 1** y desfase **0**.
5. Dibuja una línea inclinada (un agua) de x = 0 a x = 6 m, subiendo 1 m.
6. Pulsa el ✓ verde.

## 7. Anotaciones en la planta baja (5 minutos)

1. **Anotar → Alineada**: acota el muro sur de un extremo a otro (debe dar **12000**).
2. **Anotar → Cota de elevación**: pulsa sobre el suelo del Estar.
3. **Anotar → Nota clave → Elemento**: pulsa sobre el muro sur y elige cualquier nota de la lista.

## 8. Leyenda de muros (4 minutos)

1. **Vista → Leyendas → Leyenda**. Nombre **Leyenda de muros**, escala 1:50.
2. **Anotar → Componente → Componente de leyenda**.
3. En la barra de opciones elige *Familia* = **Muro básico: Ladrillo 25** y colócalo.
4. Repite con **Tabique 10**.

## 9. Campo calculado en la tabla de puertas (2 minutos)

1. Abre la vista **Tabla de puertas**.
2. En Propiedades, junto a *Campos*, pulsa **Editar…**.
3. Pulsa el botón **fx** (*Añadir parámetro calculado*).
4. Nombre **Superficie de paso**, tipo **Área**, fórmula `Anchura * Altura`.
   Si da error, escribe los nombres exactos que ves en la lista de campos (por ejemplo `Ancho * Altura`).
5. **Aceptar** dos veces.

## 10. Vínculo "Estructura vecina" (5 minutos)

1. Guarda y deja abierto `Caso Patron.rvt`.
2. **Archivo → Nuevo → Proyecto**, plantilla arquitectónica métrica.
3. Dibuja dos o tres muros cualesquiera.
4. **Guardar como** `Caso Patron - Estructura vecina.rvt` en la misma carpeta que `Caso Patron.rvt`. Ciérralo.
5. En `Caso Patron.rvt`: **Insertar → Vincular Revit**, elige ese archivo, *Posición* = **Automático - De origen interno a origen interno**, **Abrir**.
6. Selecciona el vínculo, pulsa **Mover** (tecla MV), pulsa en cualquier punto, mueve el ratón a la derecha y escribe **30** (en metros).

---

## Avisos que puedes dejar como están

Estos avisos del resumen no impiden las pruebas. Los anoto como límites conocidos:

- **V3 sin `WINDOW_WIDTH`**: la plantilla no trae una ventana así; V3 usa la ventana normal.
- **Pilar Ø40**: no hay pilar circular cargado; usa el rectangular.
- **Barandilla de 900 mm**: se usó *Panel de vidrio*.
- **Muros que se solapan** y el aviso de la **escalera** en *Niveles*: son de la geometría de prueba.

Cuando termines, guarda `Caso Patron.rvt` y avisa en el hilo.
