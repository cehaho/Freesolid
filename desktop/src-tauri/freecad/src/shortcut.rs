//! Entrée « FreeCAD <version> » du menu Démarrer de Windows, pour le FreeCAD
//! que FreeSolid a installé : l'archive officielle n'en crée pas, seul
//! l'installeur de FreeCAD le fait.

use crate::locate::{find_freecadcmd_under, managed_dir};
use std::io;
use std::path::{Path, PathBuf};

/// Témoin posé dans le dossier de la version une fois le raccourci créé :
/// supprimé par l'utilisateur, il ne revient pas. `windows/hooks.nsh` le lit
/// aussi, pour ne retirer que les raccourcis créés ici.
pub const MARKER: &str = ".raccourci-menu-demarrer";

/// Nom du raccourci ; `windows/hooks.nsh` le reconstruit, garder les deux
/// d'accord.
pub fn shortcut_name(version: &str) -> String {
    format!("FreeCAD {version}.lnk")
}

/// Crée le raccourci s'il ne l'a jamais été. Renvoie son chemin s'il vient
/// d'être créé. Sans effet hors de Windows.
pub fn ensure_start_menu_shortcut(data_dir: &Path, version: &str) -> io::Result<Option<PathBuf>> {
    #[cfg(windows)]
    {
        let dir = managed_dir(data_dir, version);
        if dir.join(MARKER).exists() || !dir.is_dir() {
            return Ok(None);
        }
        ensure_in(data_dir, version, &win::start_menu()?, win::create_link)
    }
    #[cfg(not(windows))]
    {
        let _ = (data_dir, version);
        Ok(None)
    }
}

/// La décision, sans Windows : `create(raccourci, cible)` est injecté.
#[cfg_attr(not(windows), allow(dead_code))]
fn ensure_in(
    data_dir: &Path,
    version: &str,
    menu: &Path,
    create: impl Fn(&Path, &Path) -> io::Result<()>,
) -> io::Result<Option<PathBuf>> {
    let dir = managed_dir(data_dir, version);
    let marker = dir.join(MARKER);
    if marker.exists() {
        return Ok(None);
    }
    // `freecad.exe` (la fenêtre) est à côté de `freecadcmd.exe`.
    let Some(target) = find_freecadcmd_under(&dir)
        .map(|cmd| cmd.with_file_name("freecad.exe"))
        .filter(|exe| exe.is_file())
    else {
        return Ok(None);
    };
    let link = menu.join(shortcut_name(version));
    if link.exists() {
        // Celui d'une autre installation de FreeCAD : on n'y touche pas.
        return Ok(None);
    }
    std::fs::create_dir_all(menu)?;
    create(&link, &target)?;
    std::fs::write(&marker, "")?;
    Ok(Some(link))
}

#[cfg(windows)]
mod win {
    use std::io;
    use std::path::{Path, PathBuf};
    use windows::core::{Interface, HSTRING};
    use windows::Win32::System::Com::{
        CoCreateInstance, CoInitializeEx, CoTaskMemFree, CoUninitialize, IPersistFile,
        CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED,
    };
    use windows::Win32::UI::Shell::{
        FOLDERID_Programs, IShellLinkW, SHGetKnownFolderPath, ShellLink, KF_FLAG_DEFAULT,
    };

    /// Menu Démarrer de l'utilisateur courant, même redirigé.
    pub fn start_menu() -> io::Result<PathBuf> {
        unsafe {
            let raw = SHGetKnownFolderPath(&FOLDERID_Programs, KF_FLAG_DEFAULT, None)?;
            let path = raw.to_string();
            CoTaskMemFree(Some(raw.0 as *const _));
            path.map(PathBuf::from).map_err(io::Error::other)
        }
    }

    pub fn create_link(link: &Path, target: &Path) -> io::Result<()> {
        unsafe {
            // Échoue si le fil est déjà initialisé autrement : COM y marche
            // quand même, et ce n'est alors pas à nous de le fermer.
            let initialized = CoInitializeEx(None, COINIT_APARTMENTTHREADED).is_ok();
            let result = write_link(link, target);
            if initialized {
                CoUninitialize();
            }
            result.map_err(Into::into)
        }
    }

