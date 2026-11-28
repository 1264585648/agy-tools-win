//! The native menu bar. Items the window reacts to are announced as `menu` events.

// [INPUT] 无项目内依赖
// [OUTPUT]
// - build: 构建菜单栏（含原生「关于 Agy 管家」元数据）
// [POS] 原生菜单栏。构建应用、会话、编辑、视图、窗口菜单；窗口关心的菜单项由 lib.rs 以 menu
//       事件转发。

use tauri::image::Image;
use tauri::menu::{AboutMetadata, AboutMetadataBuilder, Menu, MenuItem, Submenu, SubmenuBuilder};
use tauri::{AppHandle, Runtime};

const APP_NAME: &str = "Agy 管家";
const AUTHOR: &str = "Lyleway";
const REPOSITORY_URL: &str = "https://github.com/lyleway/agy-tools";

fn about_metadata_with_icon(icon: Option<Image<'_>>) -> AboutMetadata<'_> {
    let credits = format!(
        "开源的 Antigravity CLI (agy) 多账号桌面管家\n\n\
         作者：{AUTHOR}\n\
         协议：MIT License\n\
         源码：{REPOSITORY_URL}"
    );
    AboutMetadataBuilder::new()
        .name(Some(APP_NAME))
        .version(Some(env!("CARGO_PKG_VERSION")))
        .copyright(Some(format!("Copyright © 2026 {AUTHOR}")))
        .credits(Some(credits))
        .icon(icon)
        .build()
}

fn item<R: Runtime>(
    app: &AppHandle<R>,
    id: &str,
    text: &str,
    accelerator: &str,
) -> tauri::Result<MenuItem<R>> {
    let accelerator = platform_accelerator(accelerator);
    MenuItem::with_id(app, id, text, true, Some(accelerator.as_str()))
}

/// Outside macOS, plain Ctrl combinations belong to the program in the terminal (Ctrl+W,
/// Ctrl+R …), so the app's own shortcuts add Shift, as Windows Terminal does.
fn platform_accelerator(accelerator: &str) -> String {
    if cfg!(target_os = "macos") {
        return accelerator.to_string();
    }
    match accelerator.strip_prefix("CmdOrCtrl+") {
        Some(rest) if !rest.contains("Shift") => format!("Ctrl+Shift+{rest}"),
        _ => accelerator.to_string(),
    }
}

fn app_menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Submenu<R>> {
    let about = about_metadata_with_icon(app.default_window_icon().cloned());
    SubmenuBuilder::new(app, APP_NAME)
        .about_with_text("关于 Agy 管家", Some(about))
        .separator()
        .item(&item(app, "accounts", "账号管理…", "CmdOrCtrl+,")?)
        .separator()
        .hide_with_text("隐藏 Agy 管家")
        .hide_others_with_text("隐藏其他")
        .show_all_with_text("全部显示")
        .separator()
        .item(&item(app, "quit", "退出 Agy 管家", "CmdOrCtrl+Q")?)
        .build()
}

fn session_menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Submenu<R>> {
    SubmenuBuilder::new(app, "会话")
        .item(&item(app, "new-session", "新建会话…", "CmdOrCtrl+N")?)
        .item(&item(app, "close-session", "关闭会话", "CmdOrCtrl+W")?)
        .separator()
        .item(&item(
            app,
            "previous-session",
            "上一个会话",
            "CmdOrCtrl+Alt+Left",
        )?)
        .item(&item(
            app,
            "next-session",
            "下一个会话",
            "CmdOrCtrl+Alt+Right",
        )?)
        .build()
}

fn edit_menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Submenu<R>> {
    SubmenuBuilder::new(app, "编辑")
        .undo_with_text("撤销")
        .redo_with_text("重做")
        .separator()
        .cut_with_text("剪切")
        .copy_with_text("拷贝")
        .paste_with_text("粘贴")
        .select_all_with_text("全选")
        .build()
}

fn view_menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Submenu<R>> {
    SubmenuBuilder::new(app, "显示")
        .item(&item(app, "refresh-quota", "刷新额度", "CmdOrCtrl+R")?)
        .separator()
        .fullscreen_with_text("进入全屏")
        .build()
}

fn window_menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Submenu<R>> {
    SubmenuBuilder::new(app, "窗口")
        .minimize_with_text("最小化")
        .maximize_with_text("缩放")
        .build()
}

pub fn build<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Menu<R>> {
    Menu::with_items(
        app,
        &[
            &app_menu(app)?,
            &session_menu(app)?,
            &edit_menu(app)?,
            &view_menu(app)?,
            &window_menu(app)?,
        ],
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn about_metadata_includes_identity_version_and_license() {
        let meta = about_metadata_with_icon(None);
        assert_eq!(meta.name.as_deref(), Some("Agy 管家"));
        assert_eq!(meta.version.as_deref(), Some(env!("CARGO_PKG_VERSION")));
        assert_eq!(meta.copyright.as_deref(), Some("Copyright © 2026 Lyleway"));
        let credits = meta.credits.as_deref().unwrap_or_default();
        assert!(credits.contains("Lyleway"));
        assert!(credits.contains("MIT License"));
        assert!(credits.contains("https://github.com/lyleway/agy-tools"));
    }
}
