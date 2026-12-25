# Instalador único

`BimBridge-<versión>-instalador.exe`: instala BIM Bridge para Revit 2025, 2026 y 2027 y Archicad 29 sin nada más.
Pide permiso de administrador porque escribe en `Archivos de programa`.

## Qué deja en el equipo

| Qué | Dónde |
|---|---|
| Programa (add-in por versión, Python 3.13, importación, mapeos de fábrica, Tapir, licencias) | `C:\Program Files\BIM Bridge` |
| Registro en Revit 2025 y 2026 | `C:\ProgramData\Autodesk\Revit\Addins\<versión>\BimBridge.addin` |
| Registro en Revit 2027 (dejó de leer `ProgramData`) | `C:\Program Files\Autodesk\Revit\Addins\2027\BimBridge.addin` |
| Tapir, solo si no había ninguno | `<Archicad 29>\<carpeta de complementos>\Tapir\` |
| Mapeos del usuario (no se borran al actualizar ni al desinstalar) | `%AppData%\BimBridge\config` |

Qué hizo queda en `instalacion.log` y `estado_instalacion.json`; el desinstalador solo deshace eso.
Una copia de desarrollo en `%AppData%\Autodesk\Revit\Addins` se renombra a `BimBridge.addin.apartado` (Revit no carga dos
complementos con el mismo identificador) y vuelve al desinstalar. `dotnet build -p:Instalar=true` la crea de nuevo: antes de
desarrollar en un equipo con el instalador puesto, desinstálalo.

## Construirlo

GitHub Actions lo construye en cada pull request y en `main` (flujo «Instalador»): el `.exe` queda en *Artifacts*.
A mano, con Python 3.13, el SDK de .NET 10 y NSIS 3.11 o posterior: `python instalador/construir.py`.

Recoge lo que haya en `revit/src`, `archicad/bimbridge_ac`, `config/` y `schema/`, así que las mejoras nuevas entran solas.
Para sacar una versión nueva, sube `<Version>` en `BimBridge.Revit.csproj`. La construcción se detiene si:

- algo no compila con la API de Revit 2025, 2026 o 2027 (en el código, `#if REVIT2025`… para lo que cambie);
- aparece una DLL que no es nuestra (las de Autodesk no se pueden redistribuir);
- una biblioteca de Python no es MIT o falta en `AVISOS_DE_TERCEROS.txt`;
- la huella de Python, Tapir o una biblioteca no es la fijada en `componentes.json` y `requirements.txt`.

## Pruebas

- `python -m pytest instalador/pruebas`: reglas de `configurar.py` con un equipo de mentira.
- `probar_en_windows.py`: instala, actualiza y desinstala de verdad. Solo en un Windows desechable.

## Límites

- **Tapir posterior al 1.7.1**: solo está probado con 1.7.0 y 1.7.1. El instalador avisa y no lo toca. Al regenerar los validadores con
  las definiciones de Tapir 3.1.0 fallan 21 de las 339 pruebas de Python (también hay fallos con las de 1.7.3, 1.8.0 y 2.0.0). El propio
  Tapir ofrece actualizarse desde su menú: conviene soportar las versiones nuevas antes de vender.
- **Varios Archicad abiertos**: se habla siempre con el puerto 19723, el del primero que se abrió.
- **Firma**: sin certificado, Windows (SmartScreen) y Revit avisan de editor desconocido. Con uno, `BIMBRIDGE_FIRMA` firma todo.
- **`LICENCIA.txt`** es un borrador sin revisión legal.