    unsafe fn write_link(link: &Path, target: &Path) -> windows::core::Result<()> {
        let shell: IShellLinkW = CoCreateInstance(&ShellLink, None, CLSCTX_INPROC_SERVER)?;
        let target_w = HSTRING::from(target);
        shell.SetPath(&target_w)?;
        shell.SetIconLocation(&target_w, 0)?;
        if let Some(dir) = target.parent() {
            shell.SetWorkingDirectory(&HSTRING::from(dir))?;
        }
        shell
            .cast::<IPersistFile>()?
            .Save(&HSTRING::from(link), true)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    /// Un faux FreeCAD 26.3, rangé comme dans l'archive officielle.
    fn fake_install(data: &Path) -> PathBuf {
        let bin = managed_dir(data, "26.3")
            .join("FreeCAD_26.3-Windows-x86_64")
            .join("bin");
        fs::create_dir_all(&bin).unwrap();
        fs::write(bin.join(crate::locate::binary_names()[0]), "").unwrap();
        fs::write(bin.join("freecad.exe"), "").unwrap();
        bin.join("freecad.exe")
    }

    fn write_target(link: &Path, target: &Path) -> io::Result<()> {
        fs::write(link, target.to_string_lossy().as_bytes())
    }

    #[test]
    fn created_once_and_not_recreated_after_deletion() {
        let root = tempfile::tempdir().unwrap();
        let menu = root.path().join("menu");
        let exe = fake_install(root.path());
        let link = ensure_in(root.path(), "26.3", &menu, write_target)
            .unwrap()
            .unwrap();
        assert_eq!(link, menu.join("FreeCAD 26.3.lnk"));
        assert_eq!(fs::read_to_string(&link).unwrap(), exe.to_string_lossy());
        fs::remove_file(&link).unwrap();
        assert!(ensure_in(root.path(), "26.3", &menu, write_target)
            .unwrap()
            .is_none());
        assert!(!link.exists());
    }

    #[test]
    fn nothing_without_managed_freecad() {
        let root = tempfile::tempdir().unwrap();
        let menu = root.path().join("menu");
        assert!(ensure_in(root.path(), "26.3", &menu, write_target)
            .unwrap()
            .is_none());
        assert!(!menu.exists());
    }

    #[test]
    fn existing_shortcut_is_left_alone() {
        let root = tempfile::tempdir().unwrap();
        fake_install(root.path());
        let link = root.path().join("FreeCAD 26.3.lnk");
        fs::write(&link, "autre").unwrap();
        assert!(ensure_in(root.path(), "26.3", root.path(), write_target)
            .unwrap()
            .is_none());
        assert_eq!(fs::read_to_string(&link).unwrap(), "autre");
        assert!(!managed_dir(root.path(), "26.3").join(MARKER).exists());
    }

    #[test]
    fn failure_is_retried_next_time() {
        let root = tempfile::tempdir().unwrap();
        let menu = root.path().join("menu");
        fake_install(root.path());
        let fail = |_: &Path, _: &Path| Err(io::Error::other("non"));
        assert!(ensure_in(root.path(), "26.3", &menu, fail).is_err());
        assert!(ensure_in(root.path(), "26.3", &menu, write_target)
            .unwrap()
            .is_some());
    }

    /// Le vrai raccourci, relu par Windows lui-même, chemin accentué compris.
    #[cfg(windows)]
    #[test]
    fn windows_reads_the_shortcut_back() {
        let root = tempfile::tempdir().unwrap();
        let data = root.path().join("Élodie Žižek");
        let menu = root.path().join("menu");
        let exe = fake_install(&data);
        let link = ensure_in(&data, "26.3", &menu, win::create_link)
            .unwrap()
            .unwrap();
        assert!(win::start_menu().unwrap().is_dir());
        let out = std::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                "[Console]::OutputEncoding = [Text.Encoding]::UTF8; \
                 $f = (New-Object -ComObject Shell.Application).Namespace((Split-Path $env:LNK)); \
                 $l = $f.ParseName((Split-Path $env:LNK -Leaf)).GetLink; \
                 $l.Path; $l.WorkingDirectory",
            ])
            .env("LNK", &link)
            .output()
            .unwrap();
        let text = String::from_utf8_lossy(&out.stdout).to_string();
        let lines: Vec<&str> = text.lines().map(str::trim).collect();
        // Les noms courts (RUNNER~1) de %TEMP% peuvent être développés.
        let same = |a: &str, b: &Path| {
            fs::canonicalize(a).ok().is_some()
                && fs::canonicalize(a).ok() == fs::canonicalize(b).ok()
        };
        assert!(same(lines[0], &exe), "{text}");
        assert!(same(lines[1], exe.parent().unwrap()), "{text}");
    }
}
