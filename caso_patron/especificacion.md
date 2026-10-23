# Caso Patrón · cómo construirlo en Revit 2026

El Caso Patrón es el banco de pruebas de todas las fases. `generar_paquete.py` describe
**el mismo modelo** en el formato del contrato; cuando lo construyas en Revit, usa estas
medidas para que el exportador (Fase 2 en adelante) produzca un paquete comparable y
`expected.json` sirva de referencia.

## Construirlo con el botón

En Revit: proyecto nuevo con la plantilla arquitectónica métrica → pestaña *BIM Bridge* →
*Construir Caso Patrón*. Crea casi todo lo de abajo (código en
`revit/src/BimBridge.Revit/CasoPatron/`) y al terminar lista lo que falló y lo que queda a
mano: opciones de diseño, vínculo, mobiliario, cubierta por extrusión, leyenda, cotas, nota
clave y el campo calculado de la tabla de puertas. Se puede volver a pulsar: solo añade lo
que falte (cada elemento lleva `CasoPatron:<clave>` en Comentarios).

Archivo: `Caso Patron.rvt`, plantilla arquitectónica métrica, origen en el punto base del
proyecto, norte real girado 12°, ubicación Lima (-12,0464 / -77,0428).

## Niveles
| Nivel | Elevación | Planta de edificio |
|---|---|---|
| Sótano | -3,00 | Sí |
| Planta baja | 0,00 | Sí |
| Planta 1 | 3,20 | Sí |
| Planta 2 | 6,40 | Sí |
| Ref. alero | 8,90 | **No** (debe ignorarse) |

## Tipos
- Muro básico **Ladrillo 25** (yeso 1,5 + ladrillo 15 núcleo + lana mineral 7 + yeso 1,5) y **Tabique 10**.
- Muro apilado **Zócalo hormigón + ladrillo** (Hormigón 30 hasta 1,00 m, Ladrillo 25 encima).
- Muro cortina **Fachada vidrio 1,5 m**.
- Suelo **Losa HA 20**, techo **Yeso 1,5**, cubierta **Teja 25**.
- Pilares **30 x 30** y **Ø40**, viga **25 x 50**.
- Puerta simple **90 x 210**, ventana fija **120 x 120** y una ventana corredera cuya familia **no** tenga `WINDOW_WIDTH`.

## Planta baja (rectángulo de 12 × 8 m, esquina en el origen)
| Muro | De → a | Línea de ubicación | Volteado |
|---|---|---|---|
| Sur | (0,0) → (12,0) | Eje del muro | No |
| Este | (12,0) → (12,8) | Cara de acabado exterior | No |
| Norte | (12,8) → (0,8) | Cara de acabado interior | Sí |
| Oeste | (0,8) → (0,0) | Cara de núcleo exterior | No |
| Tabique 1 | (6,0) → (6,8) | Eje del núcleo | No |
| Tabique 2 | (0,4) → (6,4) | Cara de núcleo interior | Sí |

Todos de Planta baja a Planta 1. Además:
- **Apilado** de (14,0) a (14,8) y **cortina** de (0,12) a (6,12), 3,20 m.
- En Planta 1, dos **muros curvos** con centro (6,8) y radio 3: uno de 0° a 90° (antihorario) y otro de 180° a 90° (horario).
- En Planta 2, un muro de (0,0) a (0,-4) **unido a la cubierta**.

## Huecos, puertas y ventanas
- Puertas P1 y P2 en el muro sur a 3 y 9 m del inicio; P3 y P4 en el tabique 1 a 2 y 6 m. Cada una abre hacia un lado distinto (las cuatro combinaciones de *Voltear cara* y *Voltear mano*).
- Ventanas V1 (muro este, a 2 m), V2 (muro norte, a 4 m), alféizar 0,90. V3 (muro oeste, a 4 m) con la familia sin `WINDOW_WIDTH`, 1,50 × 1,10, alféizar 1,00.
- Hueco rectangular en el muro este de 5 a 6 m, de 0,50 a 2,50 de altura. Hueco de patinillo de (8,5) a (9,6) que atraviesa todo.

## Losas, techos y cubiertas
- Losa de Planta 1 sobre el rectángulo, con el lado norte en arco (60°) y el hueco del patinillo.
- Losa con pendiente del 5° de (14,5;0) a (18,5;3) en Planta baja.
- Techo de yeso en Cocina + Estar a 2,70.
- Cubierta a cuatro aguas (30°) sobre Planta 2 + 3,00 y alero de 0,50; cubierta a un agua (15°, borde sur) sobre el garaje; una cubierta por extrusión en Planta 1.

## Estructura, escaleras y otros
- Pilar 30 × 30 en (3,2) girado 30°, pilar Ø40 en (9,2), pilar inclinado con base en (3; 6) y cabeza en (3,8; 6), altura 3,20.
- Vigas 25 × 50: (3,2)→(9,2) a 3,20; (3,2)→(3,6) a 3,00; (0,4)→(12,4) en Planta 2.
- Escalera recta del Sótano a Planta baja (17 contrahuellas) en x = 20; escalera en U de Planta baja a Planta 1 (9 + 9) en x = 22,5 a 24,5 con descanso a 1,60. Barandilla de 900 mm en la recta.
- Habitaciones 1 Estar, 2 Cocina, 3 Dormitorio, 4 Baño, 5 Estudio, 6 Garaje.
- Toposólido de (-10,-10) a (30,20) con 5 puntos de relieve.
- Mesa (160 × 80), silla, sofá a 45°, cama a 90° (en la opción de diseño A) e inodoro; grupo "Mesa con silla"; jardinera in situ.
- Dos opciones de diseño ("A - Cama al norte" principal, "B - Cama al este") y un vínculo `Caso Patron - Estructura vecina.rvt` desplazado 30 m en X.

## Vistas, tablas y hojas
- Plantas Planta baja y Planta 1 (1:100), secciones A-A y B-B (1:50), Alzado Sur (1:100), detalle de encuentro muro-losa (1:5), vista de dibujo de carpintería (1:10) y leyenda de muros.
- En la planta baja: un texto, la etiqueta de P1, una etiqueta de habitación, una cota de 12 m, una cota de nivel y una nota clave.
- Tablas: puertas (con el campo calculado *Superficie de paso = Ancho × Altura*), muros (agrupada por tipo, con totales) y habitaciones (con total de área).
- Hojas A-101 y A-201 en A1, A-501 y A-601 en A3, con cajetín, vistas, las tres tablas en A-601 y dos revisiones en A-101.
