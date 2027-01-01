; Crochets du désinstalleur NSIS de Tauri.
;
; Quand l'utilisateur coche « supprimer les données », le FreeCAD installé
; par FreeSolid disparaît : retirer avant ses raccourcis du menu Démarrer.
; Seuls partent ceux dont freecad/src/shortcut.rs a posé le témoin.
!macro NSIS_HOOK_PREUNINSTALL
  ${If} $DeleteAppDataCheckboxState = 1
  ${AndIf} $UpdateMode <> 1
    Push $0
    Push $1
    FindFirst $0 $1 "$APPDATA\${BUNDLEID}\freecad\*"
    ${DoWhile} $1 != ""
      ${If} ${FileExists} "$APPDATA\${BUNDLEID}\freecad\$1\.raccourci-menu-demarrer"
        Delete "$SMPROGRAMS\FreeCAD $1.lnk"
      ${EndIf}
      FindNext $0 $1
    ${Loop}
    FindClose $0
    Pop $1
    Pop $0
  ${EndIf}
!macroend
