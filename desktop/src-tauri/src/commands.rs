//! What the window can ask the backend to do.
//!
//! Anything that can wait on a process or on the login shell runs off the main thread.
//! Failures are plain sentences for the user.

// [INPUT]
// - core::run_json (POS: Python 核心调用)
// - stream::Kind, Started, Streams (POS: 流式核心命令)
// - updater::UpdateInfo, Updater (POS: 应用内更新器)
// [OUTPUT]
// - health / accounts / remove_accounts / set_account_meta / open_client / discover_accounts /
//   import_accounts: 转交核心的短命令
// - account_tokens / export_tokens / import_tokens: 查看、导出与导入刷新令牌（RT）
// - start_refresh / start_add_account / submit_auth_code / cancel_add_account: 流式任务
// - check_update / prepare_update / apply_update: 检查、下载并应用版本更新
// - quit_app / update_tray / show_main: 退出应用与托盘
// [POS] 窗口命令。窗口能让后端做的事：短命令转交核心，流式任务交给流式管理器；
//       任何会等待进程或登录 shell 的工作都不占主线程，失败以用户能读懂的句子返回。

use crate::core;
use crate::stream::{Kind, Started, Streams};
use crate::updater::{self, UpdateInfo, Updater};
use serde_json::{json, Value};
use std::time::Duration;
use tauri::{AppHandle, Manager, State};

