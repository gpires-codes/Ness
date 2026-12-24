//! The island: a small window that floats at the top of the screen.
//!
//! The webview window never changes size, because resizing it makes the page
//! flicker. The page animates the island inside it, and a window region lets
//! clicks reach whatever is behind the unused area.
//!
//! The glass blur comes from the system and always fills a whole window, so it
//! lives in a native window (the pane) that is resized behind the webview.

use std::{
    sync::{
        Mutex,
        atomic::{AtomicU64, Ordering},
    },
    thread,
    time::{Duration, Instant},
};

use tauri::{
    AppHandle, Manager, PhysicalPosition, PhysicalSize, State, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder,
};
use windows::{
    Win32::{
        Foundation::{HWND, LPARAM, LRESULT, WPARAM},
        Graphics::{
            Dwm::{
                DWMNCRP_DISABLED, DWMNCRP_ENABLED, DWMSBT_TRANSIENTWINDOW,
                DWMWA_NCRENDERING_POLICY, DWMWA_SYSTEMBACKDROP_TYPE, DWMWA_USE_IMMERSIVE_DARK_MODE,
                DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND, DWMWINDOWATTRIBUTE, DwmFlush,
                DwmSetWindowAttribute,
            },
            Gdi::{CreateRectRgn, SetWindowRgn},
        },
        UI::Shell::{DefSubclassProc, SetWindowSubclass},
        UI::WindowsAndMessaging::{
            CreateWindowExW, DefWindowProcW, MINMAXINFO, RegisterClassW, SW_HIDE,
            SW_SHOWNOACTIVATE, SWP_ASYNCWINDOWPOS, SWP_NOACTIVATE, SWP_NOZORDER, SendMessageW,
            SetWindowPos, ShowWindow, WM_GETMINMAXINFO, WM_NCACTIVATE, WM_NCCALCSIZE, WM_NCPAINT,
            WNDCLASSW, WS_CAPTION, WS_EX_NOACTIVATE, WS_EX_NOREDIRECTIONBITMAP, WS_EX_TOOLWINDOW,
            WS_EX_TOPMOST, WS_POPUP,
        },
    },
    core::{BOOL, w},
};

const LABEL: &str = "island";

// Logical pixels. The sizes and the duration must match `src/island/island.css`.
const COLLAPSED: (f64, f64) = (160.0, 32.0);
const EXPANDED: (f64, f64) = (380.0, 150.0);
const ANIMATION: Duration = Duration::from_millis(280);
const TOP_MARGIN: f64 = 8.0;

pub struct Island {
    /// `HWND` of the pane, as an integer so it can cross threads.
    pane: isize,
    /// Size of the island right now, even in the middle of an animation.
    size: Mutex<(f64, f64)>,
    /// Incremented by each change; an older animation stops when it notices.
    animation: AtomicU64,
}

#[derive(Clone, Copy)]
struct Rect {
    x: i32,
    y: i32,
    width: i32,
    height: i32,
}

pub fn create(app: &tauri::App) -> tauri::Result<()> {
    let pane = create_pane()?;
    let window = WebviewWindowBuilder::new(app, LABEL, WebviewUrl::App("island.html".into()))
        .title("Ness")
        // An owned window always stays above its owner.
        .owner_raw(pane)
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
        .inner_size(EXPANDED.0, EXPANDED.1)
        .build()?;

    if let Some(rect) = screen_rect(&window, EXPANDED)? {
        window.set_size(PhysicalSize::new(rect.width, rect.height))?;
        window.set_position(PhysicalPosition::new(rect.x, rect.y))?;
    }
    // SAFETY: the window belongs to this thread, and the procedure is static.
    unsafe {
        report(SetWindowSubclass(window.hwnd()?, Some(hide_title_bar), 0, 0).ok());
    }
    clip(&window, COLLAPSED)?;
    app.manage(Island {
        pane: pane.0 as isize,
        size: Mutex::new(COLLAPSED),
        animation: AtomicU64::new(0),
    });
    Ok(())
}

