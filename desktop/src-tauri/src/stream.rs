//! Core commands that report progress while they run (refreshing quota, adding an account).
//!
//! Each prints one JSON object per line; every line is forwarded to the window as an event.
//! After the process has ended the window gets one last `{"event": "exit", "code": ...}`.

// [INPUT]
// - core::command (POS: Python 核心调用)
// [OUTPUT]
// - Streams: 启动、向进程发送输入、退出时收尾
// - Kind / Started: 任务种类与启动结果
// [POS] 流式核心命令。运行边执行边逐行汇报进度的核心命令（刷新额度、添加账号），每行 JSON
//       转发给窗口，进程结束后再发一条 exit 事件；添加账号还能接收窗口的输入。

use crate::core;
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdout, Stdio};
use std::sync::{Mutex, MutexGuard};
use std::thread;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, Manager};

const SHUTDOWN_GRACE: Duration = Duration::from_secs(5);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    Refresh,
    AddAccount,
}

impl Kind {
    fn event(self) -> &'static str {
        match self {
            Kind::Refresh => "refresh",
            Kind::AddAccount => "add-account",
        }
    }

    /// Whether the window sends commands to the process.
    fn interactive(self) -> bool {
        self == Kind::AddAccount
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Started {
    Launched,
    AlreadyRunning,
}

struct Running {
    pid: u32,
    stdin: Option<std::process::ChildStdin>,
}

type Slot = Mutex<Option<Running>>;

/// At most one process per kind at a time.
#[derive(Default)]
pub struct Streams {
    refresh: Slot,
    add_account: Slot,
}

fn lock(slot: &Slot) -> MutexGuard<'_, Option<Running>> {
    slot.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

impl Streams {
    fn slot(&self, kind: Kind) -> &Slot {
        match kind {
            Kind::Refresh => &self.refresh,
            Kind::AddAccount => &self.add_account,
        }
    }

    pub fn start(&self, app: &AppHandle, kind: Kind, args: &[&str]) -> Result<Started, String> {
        let mut slot = lock(self.slot(kind));
        if slot.is_some() {
            return Ok(Started::AlreadyRunning);
        }
        let mut command = core::command(args)?;
        command
            .stdin(if kind.interactive() {
                Stdio::piped()
            } else {
                Stdio::null()
            })
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        let mut child = command.spawn().map_err(|error| {
            eprintln!("agy-core {args:?}: {error}");
            "无法启动 Agy 核心组件，请重新打开应用后再试".to_string()
        })?;
        let stdout = child.stdout.take().expect("stdout is piped");
        *slot = Some(Running {
            pid: child.id(),
            stdin: child.stdin.take(),
        });
        drop(slot);

        let app = app.clone();
        thread::spawn(move || {
            let emit_app = app.clone();
            relay(
                child,
                stdout,
                move |event| {
                    let _ = emit_app.emit(kind.event(), event);
                },
                || *lock(app.state::<Streams>().slot(kind)) = None,
            );
        });
        Ok(Started::Launched)
    }

    /// Sends one command line to the running process; false when there is none to receive it.
    pub fn send(&self, kind: Kind, message: &Value) -> bool {
        let mut slot = lock(self.slot(kind));
        let Some(stdin) = slot.as_mut().and_then(|running| running.stdin.as_mut()) else {
            return false;
        };
        writeln!(stdin, "{message}")
            .and_then(|()| stdin.flush())
            .is_ok()
    }

    fn is_running(&self) -> bool {
        [Kind::Refresh, Kind::AddAccount]
            .into_iter()
            .any(|kind| lock(self.slot(kind)).is_some())
    }

    /// Asks the processes to stop (an account being added then puts the previous login back)
    /// and waits briefly for them to be gone.
    pub fn shutdown(&self) {
        for kind in [Kind::Refresh, Kind::AddAccount] {
            if let Some(running) = lock(self.slot(kind)).as_ref() {
                terminate(running.pid);
            }
        }
        let deadline = Instant::now() + SHUTDOWN_GRACE;
        while self.is_running() && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(25));
        }
    }
}

fn terminate(pid: u32) {
    if let Ok(pid) = i32::try_from(pid) {
        // SAFETY: plain signal delivery to a process this app started.
        unsafe { libc::kill(pid, libc::SIGTERM) };
    }
}

/// Forwards the JSON lines, then reports the end. `finished` runs before the final event so
/// that a listener may start the next process as soon as it hears about the exit.
fn relay(
    mut child: Child,
    stdout: ChildStdout,
    mut emit: impl FnMut(Value),
    finished: impl FnOnce(),
) {
    for line in BufReader::new(stdout).lines().map_while(Result::ok) {
        if let Ok(event) = serde_json::from_str::<Value>(&line) {
            emit(event);
        }
    }
    let code = child.wait().ok().and_then(|status| status.code());
    finished();
    emit(json!({ "event": "exit", "code": code }));
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    use std::process::Command;

    fn spawn(script: &str) -> (Child, ChildStdout) {
        let mut child = Command::new("/bin/sh")
            .args(["-c", script])
            .stdout(Stdio::piped())
            .spawn()
            .expect("spawns");
        let stdout = child.stdout.take().expect("piped");
        (child, stdout)
    }

    #[test]
    fn forwards_json_lines_then_reports_the_exit() {
        let (child, stdout) =
            spawn(r#"echo '{"event":"a"}'; echo noise; echo '{"event":"b"}'; exit 4"#);
        let log = RefCell::new(Vec::<String>::new());
        relay(
            child,
            stdout,
            |event| log.borrow_mut().push(event.to_string()),
            || log.borrow_mut().push("slot cleared".into()),
        );
        assert_eq!(
            log.into_inner(),
            vec![
                r#"{"event":"a"}"#,
                r#"{"event":"b"}"#,
                "slot cleared",
                r#"{"code":4,"event":"exit"}"#,
            ]
        );
    }

    #[test]
    fn a_process_killed_by_a_signal_has_no_exit_code() {
        let (child, stdout) = spawn("kill -9 $$");
        let events = RefCell::new(Vec::<Value>::new());
        relay(
            child,
            stdout,
            |event| events.borrow_mut().push(event),
            || {},
        );
        assert_eq!(
            events.into_inner(),
            vec![json!({"event": "exit", "code": null})]
        );
    }

    #[test]
    fn sending_without_a_running_process_reports_failure() {
        assert!(!Streams::default().send(Kind::AddAccount, &json!({"cmd": "cancel"})));
    }

    #[test]
    fn commands_reach_the_process_standard_input() {
        let streams = Streams::default();
        let mut child = Command::new("/bin/cat")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .expect("spawns");
        let stdout = child.stdout.take().expect("piped");
        *lock(&streams.add_account) = Some(Running {
            pid: child.id(),
            stdin: child.stdin.take(),
        });

        assert!(streams.send(Kind::AddAccount, &json!({"cmd": "code", "value": "4/0A"})));
        // Closing the pipe lets `cat` finish; its echo is the line that was sent.
        lock(&streams.add_account).take();
        let events = RefCell::new(Vec::<Value>::new());
        relay(
            child,
            stdout,
            |event| events.borrow_mut().push(event),
            || {},
        );
        assert_eq!(events.borrow()[0], json!({"cmd": "code", "value": "4/0A"}));
    }
}