async fn blocking<T, F>(job: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce() -> Result<T, String> + Send + 'static,
{
    tauri::async_runtime::spawn_blocking(job)
        .await
        .map_err(|_| "应用内部出错，请重新打开后再试".to_string())?
}

#[tauri::command]
pub async fn health() -> Result<Value, String> {
    blocking(|| core::run_json(&["health"])).await
}

#[tauri::command]
pub async fn accounts() -> Result<Value, String> {
    blocking(|| core::run_json(&["accounts"])).await
}

#[tauri::command]
pub async fn remove_accounts(emails: Vec<String>) -> Result<Value, String> {
    let args = with_emails(vec!["remove".into()], emails);
    if args.len() == 1 {
        return Err("请先选择要移除的账号".to_string());
    }
    blocking(move || run_args(&args, None, core::SHORT_COMMAND_TIMEOUT)).await
}

/// Saves an account's tags, note, and optional Policy country; sent as JSON over stdin.
#[tauri::command]
pub async fn set_account_meta(
    email: String,
    tags: Vec<String>,
    note: String,
    country: Option<String>,
) -> Result<Value, String> {
    let body = json!({
        "email": email,
        "tags": tags,
        "note": note,
        "country": country.unwrap_or_default(),
    })
    .to_string();
    blocking(move || {
        run_args(
            &["set-meta".to_string()],
            Some(body.as_bytes()),
            core::SHORT_COMMAND_TIMEOUT,
        )
    })
    .await
}

/// Open or switch Antigravity desktop (`classic`), Antigravity IDE (`ide`), or IDE plugin (`acp`).
#[tauri::command]
/// `launch: false` switches a client that is not running without starting it.
pub async fn open_client(
    target: String,
    email: Option<String>,
    launch: Option<bool>,
) -> Result<Value, String> {
    if !matches!(target.as_str(), "classic" | "ide" | "acp") {
        return Err(format!("不支持的客户端类型：{target}"));
    }
    blocking(move || {
        let mut args = vec!["launch".to_string(), "--target".to_string(), target];
        if let Some(email) = email
            .map(|e| e.trim().to_string())
            .filter(|e| !e.is_empty())
        {
            // `--account=` form: whatever the e-mail looks like, it is never read as an option.
            args.push(format!("--account={email}"));
        }
        if launch == Some(false) {
            args.push("--no-start".to_string());
        }
        run_args(&args, None, core::SHORT_COMMAND_TIMEOUT)
    })
    .await
}

#[tauri::command]
pub async fn discover_accounts() -> Result<Value, String> {
    blocking(|| core::run_json(&["discover"])).await
}

/// `None` imports every new account the core finds.
#[tauri::command]
pub async fn import_accounts(emails: Option<Vec<String>>) -> Result<Value, String> {
    blocking(move || {
        let mut args = vec!["import-accounts".to_string()];
        match emails {
            None => args.push("--all".to_string()),
            Some(list) if list.is_empty() => return Ok(json!({ "imported": [] })),
            Some(list) => {
                // Whatever an e-mail looks like, it is never read as an option.
                args.push("--".to_string());
                args.extend(list);
            }
        }
        let refs: Vec<&str> = args.iter().map(String::as_str).collect();
        core::run_json(&refs)
    })
    .await
}

/// Arguments after `--`: whatever an e-mail looks like, it is never read as an option.
fn with_emails(mut args: Vec<String>, emails: Vec<String>) -> Vec<String> {
    let chosen: Vec<String> = emails
        .into_iter()
        .map(|email| email.trim().to_string())
        .filter(|email| !email.is_empty())
        .collect();
    if !chosen.is_empty() {
        args.push("--".to_string());
        args.extend(chosen);
    }
    args
}

/// Importing asks Google about every pasted token (up to 50, eight at a time).
const IMPORT_TIMEOUT: Duration = Duration::from_secs(300);

fn run_args(args: &[String], input: Option<&[u8]>, timeout: Duration) -> Result<Value, String> {
    let refs: Vec<&str> = args.iter().map(String::as_str).collect();
    core::run_json_with_input(&refs, input, timeout)
}

/// The refresh tokens of `emails` (of every account when it is empty), read on demand only.
#[tauri::command]
pub async fn account_tokens(emails: Vec<String>) -> Result<Value, String> {
    blocking(move || {
        run_args(
            &with_emails(vec!["tokens".into()], emails),
            None,
            core::SHORT_COMMAND_TIMEOUT,
        )
    })
    .await
}

/// Writes the refresh tokens of `emails` (every account when empty) to `path` as JSON.
#[tauri::command]
pub async fn export_tokens(path: String, emails: Vec<String>) -> Result<Value, String> {
    if path.trim().is_empty() {
        return Err("请选择导出文件的位置".to_string());
    }
    blocking(move || {
        let args = vec![
            "export-tokens".to_string(),
            format!("--out={}", path.trim()),
        ];
        run_args(
            &with_emails(args, emails),
            None,
            core::SHORT_COMMAND_TIMEOUT,
        )
    })
    .await
}

/// Adds accounts from pasted refresh tokens; the text goes over stdin, never the command line.
#[tauri::command]
pub async fn import_tokens(text: String) -> Result<Value, String> {
    if text.trim().is_empty() {
        return Err("请先粘贴刷新令牌".to_string());
    }
    blocking(move || {
        run_args(
            &["import-tokens".to_string()],
            Some(text.as_bytes()),
            IMPORT_TIMEOUT,
        )
    })
    .await
}

#[tauri::command]
pub async fn start_refresh(
    app: AppHandle,
    force: bool,
    email: Option<String>,
) -> Result<(), String> {
    blocking(move || {
        let mut args: Vec<String> = vec!["refresh".to_string()];
        if force {
            args.push("--force".to_string());
        }
        if let Some(target) = email
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
        {
            args.push("--email".to_string());
            args.push(target);
        }
        let arg_refs: Vec<&str> = args.iter().map(String::as_str).collect();
        app.state::<Streams>()
            .start(&app, Kind::Refresh, &arg_refs)
            .map(|_| ())
    })
    .await
}

#[tauri::command]
pub async fn start_add_account(app: AppHandle) -> Result<(), String> {
    blocking(move || {
        match app
            .state::<Streams>()
            .start(&app, Kind::AddAccount, &["add-account"])?
        {
            Started::Launched => Ok(()),
            Started::AlreadyRunning => Err("已有一个添加账号的流程正在进行".to_string()),
        }
    })
    .await
}

#[tauri::command]
pub fn submit_auth_code(streams: State<'_, Streams>, code: String) -> Result<(), String> {
    let message = json!({ "cmd": "code", "value": code });
    if streams.send(Kind::AddAccount, &message) {
        Ok(())
    } else {
        Err("添加账号的流程已经结束，请重新开始".to_string())
    }
}

#[tauri::command]
pub fn cancel_add_account(streams: State<'_, Streams>) {
    streams.send(Kind::AddAccount, &json!({ "cmd": "cancel" }));
}

#[tauri::command]
pub fn quit_app(app: AppHandle) {
    app.exit(0);
}

#[tauri::command]
pub fn update_tray(app: AppHandle, summary: crate::tray::TraySummary) -> Result<(), String> {
    crate::tray::update(&app, &summary).map_err(|err| err.to_string())
}

#[tauri::command]
pub fn show_main(app: AppHandle) {
    if let Some(tray) = app.get_webview_window(crate::tray::TRAY_WINDOW_LABEL) {
        let _ = tray.hide();
    }
    crate::tray::show_main_window(&app);
}

#[tauri::command]
pub async fn check_update() -> Result<Option<UpdateInfo>, String> {
    blocking(updater::check).await
}

#[tauri::command]
pub async fn prepare_update(app: AppHandle, info: UpdateInfo) -> Result<String, String> {
    blocking(move || app.state::<Updater>().prepare(info)).await
}

#[tauri::command]
pub fn apply_update(app: AppHandle) -> Result<(), String> {
    app.state::<Updater>().spawn_apply()?;
    app.state::<Streams>().shutdown();
    app.exit(0);
    Ok(())
}
