//! The main window's permissions, checked as data.
//!
//! Opening a link needs a URL scope: the permission on its own is accepted by the build but
//! refuses every address at run time, and the window cannot tell the user why.

use serde_json::Value;
use std::path::Path;

fn permissions() -> Vec<Value> {
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("capabilities/default.json");
    let text = std::fs::read_to_string(path).expect("capability file is readable");
    let capability: Value = serde_json::from_str(&text).expect("capability file is valid JSON");
    capability["permissions"]
        .as_array()
        .expect("a permission list")
        .clone()
}

fn identifier(permission: &Value) -> &str {
    permission
        .as_str()
        .or_else(|| permission["identifier"].as_str())
        .unwrap_or_default()
}

#[test]
fn opening_links_is_limited_to_web_addresses() {
    let permissions = permissions();
    let opener: Vec<&Value> = permissions
        .iter()
        .filter(|permission| identifier(permission).starts_with("opener:"))
        .collect();
    let [open_url] = opener.as_slice() else {
        panic!("exactly one opener permission expected, got {opener:?}");
    };

    assert_eq!(identifier(open_url), "opener:allow-open-url");
    let allowed: Vec<&str> = open_url["allow"]
        .as_array()
        .expect("the permission carries a URL scope")
        .iter()
        .filter_map(|entry| entry["url"].as_str())
        .collect();
    assert_eq!(allowed, ["https://*", "http://*"]);
}
