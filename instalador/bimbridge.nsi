; Instalador de BIM Bridge. Lo llama construir.py; no se compila a mano.
; Solo copia archivos y ejecuta configurar.pyc, que es quien habla con Revit y Archicad.
; En silencio: BimBridge-x.y.z-instalador.exe /S   (código 0 = bien, 1 = algo no se pudo, 2 = cancelado)

Unicode true
!ifdef AMD64
  Target amd64-unicode
!endif
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"

!define NOMBRE "BIM Bridge"
!define CLAVE "Software\Microsoft\Windows\CurrentVersion\Uninstall\BimBridge"

Name "${NOMBRE}"
OutFile "${SALIDA}"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ShowInstDetails nevershow
ShowUninstDetails nevershow
BrandingText "${NOMBRE} ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${NOMBRE}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "Instalador de ${NOMBRE}"
VIAddVersionKey "LegalCopyright" "© 2026 Julio Ernesto Escobar Noboa"

!ifdef FIRMA
  !finalize '${FIRMA}'
  !uninstfinalize '${FIRMA}'
!endif

Var Resumen
Var Codigo

!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Instalar ${NOMBRE} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Lleva tus modelos de Revit a Archicad como elementos editables.$\r$\n$\r$\nFunciona con Revit 2025, 2026 y 2027 y con Archicad 29. Este instalador trae todo lo necesario.$\r$\n$\r$\nGuarda tu trabajo y cierra Revit y Archicad antes de continuar."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "LICENCIA.txt"
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "${NOMBRE} está instalado"
!define MUI_FINISHPAGE_TEXT "$Resumen"
!define MUI_FINISHPAGE_TEXT_LARGE
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SpanishInternational"

; Revit y Archicad bloquean los archivos que tienen cargados y Archicad solo lee sus complementos al abrirse.
!macro ESPERAR_CIERRE PROCESO PROGRAMA
  ${Do}
    nsExec::ExecToStack '"$SYSDIR\cmd.exe" /c tasklist /FI "IMAGENAME eq ${PROCESO}" /NH | "$SYSDIR\find.exe" /I "${PROCESO}"'
    Pop $0
    Pop $1
    ${If} $0 != "0"
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${PROGRAMA} está abierto.$\r$\n$\r$\nGuarda tu trabajo, cierra ${PROGRAMA} y pulsa Reintentar." /SD IDCANCEL IDRETRY +3
    SetErrorLevel 2
    Quit
  ${Loop}
!macroend

!macro CARPETA
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "${NOMBRE} necesita Windows de 64 bits." /SD IDOK
    SetErrorLevel 2
    Quit
  ${EndIf}
  SetShellVarContext all
  SetRegView 64
  ; Carpeta fija: al actualizar y al desinstalar se borran sus subcarpetas, y así nunca son de otro programa.
  StrCpy $INSTDIR "$PROGRAMFILES64\${NOMBRE}"
!macroend

; Lo que puso una versión anterior. Se conservan estado_instalacion.json (qué deshacer) e instalacion.log.
!macro QUITAR_ARCHIVOS
  RMDir /r "$INSTDIR\revit"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\archicad"
  RMDir /r "$INSTDIR\instalador"
  RMDir /r "$INSTDIR\config"
  RMDir /r "$INSTDIR\schema"
  RMDir /r "$INSTDIR\tapir"
  RMDir /r "$INSTDIR\licencias"
  Delete "$INSTDIR\LICENCIA.txt"
  Delete "$INSTDIR\AVISOS_DE_TERCEROS.txt"
  Delete "$INSTDIR\instalado.json"
  Delete "$INSTDIR\resumen.txt"
!macroend

Function .onInit
  !insertmacro CARPETA
FunctionEnd

Function un.onInit
  !insertmacro CARPETA
FunctionEnd

Section "Instalar"
  !insertmacro ESPERAR_CIERRE "Revit.exe" "Revit"
  !insertmacro ESPERAR_CIERRE "Archicad.exe" "Archicad"

  ClearErrors
  !insertmacro QUITAR_ARCHIVOS
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    MessageBox MB_ICONSTOP "No se pudieron sustituir los archivos de la versión anterior. Reinicia el equipo y vuelve a ejecutar este instalador." /SD IDOK
    SetErrorLevel 2
    Quit
  ${EndIf}

  SetOutPath "$INSTDIR"
  ClearErrors
  File /r "${CARGA}${BARRA}*.*"
  WriteUninstaller "$INSTDIR\desinstalar.exe"
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "No se pudieron copiar los archivos en $INSTDIR." /SD IDOK
    SetErrorLevel 2
    Quit
  ${EndIf}

  WriteRegStr HKLM "${CLAVE}" "DisplayName" "${NOMBRE}"
  WriteRegStr HKLM "${CLAVE}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${CLAVE}" "Publisher" "Julio Ernesto Escobar Noboa"
  WriteRegStr HKLM "${CLAVE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${CLAVE}" "UninstallString" '"$INSTDIR\desinstalar.exe"'
  WriteRegStr HKLM "${CLAVE}" "QuietUninstallString" '"$INSTDIR\desinstalar.exe" /S'
  WriteRegDWORD HKLM "${CLAVE}" "EstimatedSize" ${TAM_KB}
  WriteRegDWORD HKLM "${CLAVE}" "NoModify" 1
  WriteRegDWORD HKLM "${CLAVE}" "NoRepair" 1

  DetailPrint "Conectando con Revit y Archicad…"
  nsExec::ExecToStack '"$INSTDIR\python\python.exe" "$INSTDIR\instalador\configurar.pyc" instalar'
  Pop $Codigo
  Pop $1
  StrCpy $Resumen ""
  ClearErrors
  FileOpen $2 "$INSTDIR\resumen.txt" r
  ${IfNot} ${Errors}
    FileReadWord $2 $3 ; marca de orden de bytes
    ${Do}
      ClearErrors
      FileReadUTF16LE $2 $3
      ${If} ${Errors}
        ${ExitDo}
      ${EndIf}
      StrCpy $Resumen "$Resumen$3"
    ${Loop}
    FileClose $2
  ${EndIf}
  ${If} $Codigo != "0"
    ${If} $Resumen == ""
      StrCpy $Resumen "Los archivos se copiaron, pero no se pudo conectar con Revit y Archicad ($Codigo). $1"
    ${EndIf}
    SetErrorLevel 1
  ${EndIf}
SectionEnd

Section "Uninstall"
  !insertmacro ESPERAR_CIERRE "Revit.exe" "Revit"
  !insertmacro ESPERAR_CIERRE "Archicad.exe" "Archicad"
  nsExec::ExecToStack '"$INSTDIR\python\python.exe" "$INSTDIR\instalador\configurar.pyc" desinstalar'
  Pop $Codigo
  Pop $1
  ${If} $Codigo != "0"
    MessageBox MB_ICONEXCLAMATION "No se pudo quitar todo. El detalle está en $INSTDIR\instalacion.log." /SD IDOK
    SetErrorLevel 1
  ${Else}
    Delete "$INSTDIR\estado_instalacion.json"
    Delete "$INSTDIR\instalacion.log"
  ${EndIf}
  !insertmacro QUITAR_ARCHIVOS
  Delete "$INSTDIR\desinstalar.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "${CLAVE}"
SectionEnd
