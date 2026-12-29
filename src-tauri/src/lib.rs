#[cfg(windows)]
mod alert;
mod api_process;
mod auth;
#[cfg(windows)]
mod island;

use std::io;

use tauri::{Manager, RunEvent, WindowEvent};

// Learn more about Tauri commands at https://tauri.app/develop/calling-rust/
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let mut builder = tauri::Builder::default();

    // Must be the first plugin. Not in development, so that it can run next to
    // the installed app.
    #[cfg(all(desktop, not(debug_assertions)))]
    {
        builder = builder.plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }));
    }

    builder = builder
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_store::Builder::new().build());

    #[cfg(desktop)]
    {
        builder = builder.plugin(tauri_plugin_autostart::Builder::new().build());
    }

    let app = builder
        .invoke_handler(tauri::generate_handler![
            auth::get_api_token,
            api_process::get_api_url,
            #[cfg(windows)]
            alert::play_sound,
            #[cfg(windows)]
            alert::preview_sound,
            #[cfg(windows)]
            alert::stop_sound,
            #[cfg(windows)]
            alert::is_sound_playing,
            #[cfg(windows)]
            island::set_island_expanded,
            #[cfg(windows)]
            island::set_island_appearance,
            #[cfg(windows)]
            island::is_island_open
        ])
        // The island must not keep the app alive after the main window is gone.
        .on_window_event(|window, event| {
            if window.label() == "main" && matches!(event, WindowEvent::Destroyed) {
                window.app_handle().exit(0);
            }
        })
        .setup(|app| {
            let auth_state = auth::AuthState::generate()?;
            if !app.manage(auth_state) || !app.manage(api_process::ApiProcess::default()) {
                return Err(
                    io::Error::other("Ness application state was already registered").into(),
                );
            }
            api_process::start(app.handle().clone());

            #[cfg(windows)]
            app.manage(alert::CurrentSound::default());
            #[cfg(windows)]
            island::create(app)?;

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while running tauri application");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            api_process::stop(&app_handle.state::<api_process::ApiProcess>());
        }
    });
}
