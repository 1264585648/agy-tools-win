// [INPUT]
// - commands (POS: 窗口命令)
// - core (POS: Python 核心调用)
// - menu::build (POS: 原生菜单栏)
// - proc (POS: 带期限的子进程)
// - stream::Streams (POS: 流式核心命令)
// - updater::Updater (POS: 应用内更新器)
// [OUTPUT]
// - run: 启动 Tauri 应用
// [POS] 应用装配。注册插件、窗口命令、菜单与托盘；
//       退出时收尾流式任务与更新器。

mod commands;
mod core;
mod menu;
mod platform;
mod proc;
mod release;
mod shell_env;
mod stream;
mod tray;
#[cfg(target_os = "macos")]
mod updater;
#[cfg(not(target_os = "macos"))]
#[path = "updater_stub.rs"]
mod updater;

use stream::Streams;
use tauri::{Emitter, Manager, RunEvent};
use updater::Updater;

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Streams::default())
        .manage(Updater::default())
        .menu(menu::build)
        .on_menu_event(|app, event| {
            let _ = app.emit("menu", event.id().as_ref());
        })
        .on_window_event(|window, event| {
            tray::handle_window_event(window, event);
        })
        .setup(|app| {
            tray::build(app.handle())?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::health,
            commands::accounts,
            commands::remove_accounts,
            commands::set_account_meta,
            commands::open_client,
            commands::discover_accounts,
            commands::import_accounts,
            commands::account_tokens,
            commands::export_tokens,
            commands::import_tokens,
            commands::start_refresh,
            commands::start_add_account,
            commands::submit_auth_code,
            commands::cancel_add_account,
            commands::check_account_country,
            commands::quit_app,
            commands::update_tray,
            commands::show_main,
            commands::check_update,
            commands::prepare_update,
            commands::apply_update,
        ])
        .build(tauri::generate_context!())
        .expect("failed to build the app")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<Streams>().shutdown();
                app.state::<Updater>().cleanup();
            }
        });
}