/// Shows or hides the island, and the blur behind it.
#[tauri::command]
pub fn set_island_appearance(
    window: WebviewWindow,
    island: State<'_, Island>,
    visible: bool,
    glass: bool,
) -> tauri::Result<()> {
    let pane = HWND(island.pane as _);
    let page = window.hwnd()?;
    let size = *island
        .size
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    if let Some(rect) = screen_rect(&window, size)? {
        move_pane(pane, rect);
    }
    // SAFETY: both windows live as long as the app, and the message has no
    // pointers.
    unsafe {
        // Not `window.show()`, which would take the focus.
        let _ = ShowWindow(page, if visible { SW_SHOWNOACTIVATE } else { SW_HIDE });
        if !visible || !glass {
            let _ = ShowWindow(pane, SW_HIDE);
            return Ok(());
        }
        // The order matters. The blur only starts on an active window with a
        // system frame, and turning the frame off afterwards keeps the blur
        // but replaces the heavy shadow of active windows with a lighter one.
        set_attribute(pane, DWMWA_NCRENDERING_POLICY, DWMNCRP_ENABLED);
        let _ = ShowWindow(pane, SW_SHOWNOACTIVATE);
        // `pane_proc` answers this by drawing the pane as active.
        SendMessageW(pane, WM_NCACTIVATE, Some(WPARAM(1)), Some(LPARAM(0)));
        set_attribute(pane, DWMWA_NCRENDERING_POLICY, DWMNCRP_DISABLED);
    }
    Ok(())
}

/// Animates the pane and the clickable area along with the page.
#[tauri::command]
pub fn set_island_expanded(
    app: AppHandle,
    window: WebviewWindow,
    island: State<'_, Island>,
    expanded: bool,
) -> tauri::Result<()> {
    let target = if expanded { EXPANDED } else { COLLAPSED };
    let id = island.animation.fetch_add(1, Ordering::SeqCst) + 1;
    if expanded {
        clip(&window, EXPANDED)?;
    }

    thread::spawn(move || {
        let island = app.state::<Island>();
        if !animate(&window, &island, id, target) || expanded {
            return;
        }
        let window_to_clip = window.clone();
        let clip_result = window.run_on_main_thread(move || {
            let island = app.state::<Island>();
            if island.animation.load(Ordering::SeqCst) == id {
                report(clip(&window_to_clip, COLLAPSED));
            }
        });
        report(clip_result);
    });
    Ok(())
}

/// Returns `false` when a newer animation took over.
fn animate(window: &WebviewWindow, island: &Island, id: u64, target: (f64, f64)) -> bool {
    let from = *island
        .size
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    let started = Instant::now();
    loop {
        if island.animation.load(Ordering::SeqCst) != id {
            return false;
        }
        let progress = (started.elapsed().as_secs_f64() / ANIMATION.as_secs_f64()).min(1.0);
        let eased = 1.0 - (1.0 - progress).powi(5);
        let size = (
            from.0 + (target.0 - from.0) * eased,
            from.1 + (target.1 - from.1) * eased,
        );
        *island
            .size
            .lock()
            .unwrap_or_else(|error| error.into_inner()) = size;
        match screen_rect(window, size) {
            Ok(Some(rect)) => move_pane(HWND(island.pane as _), rect),
            Ok(None) => {}
            Err(error) => eprintln!("Island window error: {error}"),
        }
        if progress >= 1.0 {
            return true;
        }
        // Waits for the next frame of the desktop.
        // SAFETY: takes no arguments and only blocks this thread.
        if unsafe { DwmFlush() }.is_err() {
            thread::sleep(Duration::from_millis(16));
        }
    }
}

/// Physical position of an island of this size, centered on the primary monitor.
fn screen_rect(window: &WebviewWindow, size: (f64, f64)) -> tauri::Result<Option<Rect>> {
    let Some(monitor) = window.primary_monitor()? else {
        return Ok(None);
    };
    let scale = monitor.scale_factor();
    let area = monitor.work_area();
    let width = (size.0 * scale).round() as i32;
    Ok(Some(Rect {
        x: area.position.x + (area.size.width as i32 - width) / 2,
        y: area.position.y + (TOP_MARGIN * scale).round() as i32,
        width,
        height: (size.1 * scale).round() as i32,
    }))
}

