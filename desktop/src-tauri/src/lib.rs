mod commands;
mod core;
mod menu;
mod proc;
mod pty;
mod sessions;
mod shell_env;
mod status;
mod stream;

use sessions::Sessions;
use stream::Streams;
use tauri::{Emitter, Manager, RunEvent, WindowEvent};

/// Asks the window to confirm before sessions that are still running are ended.
fn ask_before_closing(app: &tauri::AppHandle) {
    let _ = app.emit("close-requested", ());
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Sessions::default())
        .manage(Streams::default())
        .menu(menu::build)
        .on_menu_event(|app, event| {
            let _ = app.emit("menu", event.id().as_ref());
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let app = window.app_handle();
                if app.state::<Sessions>().running() > 0 {
                    api.prevent_close();
                    ask_before_closing(app);
                }
            }
        })
        .setup(|_| {
            // Resolving the login-shell environment takes a moment; do it before it is needed.
            std::thread::spawn(|| {
                status::remove_stale(&status::directory(&shell_env::home()));
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::health,
            commands::install_hook,
            commands::accounts,
            commands::models,
            commands::set_rotation,
            commands::remove_account,
            commands::default_directory,
            commands::start_refresh,
            commands::start_add_account,
            commands::submit_auth_code,
            commands::cancel_add_account,
            commands::create_session,
            commands::write_session,
            commands::resize_session,
            commands::close_session,
            commands::running_sessions,
            commands::quit_app,
        ])
        .build(tauri::generate_context!())
        .expect("failed to build the app")
        .run(|app, event| match event {
            // Quitting from the Dock or the menu: no window is closing, so ask here.
            RunEvent::ExitRequested {
                api, code: None, ..
            } => {
                if app.state::<Sessions>().running() > 0 {
                    api.prevent_exit();
                    ask_before_closing(app);
                }
            }
            RunEvent::Exit => {
                app.state::<Sessions>().shutdown();
                app.state::<Streams>().shutdown();
            }
            _ => {}
        });
}
