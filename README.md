# BIM Bridge · Revit 2026 → Archicad 29

Puente que lleva un modelo de Revit 2026 a Archicad 29 como elementos nativos editables,
con capas, propiedades, vistas, planos y tablas. El plan completo está en el proyecto
(`plan/plan_trabajo_puente_revit2026_archicad29.md`, 22 fases en 5 entregas).

```
Revit 2026 (add-in C#)  ──escribe──►  archivo .bimbridge (zip)  ──lee──►  Archicad 29 (Python + Tapir)
```

## Carpetas

| Carpeta | Qué hay |
|---|---|
| `revit/` | Solución C# .NET 8: `BimBridge.Revit` (add-in), `BimBridge.Core` (lógica sin Revit) y sus pruebas. |
| `archicad/` | Inyector Python (`bimbridge_ac`), guiones de las pruebas de viabilidad (`spikes/`) y pruebas (`tests/`). |
| `schema/v4/` | Contrato de datos: JSON Schema de cada archivo del `.bimbridge`, del informe, de `mapping_state.json` y de `config/`. |
| `config/` | Mapeos editables: capas, tipos → favoritos, familias → GDL, parámetros y materiales. |
| `caso_patron/` | Especificación del modelo de pruebas, su paquete escrito a mano y `expected.json`. |
| `vendor/tapir/` | Definiciones de comandos de Tapir de las que salen los validadores. |
| `docs/` | Decisiones (ADR), glosario, pruebas de viabilidad y estado de cada fase. |

## Requisitos

- Revit 2026, Visual Studio 2022 17.8+ o el SDK de .NET 8 (para compilar el add-in).
- Archicad 29 con Tapir ≥ 1.7.0.
- Python 3.11 o superior con `pip install -r archicad/requirements.txt`.

## Uso rápido

```powershell
# Add-in de Revit: compilar e instalar en %AppData%\Autodesk\Revit\Addins\2026
cd revit
dotnet build -c Debug -p:Instalar=true

# Inyector: dependencias y pruebas
cd ..\archicad
py -3.11 -m pip install -r requirements.txt
py -3.11 -m pytest -q tests

# Validar un paquete
py -3.11 validar_paquete.py ..\caso_patron\caso_patron.bimbridge

# Con Archicad 29 abierto: el "hola" y las pruebas de viabilidad
py -3.11 spikes\hola.py
py -3.11 spikes\p4_lado_exterior_muro.py
```

Tras instalar o actualizar Tapir, copia sus `command_definitions.js` y
`common_schema_definitions.js` a `vendor/tapir/` y regenera los validadores:

```powershell
py -3.11 archicad\tools\generar_validadores.py
```

## Estado

Ver `docs/estado.md`.