/// Limits the window to an island of this size, so clicks outside pass through.
fn clip(window: &WebviewWindow, size: (f64, f64)) -> tauri::Result<()> {
    let scale = window.scale_factor()?;
    let full_width = window.inner_size()?.width as i32;
    let width = (size.0 * scale).round() as i32;
    let height = (size.1 * scale).round() as i32;
    let x = (full_width - width) / 2;
    // SAFETY: the window is alive, and the system takes ownership of the region.
    unsafe {
        let region = CreateRectRgn(x, 0, x + width, height);
        SetWindowRgn(window.hwnd()?, Some(region), true);
    }
    Ok(())
}

/// Once a window has a region, Windows paints an old-style title bar over it on
/// every focus change, even on undecorated windows. This skips that painting.
unsafe extern "system" fn hide_title_bar(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
    _id: usize,
    _data: usize,
) -> LRESULT {
    match message {
        WM_NCPAINT => LRESULT(0),
        // An `lparam` of -1 tells the system not to repaint the title bar.
        // SAFETY: forwards the arguments received from the system.
        WM_NCACTIVATE => unsafe { DefSubclassProc(window, message, wparam, LPARAM(-1)) },
        // SAFETY: same as above.
        _ => unsafe { DefSubclassProc(window, message, wparam, lparam) },
    }
}

fn create_pane() -> tauri::Result<HWND> {
    let class = WNDCLASSW {
        lpfnWndProc: Some(pane_proc),
        lpszClassName: w!("NessIslandPane"),
        ..Default::default()
    };
    // The blur only stays active on windows with a standard frame, so the pane
    // has one and `pane_proc` hides it.
    // SAFETY: the class is registered once, and the window is created on the
    // main thread, which runs the event loop.
    let pane = unsafe {
        RegisterClassW(&class);
        CreateWindowExW(
            WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOREDIRECTIONBITMAP,
            class.lpszClassName,
            w!("Ness"),
            WS_POPUP | WS_CAPTION,
            0,
            0,
            0,
            0,
            None,
            None,
            None,
            None,
        )
    }
    .map_err(|error| tauri::Error::Anyhow(error.into()))?;

    set_attribute(pane, DWMWA_USE_IMMERSIVE_DARK_MODE, BOOL::from(true));
    set_attribute(pane, DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_TRANSIENTWINDOW);
    set_attribute(pane, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND);
    Ok(pane)
}

unsafe extern "system" fn pane_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match message {
        // No title bar or borders: the content takes the whole window.
        WM_NCCALCSIZE => LRESULT(0),
        // Windows would not let a framed window be as small as the island.
        WM_GETMINMAXINFO => {
            // SAFETY: for this message `lparam` points to a `MINMAXINFO`.
            unsafe { (*(lparam.0 as *mut MINMAXINFO)).ptMinTrackSize = Default::default() };
            LRESULT(0)
        }
        // Inactive windows get a solid color instead of the blur. The pane is
        // never active, so it is always drawn as if it were.
        // SAFETY: forwards the arguments received from the system.
        WM_NCACTIVATE => unsafe { DefWindowProcW(window, message, WPARAM(1), lparam) },
        // SAFETY: same as above.
        _ => unsafe { DefWindowProcW(window, message, wparam, lparam) },
    }
}

/// Windows 10 does not know some of these attributes; it only loses the blur.
fn set_attribute<T>(window: HWND, attribute: DWMWINDOWATTRIBUTE, value: T) {
    // SAFETY: the pointer and the size describe `value`, which outlives the call.
    report(unsafe {
        DwmSetWindowAttribute(
            window,
            attribute,
            (&raw const value).cast(),
            size_of::<T>() as u32,
        )
    });
}

fn move_pane(pane: HWND, rect: Rect) {
    // SAFETY: the pane lives as long as the app.
    report(unsafe {
        SetWindowPos(
            pane,
            None,
            rect.x,
            rect.y,
            rect.width,
            rect.height,
            SWP_NOACTIVATE | SWP_NOZORDER | SWP_ASYNCWINDOWPOS,
        )
    });
}

/// Failures here only affect the looks, so they never stop the app.
fn report<E: std::fmt::Display>(result: Result<(), E>) {
    if let Err(error) = result {
        eprintln!("Island window error: {error}");
    }
}
