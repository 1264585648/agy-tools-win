//! The Python core (`agy-core`): where it lives and how short commands are run.

// [INPUT]
// - proc::run (POS: 带期限的子进程)
// - shell_env::get, home (POS: 登录 shell 环境)
// [OUTPUT]
// - locate: 定位 agy-core
// - command: 带登录 shell 环境的核心命令
// - run_json / run_json_with_input: 运行短命令（可经标准输入传入内容）并解析其输出的 JSON
// [POS] Python 核心调用。找到 agy-core（应用包内，开发版回退到源码目录），以用户的登录 shell
//       环境运行短命令并取回 JSON。

use crate::{platform, proc, shell_env};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

pub const SHORT_COMMAND_TIMEOUT: Duration = Duration::from_secs(90);
const MISSING: &str = "找不到 Agy 核心组件，请重新安装应用";
const UNREADABLE: &str = "Agy 核心组件没有返回有效结果，请重新打开应用后再试";
const FAILED: &str = "Agy 核心组件运行失败，请重新打开应用后再试";

/// The core inside the app bundle; development builds also fall back to the sources.
fn candidates() -> Vec<PathBuf> {
    let mut found: Vec<PathBuf> = std::env::current_exe()
        .ok()
        .and_then(|executable| platform::bundled_core(&executable))
        .into_iter()
        .collect();
    if cfg!(debug_assertions) {
        found.push(Path::new(env!("CARGO_MANIFEST_DIR")).join("../../bin/agy-core"));
    }
    found
}

pub fn locate() -> Result<PathBuf, String> {
    candidates()
        .into_iter()
        .find(|path| path.is_file())
        .ok_or_else(|| MISSING.to_string())
}

/// A core invocation with the user's login environment, ready to be spawned.
pub fn command(args: &[&str]) -> Result<Command, String> {
    let (program, leading) = platform::core_program(&locate()?);
    let mut command = Command::new(program);
    platform::hide_window(&mut command);
    command
        .args(leading)
        .args(args)
        .env_clear()
        .envs(shell_env::get())
        .current_dir(shell_env::home());
    Ok(command)
}

/// Runs a short command and returns the JSON object it printed.
pub fn run_json(args: &[&str]) -> Result<Value, String> {
    run_json_with_input(args, None, SHORT_COMMAND_TIMEOUT)
}

/// Runs a command with `input` on its stdin, allowing it `timeout`, and returns its JSON.
pub fn run_json_with_input(
    args: &[&str],
    input: Option<&[u8]>,
    timeout: Duration,
) -> Result<Value, String> {
    let output = proc::run_with_input(&mut command(args)?, input, timeout).map_err(|error| {
        eprintln!("agy-core {args:?}: {error}");
        match error.kind() {
            std::io::ErrorKind::NotFound | std::io::ErrorKind::PermissionDenied => {
                MISSING.to_string()
            }
            _ => FAILED.to_string(),
        }
    })?;
    interpret(output.status.success(), &output.stdout, &output.stderr)
}

/// The answer in the last line of stdout. The core reports failures as `{"error": "..."}`,
/// already worded for the user; anything else it prints (a Python traceback) stays in the log.
fn interpret(success: bool, stdout: &[u8], stderr: &[u8]) -> Result<Value, String> {
    let text = String::from_utf8_lossy(stdout);
    let parsed = text
        .lines()
        .rev()
        .find(|line| !line.trim().is_empty())
        .and_then(|line| serde_json::from_str::<Value>(line).ok());
    match parsed {
        Some(value) => match value.get("error").and_then(Value::as_str) {
            Some(message) => Err(message.to_string()),
            None if success => Ok(value),
            None => Err(FAILED.to_string()),
        },
        None => {
            eprintln!(
                "agy-core: unreadable output: {}",
                String::from_utf8_lossy(stderr)
            );
            Err(UNREADABLE.to_string())
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn returns_the_last_json_line() {
        let value = interpret(true, b"warning\n{\"ok\": true}\n\n", b"").expect("ok");
        assert_eq!(value["ok"], true);
    }

    #[test]
    fn surfaces_the_cores_own_error_message() {
        let error = interpret(false, "{\"error\": \"账号不存在\"}\n".as_bytes(), b"").unwrap_err();
        assert_eq!(error, "账号不存在");
    }

    #[test]
    fn keeps_tracebacks_out_of_the_message() {
        let error = interpret(false, b"", b"Traceback (most recent call last): ...").unwrap_err();
        assert_eq!(error, UNREADABLE);
    }

    #[test]
    fn a_failing_exit_without_an_error_field_is_a_failure() {
        assert_eq!(interpret(false, b"{\"fine\": 1}", b"").unwrap_err(), FAILED);
    }

    #[test]
    fn the_bundle_configuration_puts_the_core_where_it_is_looked_for() {
        let config: Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).expect("valid config");
        let resources = &config["bundle"]["resources"];
        let target = resources["../../bin/agy-core"]
            .as_str()
            .expect("the core is listed as a bundle resource");
        let executable = Path::new("/somewhere/Agy.app/Contents/MacOS/agy-manager");
        let found = crate::platform::bundled_core(executable).expect("a parent directory");
        assert!(
            found.ends_with(target),
            "{found:?} does not end with {target}"
        );
        // agylib's subpackages ship too: a glob over agylib/*.py does not reach them.
        assert!(resources["../../agylib/osapi/*.py"].is_string());
    }

    #[test]
    fn a_development_build_finds_the_core_in_the_sources() {
        assert!(locate().is_ok());
    }
}
