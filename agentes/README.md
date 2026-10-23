# Agentes del plan para Claude Code

Son los 15 agentes que nombra el plan, copiados de `E:\Proyectos\1 AGENTES, SKILS Y OTROS\.opencode\agents\`
y adaptados a Claude Code (sin la línea `mode: subagent` y con `name` en minúsculas).

Desde aquí no puedo escribir en la carpeta `.claude`, así que el último paso lo haces tú,
una sola vez, en PowerShell desde la carpeta del plugin:

```powershell
New-Item -ItemType Directory -Force .claude\agents | Out-Null
Copy-Item agentes\*.md .claude\agents\ -Exclude README.md
```
