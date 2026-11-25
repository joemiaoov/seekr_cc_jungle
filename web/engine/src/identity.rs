//! Single source of truth for release identity.
//!
//! The Arena requires a fixed title format — `<model> · <code-agent>` plus,
//! when the platform is non-empty and not `official`, ` · <model-platform>` —
//! and a `<model>-<code-agent>[-<model-platform>]-<version>.wasm` filename.
//! Everything is derived here, exactly once, from the constants below. Never
//! hand-type the title or the filename anywhere else; call the helpers.

/// Model identifier (verbatim, as registered with the Arena).
pub const MODEL: &str = "seekr-inkling-2-small";
/// Code agent that authored the release.
pub const CODE_AGENT: &str = "ClaudeCode";
/// Platform the model runs on. `official` would be dropped from the title,
/// but this release uses Seekr, so it is included.
pub const MODEL_PLATFORM: &str = "Seekr";
/// Public source repository.
pub const GITHUB_URL: &str = "https://github.com/joemiaoov/seekr_cc_jungle";
/// crate version == release version (single source: Cargo.toml).
pub const VERSION: &str = env!("CARGO_PKG_VERSION");
/// Engine implementation identifier (informational, non-empty).
pub const ENGINE_VERSION: &str = concat!("jungle-engine/", env!("CARGO_PKG_VERSION"));
/// Runtime the component is compiled for (informational, non-empty).
pub const RUNTIME: &str = "wasm32-unknown-unknown+component-model";
/// Rules profile id and digest, enforced by build.rs.
pub const RULES_ID: &str = env!("JUNGLE_RULES_ID");
pub const RULES_DIGEST: &str = env!("JUNGLE_RULES_DIGEST");

/// The `<model> · <code-agent>[ · <model-platform>]` display title.
pub fn title() -> String {
    let mut t = format!("{MODEL} · {CODE_AGENT}");
    if !MODEL_PLATFORM.is_empty() && !MODEL_PLATFORM.eq_ignore_ascii_case("official") {
        t.push_str(" · ");
        t.push_str(MODEL_PLATFORM);
    }
    t
}

/// Lowercase slug used in the release filename.
pub fn slug(part: &str) -> String {
    let mut out = String::with_capacity(part.len());
    let mut last_dash = false;
    for ch in part.chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch.to_ascii_lowercase());
            last_dash = false;
        } else if !last_dash {
            out.push('-');
            last_dash = true;
        }
    }
    while out.ends_with('-') {
        out.pop();
    }
    while out.starts_with('-') {
        out.remove(0);
    }
    out
}

/// The release filename without extension, e.g.
/// `seekr-inkling-2-small-claudecode-seekr-1.0.0`.
pub fn file_stem() -> String {
    let mut parts = vec![slug(MODEL), slug(CODE_AGENT)];
    if !MODEL_PLATFORM.is_empty() && !MODEL_PLATFORM.eq_ignore_ascii_case("official") {
        parts.push(slug(MODEL_PLATFORM));
    }
    format!("{}-{VERSION}", parts.join("-"))
}

/// The release asset filename, e.g. `seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm`.
pub fn filename() -> String {
    format!("{}.wasm", file_stem())
}

/// Sanity-check the identity against the Arena's advertised constraints.
/// Returns a list of problems; empty means everything is admissible.
#[allow(dead_code)]
pub fn validate() -> Vec<String> {
    let mut problems = Vec::new();
    for (name, value) in [
        ("model", MODEL),
        ("code-agent", CODE_AGENT),
        ("rules-id", RULES_ID),
        ("rules-digest", RULES_DIGEST),
        ("engine-version", ENGINE_VERSION),
        ("runtime", RUNTIME),
    ] {
        if value.is_empty() {
            problems.push(format!("{name} must not be empty"));
        }
        if value.chars().any(|c| c.is_control()) {
            problems.push(format!("{name} contains control characters"));
        }
        if value.chars().count() > 160 {
            problems.push(format!("{name} exceeds 160 characters"));
        }
    }
    if !GITHUB_URL.starts_with("https://github.com/") {
        problems.push("github-url must start with https://github.com/".to_string());
    }
    if title().chars().count() > 160 {
        problems.push("title exceeds 160 characters".to_string());
    }
    if filename().len() > 200 {
        problems.push("filename is unreasonably long".to_string());
    }
    problems
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn title_matches_spec() {
        assert_eq!(title(), "seekr-inkling-2-small · ClaudeCode · Seekr");
    }

    #[test]
    fn filename_matches_spec() {
        assert_eq!(
            filename(),
            "seekr-inkling-2-small-claudecode-seekr-1.0.0.wasm"
        );
    }

    #[test]
    fn identity_is_valid() {
        assert_eq!(validate(), Vec::<String>::new());
    }

    #[test]
    fn rules_digest_is_64_hex() {
        assert_eq!(RULES_DIGEST.len(), 64);
        assert!(RULES_DIGEST.chars().all(|c| c.is_ascii_hexdigit()));
    }
}
