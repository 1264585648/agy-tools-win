//! The macOS menu bar tray icon and dynamic account summary menu.

// [INPUT]
// - serde::Deserialize
// [OUTPUT]
// - TraySummary: 前端传入的托盘摘要结构
// - build: 初始化系统托盘图标与默认菜单
// - update: 用最新账号摘要刷新托盘菜单
// [POS] 状态栏托盘。在 macOS 菜单栏展示图标，点击即可查看当前槽位与各账号额度摘要，并可快捷刷新或唤起主窗口。

use serde::Deserialize;
use tauri::image::Image;
use tauri::menu::{Menu, MenuBuilder, MenuItem};
use tauri::tray::{TrayIcon, TrayIconBuilder};
use tauri::{AppHandle, Emitter, Manager, Runtime};

const TRAY_ID: &str = "main";
const TRAY_ICON_BYTES: &[u8] = include_bytes!("../icons/tray.png");

#[derive(Debug, Clone, Deserialize)]
pub struct TraySummary {
    pub slot_label: String,
    pub lines: Vec<String>,
    pub update_label: Option<String>,
}

fn show_main_window<R: Runtime>(app: &AppHandle<R>) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn build_menu<R: Runtime>(app: &AppHandle<R>, summary: Option<&TraySummary>) -> tauri::Result<Menu<R>> {
    let mut builder = MenuBuilder::new(app);
    if let Some(summary) = summary {
        let slot = MenuItem::with_id(app, "tray-slot", &summary.slot_label, false, None::<&str>)?;
        builder = builder.item(&slot).separator();
        if summary.lines.is_empty() {
            let empty = MenuItem::with_id(app, "tray-empty", "暂无已添加账号", false, None::<&str>)?;
            builder = builder.item(&empty);
        } else {
            for (index, line) in summary.lines.iter().enumerate() {
                let item = MenuItem::with_id(
                    app,
                    format!("tray-account-{index}"),
                    line,
                    false,
                    None::<&str>,
                )?;
                builder = builder.item(&item);
            }
        }
    } else {
        let loading = MenuItem::with_id(app, "tray-loading", "正在读取账号信息…", false, None::<&str>)?;
        builder = builder.item(&loading);
    }

    let refresh = MenuItem::with_id(app, "tray-refresh", "刷新额度", true, None::<&str>)?;
    let accounts = MenuItem::with_id(app, "tray-accounts", "账号管理…", true, None::<&str>)?;
    let show = MenuItem::with_id(app, "tray-show", "打开主窗口", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "tray-quit", "退出 Agy 管家", true, None::<&str>)?;

    builder = builder.separator();
    if let Some(label) = summary.and_then(|s| s.update_label.as_deref()) {
        let update_item = MenuItem::with_id(app, "tray-update", label, true, None::<&str>)?;
        builder = builder.item(&update_item);
    }

    builder
        .item(&refresh)
        .item(&accounts)
        .item(&show)
        .separator()
        .item(&quit)
        .build()
}

pub fn build<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<TrayIcon<R>> {
    let icon = Image::from_bytes(TRAY_ICON_BYTES)?;
    let menu = build_menu(app, None)?;
    TrayIconBuilder::with_id(TRAY_ID)
        .icon(icon)
        .icon_as_template(true)
        .tooltip("Agy 管家")
        .menu(&menu)
        .show_menu_on_left_click(true)
        .on_menu_event(|app, event| match event.id().as_ref() {
            "tray-refresh" => {
                let _ = app.emit("menu", "refresh-quota");
            }
            "tray-update" => {
                let _ = app.emit("menu", "open-update");
            }
            "tray-accounts" => {
                show_main_window(app);
                let _ = app.emit("menu", "accounts");
            }
            "tray-show" => {
                show_main_window(app);
            }
            "tray-quit" => {
                show_main_window(app);
                let _ = app.emit("menu", "quit");
            }
            _ => {}
        })
        .build(app)
}

pub fn update<R: Runtime>(app: &AppHandle<R>, summary: &TraySummary) -> tauri::Result<()> {
    let Some(tray) = app.tray_by_id(TRAY_ID) else {
        return Ok(());
    };
    let menu = build_menu(app, Some(summary))?;
    tray.set_menu(Some(menu))
}
