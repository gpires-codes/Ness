use tauri::{
    AppHandle, Manager, PhysicalPosition, PhysicalSize, WebviewWindow,
    window::{Effect, EffectsBuilder},
};

pub const LABEL: &str = "island";
const TOP_MARGIN: f64 = 8.0;

#[cfg(windows)]
pub fn create(app: &tauri::App) -> tauri::Result<()> {
    use tauri::{WebviewUrl, WebviewWindowBuilder};

    let window = WebviewWindowBuilder::new(app, LABEL, WebviewUrl::App("island.html".into()))
        .title("Ness")
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .resizable(false)
        .maximizable(false)
        .minimizable(false)
        .always_on_top(true)
        .skip_taskbar(true)
        // Created visible because `show()` would take the focus.
        .focused(false)
        .inner_size(160.0, 32.0)
        .build()?;
    layout(&window, 160.0, 32.0)
}

/// Resizes the island, keeping it centered at the top of the primary monitor.
#[tauri::command]
pub fn layout_island(app: AppHandle, width: f64, height: f64, glass: bool) -> tauri::Result<()> {
    let Some(window) = app.get_webview_window(LABEL) else {
        return Ok(());
    };
    layout(&window, width, height)?;

    window.set_effects(glass.then(|| EffectsBuilder::new().effect(Effect::Acrylic).build()))?;
    #[cfg(windows)]
    {
        round_corners(&window, glass)?;
        keep_blur_active(&window.as_ref().window())?;
    }
    Ok(())
}

fn layout(window: &WebviewWindow, width: f64, height: f64) -> tauri::Result<()> {
    let Some(monitor) = window.primary_monitor()? else {
        return Ok(());
    };
    let scale = monitor.scale_factor();
    let area = monitor.work_area();
    let size = PhysicalSize::new(
        (width * scale).round() as u32,
        (height * scale).round() as u32,
    );
    let x = area.position.x + (area.size.width as i32 - size.width as i32) / 2;
    let y = area.position.y + (TOP_MARGIN * scale).round() as i32;
    window.set_size(size)?;
    window.set_position(PhysicalPosition::new(x, y))
}

/// The system blur fills the whole window and ignores window regions, so only
/// the corners drawn by Windows 11 itself (8px) can shape it.
#[cfg(windows)]
fn round_corners(window: &WebviewWindow, round: bool) -> tauri::Result<()> {
    use windows::Win32::Graphics::Dwm::{
        DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND, DWMWCP_ROUND, DwmSetWindowAttribute,
    };

    let preference = if round {
        DWMWCP_ROUND
    } else {
        DWMWCP_DONOTROUND
    };
    // SAFETY: the window is alive and the pointer and size describe `preference`.
    let result = unsafe {
        DwmSetWindowAttribute(
            window.hwnd()?,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            (&raw const preference).cast(),
            size_of_val(&preference) as u32,
        )
    };
    // Windows 10 does not know this attribute; square corners are fine there.
    if let Err(error) = result {
        eprintln!("Could not round the island corners: {error}");
    }
    Ok(())
}

/// Windows replaces the blur with a solid color on inactive windows, and the
/// island is almost always inactive. Drawing it as active keeps the blur
/// without taking the focus.
#[cfg(windows)]
pub fn keep_blur_active(window: &tauri::Window) -> tauri::Result<()> {
    use windows::Win32::{
        Foundation::{LPARAM, WPARAM},
        UI::WindowsAndMessaging::{PostMessageW, WM_NCACTIVATE},
    };

    // SAFETY: the message carries no pointers.
    let result = unsafe { PostMessageW(Some(window.hwnd()?), WM_NCACTIVATE, WPARAM(1), LPARAM(0)) };
    if let Err(error) = result {
        eprintln!("Could not keep the island blur active: {error}");
    }
    Ok(())
}
