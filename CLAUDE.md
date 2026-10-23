# Instrucciones para Claude Code en este repositorio

- Todo en español: documentación, mensajes al usuario, nombres de dominio. La API de Revit y los campos del contrato JSON siguen en inglés.
- El plan está en el proyecto: `plan/plan_trabajo_puente_revit2026_archicad29.md`. Trabaja una fase a la vez y no pases a la siguiente sin cumplir sus criterios de aceptación con el Caso Patrón.
- Cada llamada a Tapir pasa por `ClienteArchicad.tapir()`, que la valida contra el esquema antes de enviarla. Nunca llames a la API JSON por otro camino.
- Nada de `try/except: pass` ni `catch {}` vacíos: cada error termina en el informe (`bimbridge_ac.informe`).
- Unidades del contrato: metros y radianes. Identificador: `UniqueId` de Revit. Arcos: `arcAngle` positivo = antihorario.
- Si cambias el contrato, cambia `schema/v4/`, el Caso Patrón (`caso_patron/generar_paquete.py`) y las pruebas en el mismo cambio.
- Pruebas: `cd archicad && python -m pytest -q tests` y `cd revit && dotnet test`.
- Ciclo por fase: especificación → tickets → TDD → Caso Patrón → `evidence-collector` → revisión de código → `reality-checker`. Los agentes están en `.claude/agents/` (copia de `agentes/`).
