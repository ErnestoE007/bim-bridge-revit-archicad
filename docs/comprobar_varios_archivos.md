# Qué comprobar en tu equipo: exportar varios archivos y modelo grande

Todo esto está programado y probado con programas simulados. Falta verlo en Revit 2026 y Archicad 29 de verdad.
Los modelos originales no se tocan: se trabaja con copias en
`E:\Proyectos\Plugin Revit y Archicad\Revit a Archicad\Prueba varios archivos\`.

## Permisos que hacen falta (una sola vez, todos juntos)

- Cerrar Revit 2026 (guarda antes lo tuyo) para instalar el plugin nuevo.
- Al abrir Revit después de instalar: pulsar **Cargar una vez** en el aviso de seguridad.
- Control de pantalla de Revit y de Archicad mientras duran las pruebas (la ventana nueva solo se ve así).

## A. Exportar varios archivos

Preparación: cinco copias de `.rvt` (Caso Patron, Casa Larrea, la estructura, Casa Larrea MEP y una dañada a propósito,
cortando el archivo por la mitad).

| # | Qué se hace | Qué debe pasar |
|---|---|---|
| 1 | Abrir Revit 2026 sin ningún proyecto → pestaña **BIM Bridge** → panel **Archicad** → botón **Exportar varios archivos** | El botón se puede pulsar y la ventana se ve entera |
| 2 | Añadir los cinco archivos, perfil Arquitectura, **Exportar** | Salen los cuatro buenos; el dañado queda como «No exportado» con su motivo; la lista no se para |
| 3 | Mirar fecha y tamaño de los cinco `.rvt` | Iguales que antes |
| 4 | **Ver informe** | Dice cuáles salieron, cuáles no y qué parte tardó más |
| 5 | Pulsar **Exportar** otra vez | Repite solo el que falló |
| 6 | Cancelar a mitad de una lista | Lo ya exportado se conserva |
| 7 | Incluir un archivo abierto en Revit, uno vinculado en el proyecto abierto, uno de una versión anterior y uno compartido (si hay) | El abierto se exporta y sigue abierto; el vinculado se rechaza con explicación; el anterior se exporta sin guardarse en 2026; el compartido se abre separado del central |
| 8 | Un archivo al que le falta un vínculo | No se queda esperando en el aviso de Revit |
| 9 | **Importar en Archicad** en una fila | Se abre la importación de ese paquete |
| 10 | Comparar un paquete de la lista con el mismo exportado con **Exportar a Archicad** | Mismos elementos |

## B. Modelo de más de 20 000 elementos

| # | Qué se hace | Meta |
|---|---|---|
| 1 | Revit → abrir una copia de `Caso Patron.rvt` → pestaña **BIM Bridge** → panel **Pruebas** → botón **Hacer modelo grande** | Crea `Modelo grande BIM Bridge.rvt` junto a la copia |
| 2 | Exportarlo con **Exportar varios archivos** y leer en el informe «Lo que más tardó» | Menos de 5 min |
| 3 | Archicad 29, proyecto nuevo guardado con nombre → `medir_importacion.py` con ese paquete | Menos de 20 min y 0 errores; deja «… - medicion.txt» con cada etapa |
| 4 | Importar otra vez | «Sin cambios», sin duplicar |

Si el botón **Hacer modelo grande** no puede copiar algo, el paso 3 se puede hacer sin Revit con
`archicad\tools\paquete_grande.py`, que fabrica un paquete de 20 000 elementos a partir del Caso Patrón.

## C. Importación cortada

1. Empezar a importar el paquete grande en un proyecto nuevo de Archicad.
2. Durante los muros, cerrar el proceso de la paleta (Archicad sigue abierto).
3. Importar el mismo paquete otra vez.
4. Contar en Archicad los muros: los mismos que en Revit, sin repetidos; informe con 0 errores.
