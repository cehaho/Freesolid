; Banc d'essai de hooks.nsh (workflow Desktop) : les variables et l'identifiant
; que le script de Tauri fournit, et rien d'autre.
Unicode true
!include LogicLib.nsh
!include FileFunc.nsh
!include hooks.nsh
!define BUNDLEID "com.etadam.freesolid.essai"
Name "hooks-test"
OutFile "hooks-test.exe"
RequestExecutionLevel user
SilentInstall silent
Var UpdateMode
Var DeleteAppDataCheckboxState

Section
  SetShellVarContext current
  ${GetParameters} $R0
  ${GetOptions} $R0 "/UPDATE" $UpdateMode
  ${IfNot} ${Errors}
    StrCpy $UpdateMode 1
  ${EndIf}
  ${GetOptions} $R0 "/DELETEAPPDATA" $DeleteAppDataCheckboxState
  ${IfNot} ${Errors}
    StrCpy $DeleteAppDataCheckboxState 1
  ${EndIf}
  !insertmacro NSIS_HOOK_PREUNINSTALL
SectionEnd
