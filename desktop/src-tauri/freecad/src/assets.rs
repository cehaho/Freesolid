//! Quelle archive FreeCAD télécharger pour cette machine.
//!
//! Les noms suivent les releases GitHub de FreeCAD :
//! - série 1.x : `FreeCAD_<v>-<OS>-<arch>-py311.<ext>`, chacune accompagnée
//!   d'un `<nom>-SHA256.txt` (vérifié sur 1.1.3) ;
//! - depuis 26.3 : `FreeCAD_<v>-<OS>-<arch>.<ext>`, macOS portant sa version
//!   minimale (`macOS11-arm64`, `macOS10-x86_64`), sans fichier d'empreinte :
//!   c'est l'API de GitHub qui la donne (vérifié sur 26.3).

use serde::Serialize;

const RELEASES: &str = "https://github.com/FreeCAD/FreeCAD/releases/download";
const RELEASE_API: &str = "https://api.github.com/repos/FreeCAD/FreeCAD/releases/tags";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum AssetKind {
    AppImage,
    SevenZip,
    Dmg,
}

/// Où lire l'empreinte SHA-256 de l'archive.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(tag = "source", content = "url", rename_all = "lowercase")]
pub enum Checksum {
    /// Un `*-SHA256.txt` à côté de l'archive (série 1.x).
    File(String),
    /// La release dans l'API de GitHub : champ `digest` de chaque archive.
    Api(String),
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Asset {
    pub version: String,
    pub file_name: String,
    pub url: String,
    pub checksum: Checksum,
    pub kind: AssetKind,
}

/// `os` et `arch` au sens de `std::env::consts` (« linux », « x86_64 »…).
pub fn asset_for(version: &str, os: &str, arch: &str) -> Option<Asset> {
    let (os_label, arch_label, ext, kind) = match (os, arch) {
        ("linux", "x86_64") => ("Linux", "x86_64", "AppImage", AssetKind::AppImage),
        ("linux", "aarch64") => ("Linux", "aarch64", "AppImage", AssetKind::AppImage),
        ("windows", "x86_64") => ("Windows", "x86_64", "7z", AssetKind::SevenZip),
        ("macos", "aarch64") => ("macOS", "arm64", "dmg", AssetKind::Dmg),
        ("macos", "x86_64") => ("macOS", "x86_64", "dmg", AssetKind::Dmg),
        _ => return None,
    };
    let old_names = version.starts_with("0.") || version.starts_with("1.");
    let file_name = if old_names {
        format!("FreeCAD_{version}-{os_label}-{arch_label}-py311.{ext}")
    } else {
        // Pour Apple Silicon, la variante macOS 11 : elle tourne aussi sur
        // les versions suivantes, celle de macOS 15 non.
        let minimum = match (os, arch) {
            ("macos", "aarch64") => "11",
            ("macos", _) => "10",
            _ => "",
        };
        format!("FreeCAD_{version}-{os_label}{minimum}-{arch_label}.{ext}")
    };
    let url = format!("{RELEASES}/{version}/{file_name}");
    Some(Asset {
        version: version.to_string(),
        checksum: if old_names {
            Checksum::File(format!("{url}-SHA256.txt"))
        } else {
            Checksum::Api(format!("{RELEASE_API}/{version}"))
        },
        url,
        file_name,
        kind,
    })
}

/// L'archive pour la machine qui exécute ce code.
pub fn asset_for_host(version: &str) -> Option<Asset> {
    asset_for(version, std::env::consts::OS, std::env::consts::ARCH)
}

/// Première empreinte hex de 64 caractères d'un `*-SHA256.txt`
/// (format `sha256sum` : « <hex> *nom » ou « <hex>  nom »).
pub fn parse_sha256(text: &str) -> Option<String> {
    text.split_whitespace()
        .map(|w| w.trim_start_matches('*'))
        .find(|w| w.len() == 64 && w.chars().all(|c| c.is_ascii_hexdigit()))
        .map(|w| w.to_ascii_lowercase())
}

/// L'empreinte de `file_name` dans la réponse de l'API (« sha256:<hex> »).
pub fn digest_from_release(json: &str, file_name: &str) -> Option<String> {
    let release: serde_json::Value = serde_json::from_str(json).ok()?;
    let digest = release
        .get("assets")?
        .as_array()?
        .iter()
        .find(|a| a.get("name").and_then(|n| n.as_str()) == Some(file_name))?
        .get("digest")?
        .as_str()?
        .strip_prefix("sha256:")?;
    parse_sha256(digest)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names_since_26_3() {
        let name = |os, arch| asset_for("26.3", os, arch).unwrap().file_name;
        assert_eq!(
            name("linux", "x86_64"),
            "FreeCAD_26.3-Linux-x86_64.AppImage"
        );
        assert_eq!(
            name("linux", "aarch64"),
            "FreeCAD_26.3-Linux-aarch64.AppImage"
        );
        assert_eq!(name("windows", "x86_64"), "FreeCAD_26.3-Windows-x86_64.7z");
        assert_eq!(name("macos", "aarch64"), "FreeCAD_26.3-macOS11-arm64.dmg");
        assert_eq!(name("macos", "x86_64"), "FreeCAD_26.3-macOS10-x86_64.dmg");
        assert_eq!(
            asset_for("26.3", "linux", "x86_64").unwrap().checksum,
            Checksum::Api("https://api.github.com/repos/FreeCAD/FreeCAD/releases/tags/26.3".into())
        );
    }

    #[test]
    fn digest_of_the_right_asset() {
        let hex = "e2028091b1e4168ce75f62f49e9a6694932f7865911a712efed1368ee96c39b2";
        let json = format!(
            r#"{{"assets":[{{"name":"a.zsync","digest":"sha256:00"}},
                {{"name":"a","digest":"sha256:{hex}"}},{{"name":"b","digest":null}}]}}"#
        );
        assert_eq!(digest_from_release(&json, "a").as_deref(), Some(hex));
        assert!(digest_from_release(&json, "a.zsync").is_none());
        assert!(digest_from_release(&json, "b").is_none());
        assert!(digest_from_release(&json, "absent").is_none());
        assert!(digest_from_release("pas du json", "a").is_none());
    }

    #[test]
    fn linux_x86_64_matches_readme_url() {
        let a = asset_for("1.1.3", "linux", "x86_64").unwrap();
        assert_eq!(
            a.url,
            "https://github.com/FreeCAD/FreeCAD/releases/download/1.1.3/FreeCAD_1.1.3-Linux-x86_64-py311.AppImage"
        );
        assert_eq!(a.checksum, Checksum::File(format!("{}-SHA256.txt", a.url)));
        assert_eq!(a.kind, AssetKind::AppImage);
    }

    #[test]
    fn other_platforms() {
        assert_eq!(
            asset_for("1.1.3", "windows", "x86_64").unwrap().file_name,
            "FreeCAD_1.1.3-Windows-x86_64-py311.7z"
        );
        assert_eq!(
            asset_for("1.1.3", "macos", "aarch64").unwrap().file_name,
            "FreeCAD_1.1.3-macOS-arm64-py311.dmg"
        );
        assert_eq!(
            asset_for("1.1.3", "macos", "x86_64").unwrap().file_name,
            "FreeCAD_1.1.3-macOS-x86_64-py311.dmg"
        );
        assert_eq!(
            asset_for("1.1.3", "linux", "aarch64").unwrap().file_name,
            "FreeCAD_1.1.3-Linux-aarch64-py311.AppImage"
        );
        assert!(asset_for("1.1.3", "windows", "aarch64").is_none());
        assert!(asset_for("1.1.3", "freebsd", "x86_64").is_none());
    }

    #[test]
    fn sha256_formats() {
        let star = "9c6959dc9c4dba64dd818a62447e3dfedb4221d776fb044b239d462f150bcec4 *FreeCAD.7z\n";
        let plain =
            "3A853EB69EE595F779F2255DBF80A765926981D8FF68903CEFEE4DFB03A8F5EF  FreeCAD.AppImage";
        assert_eq!(
            parse_sha256(star).unwrap(),
            "9c6959dc9c4dba64dd818a62447e3dfedb4221d776fb044b239d462f150bcec4"
        );
        assert_eq!(
            parse_sha256(plain).unwrap(),
            "3a853eb69ee595f779f2255dbf80a765926981d8ff68903cefee4dfb03a8f5ef"
        );
        assert!(parse_sha256("garbage").is_none());
    }
}
