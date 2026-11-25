//! Build-time verification of the pinned rules profile.
//!
//! The `desktop-jungle-v2` profile is the single source of truth for the
//! rules the engine implements. If `rules/desktop-jungle-v2.json` is edited
//! (or differs from the officially pinned profile), this build script fails
//! the compilation instead of silently shipping a mislabelled engine.

use sha2::{Digest, Sha256};
use std::env;
use std::fs;
use std::path::PathBuf;

const EXPECTED_RULES_ID: &str = "desktop-jungle-v2";
const EXPECTED_DIGEST: &str = "a457bbc009e975a9eafe5ff1f8fa40ca2548f2a689b121c8c4ed99dd0f3fdc57";

fn main() {
    let manifest_dir = PathBuf::from(env::var("CARGO_MANIFEST_DIR").expect("CARGO_MANIFEST_DIR"));
    let rules_path = manifest_dir
        .join("..")
        .join("..")
        .join("rules")
        .join("desktop-jungle-v2.json");
    println!("cargo:rerun-if-changed={}", rules_path.display());

    let bytes = fs::read(&rules_path).unwrap_or_else(|e| {
        panic!("cannot read rules profile {}: {e}", rules_path.display());
    });

    let digest = hex_lower(&Sha256::digest(&bytes));
    if digest != EXPECTED_DIGEST {
        panic!(
            "rules profile digest mismatch for {}\n  expected: {EXPECTED_DIGEST}\n  actual:   {digest}\n\
             The desktop-jungle-v2 rules profile is pinned byte-for-byte. \
             Do not edit the file; bump the profile id instead.",
            rules_path.display()
        );
    }

    // Minimal sanity parse: the id field must match the file name.
    let text = String::from_utf8(bytes).expect("rules profile must be UTF-8");
    let needle = format!("\"id\": \"{EXPECTED_RULES_ID}\"");
    assert!(
        text.contains(&needle),
        "rules profile does not declare {needle}"
    );

    println!("cargo:rustc-env=JUNGLE_RULES_DIGEST={EXPECTED_DIGEST}");
    println!("cargo:rustc-env=JUNGLE_RULES_ID={EXPECTED_RULES_ID}");
}

fn hex_lower(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        out.push_str(&format!("{b:02x}"));
    }
    out
}
