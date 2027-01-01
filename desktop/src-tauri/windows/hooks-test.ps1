# Essaie hooks.nsh : seul le raccourci créé par FreeSolid part, et seulement
# quand les données sont supprimées hors mise à jour.
param([Parameter(Mandatory)][string]$Exe)
$ErrorActionPreference = 'Stop'
$data = Join-Path $env:APPDATA 'com.etadam.freesolid.essai\freecad'
$menu = [Environment]::GetFolderPath('Programs')
$ours = Join-Path $menu 'FreeCAD 99.1.lnk'
$other = Join-Path $menu 'FreeCAD 99.2.lnk'
New-Item -ItemType Directory -Force "$data\99.1", "$data\99.2" | Out-Null
New-Item -ItemType File -Force "$data\99.1\.raccourci-menu-demarrer", $ours, $other | Out-Null

function Check([string[]]$Options, [bool]$OursStays) {
  $p = @{ FilePath = $Exe; Wait = $true }
  if ($Options) { $p.ArgumentList = $Options }
  Start-Process @p
  if ((Test-Path $ours) -ne $OursStays) { throw "[$Options] : raccourci de FreeSolid, attendu présent = $OursStays" }
  if (-not (Test-Path $other)) { throw "[$Options] : le raccourci d'un autre FreeCAD a disparu" }
}
Check @() $true
Check @('/DELETEAPPDATA', '/UPDATE') $true
Check @('/DELETEAPPDATA') $false
Write-Host 'Raccourcis : ok'
