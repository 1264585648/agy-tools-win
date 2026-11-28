//! What differs between macOS and Windows for the shell: starting the Python core, where the
//! bundle keeps it, and stopping a process tree.

// [INPUT] 无项目内依赖
// [OUTPUT]
// - core_program: 启动核心脚本的程序与前置参数（Windows 经由 Python 解释器）
// - bundled_core: 安装包内核心脚本的位置
// - terminate / kill_tree: 请求结束进程；强制结束整棵进程树
// - hide_window: 短命令不弹控制台窗口
// [POS] 平台差异。Rust 外壳里唯一出现 cfg(windows)/cfg(unix) 分支的地方。

use std::path::{Path, PathBuf};
use std::process::Command;

/// Where the build puts the core, relative to the app executable.
pub fn bundled_core(executable: &Path) -> Option<PathBuf> {
    if cfg!(windows) {
        // NSIS/MSI install resources next to the executable.
        Some(executable.parent()?.join("core/bin/agy-core"))
    } else {
        // `Contents/MacOS/<exe>` -> `Contents/Resources/...`
        Some(executable.parent()?.parent()?.join("Resources/core/bin/agy-core"))
    }
}

/// The program that runs the core script, and the arguments that come before the script's own.
/// The core is a Python script without an extension: Windows cannot execute it directly.
pub fn core_program(script: &Path) -> (PathBuf, Vec<String>) {
    if cfg!(windows) {
        let python = std::env::var("AGY_PYTHON").unwrap_or_else(|_| "python".to_string());
        (
            PathBuf::from(python),
            vec!["-X".into(), "utf8".into(), script.display().to_string()],
        )
    } else {
        (script.to_path_buf(), Vec::new())
    }
}

/// Keeps a console program from flashing a window when the app starts it.
pub fn hide_window(command: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    #[cfg(not(windows))]
    let _ = command;
}

/// Asks `pid` to stop. On Windows a console program cannot be asked from outside its console,
/// so this ends its whole tree at once.
pub fn terminate(pid: u32) {
    #[cfg(unix)]
    if let Ok(pid) = i32::try_from(pid) {
        // SAFETY: plain signal delivery to a process this app started.
        unsafe { libc::kill(pid, libc::SIGTERM) };
    }
    #[cfg(windows)]
    kill_tree(pid);
}

/// Ends `pid` and everything it started.
pub fn kill_tree(pid: u32) {
    #[cfg(unix)]
    if let Ok(pid) = i32::try_from(pid) {
        // SAFETY: the session leader this app started; its group holds agy and its helpers.
        unsafe { libc::killpg(pid, libc::SIGKILL) };
    }
    #[cfg(windows)]
    {
        let mut command = Command::new("taskkill");
        command.args(["/PID", &pid.to_string(), "/T", "/F"]);
        hide_window(&mut command);
        let _ = command
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .status();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_core_is_found_inside_the_bundle() {
        let exe = Path::new(if cfg!(windows) {
            r"C:\Program Files\Agy\agy-manager.exe"
        } else {
            "/Applications/Agy.app/Contents/MacOS/agy-manager"
        });
        let core = bundled_core(exe).unwrap();
        assert!(core.ends_with("core/bin/agy-core"));
    }

    #[test]
    fn the_core_runs_through_python_on_windows_only() {
        let (program, leading) = core_program(Path::new("x/agy-core"));
        if cfg!(windows) {
            assert_eq!(leading.last().map(String::as_str), Some("x/agy-core"));
            assert_ne!(program, PathBuf::from("x/agy-core"));
        } else {
            assert_eq!((program, leading), (PathBuf::from("x/agy-core"), Vec::new()));
        }
    }
}
