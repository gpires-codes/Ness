//! The island: a small window that floats at the top of the screen.
//!
//! The webview window never changes size, because resizing it makes the page
//! flicker. The page animates the island inside it, and a window region lets
//! clicks reach whatever is behind the unused area.
//!
//! The glass blur comes from the system and always fills a whole window, so it
//! lives in a native window (the pane) that is resized behind the webview.
//!
//! A periodic check hides the island behind fullscreen apps and moves it when
//! the monitors change.

use std::{
    sync::{
        Mutex, MutexGuard,
        atomic::{AtomicU64, Ordering},
    },
    thread,
    time::{Duration, Instant},
};

use tauri::{
    AppHandle, Emitter, Manager, PhysicalRect, State, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder,
};
use windows::{
    Win32::{
        Foundation::{HWND, LPARAM, LRESULT, POINT, RECT, WPARAM},
        Graphics::{
            Dwm::{
                DWMNCRP_DISABLED, DWMNCRP_ENABLED, DWMSBT_TRANSIENTWINDOW, DWMWA_CLOAKED,
                DWMWA_NCRENDERING_POLICY, DWMWA_SYSTEMBACKDROP_TYPE, DWMWA_USE_IMMERSIVE_DARK_MODE,
                DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND, DWMWINDOWATTRIBUTE, DwmFlush,
                DwmGetWindowAttribute, DwmSetWindowAttribute,
            },
            Gdi::{
                CreateRectRgn, GetMonitorInfoW, HMONITOR, MONITOR_DEFAULTTONULL,
                MONITOR_DEFAULTTOPRIMARY, MONITORINFO, MonitorFromPoint, MonitorFromWindow,
                SetWindowRgn,
            },
        },
        UI::Shell::{DefSubclassProc, SetWindowSubclass},
        UI::WindowsAndMessaging::{
            CreateWindowExW, DefWindowProcW, EnumWindows, GWL_EXSTYLE, GWL_STYLE, GetWindowLongW,
            GetWindowRect, IsIconic, IsWindowVisible, IsZoomed, MINMAXINFO, RegisterClassW,
            SW_HIDE, SW_SHOWNOACTIVATE, SWP_ASYNCWINDOWPOS, SWP_NOACTIVATE, SWP_NOZORDER,
            SendMessageW, SetWindowPos, ShowWindow, WINDOW_EX_STYLE, WINDOW_STYLE,
            WM_GETMINMAXINFO, WM_NCACTIVATE, WM_NCCALCSIZE, WM_NCPAINT, WNDCLASSW, WS_CAPTION,
            WS_EX_NOACTIVATE, WS_EX_NOREDIRECTIONBITMAP, WS_EX_TOOLWINDOW, WS_EX_TOPMOST,
            WS_EX_TRANSPARENT, WS_POPUP,
        },
    },
    core::{BOOL, w},
};

const LABEL: &str = "island";

// Logical pixels. The sizes and the duration must match `src/island/island.css`.
const COLLAPSED: (f64, f64) = (160.0, 32.0);
const EXPANDED_WIDTH: f64 = 380.0;
/// The page chooses the height by the size of the text.
const EXPANDED_HEIGHTS: (f64, f64) = (150.0, 260.0);
/// The window always has the size of the largest island.
const LARGEST: (f64, f64) = (EXPANDED_WIDTH, EXPANDED_HEIGHTS.1);
const ANIMATION: Duration = Duration::from_millis(280);
const TOP_MARGIN: f64 = 8.0;

/// Told to the page, which stops its animations while nobody can see them.
const VISIBLE_EVENT: &str = "island:visible";

const CHECK_INTERVAL: Duration = Duration::from_millis(500);

pub struct Island {
    /// `HWND` of the pane, as an integer so it can cross threads.
    pane: isize,
    /// Size of the island right now, even in the middle of an animation.
    size: Mutex<(f64, f64)>,
    /// Incremented by each change; an older animation stops when it notices.
    animation: AtomicU64,
    look: Mutex<Look>,
}

#[derive(Clone, Copy)]
struct Look {
    /// Chosen by the user in the settings.
    enabled: bool,
    glass: bool,
    /// Whether an app takes the whole monitor of the island.
    fullscreen: bool,
}

#[derive(Clone, Copy, Debug, PartialEq)]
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
        .inner_size(LARGEST.0, LARGEST.1)
        .build()?;

    // SAFETY: the window belongs to this thread, and the procedure is static.
    unsafe {
        report(SetWindowSubclass(window.hwnd()?, Some(hide_title_bar), 0, 0).ok());
    }
    app.manage(Island {
        pane: pane.0 as isize,
        size: Mutex::new(COLLAPSED),
        animation: AtomicU64::new(0),
        // The page starts empty and sends the settings once it has them.
        look: Mutex::new(Look {
            enabled: true,
            glass: false,
            fullscreen: false,
        }),
    });
    place(&window, &app.state::<Island>())?;
    watch(app.handle().clone(), window);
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
    let look = {
        let mut look = lock(&island.look);
        look.enabled = visible;
        look.glass = glass;
        *look
    };
    show(&window, &island, look)
}

/// Whether the user has the island open, with its contents in view.
#[tauri::command]
pub fn is_island_open(island: State<'_, Island>) -> bool {
    let look = *lock(&island.look);
    look.enabled && !look.fullscreen && *lock(&island.size) != COLLAPSED
}

fn show(window: &WebviewWindow, island: &Island, look: Look) -> tauri::Result<()> {
    let pane = HWND(island.pane as _);
    let page = window.hwnd()?;
    let visible = look.enabled && !look.fullscreen;
    report(window.emit_to(LABEL, VISIBLE_EVENT, visible));
    if let Some(rect) = screen_rect(window, *lock(&island.size))? {
        move_pane(pane, rect);
    }
    // SAFETY: both windows live as long as the app, and the message has no
    // pointers.
    unsafe {
        // Not `window.show()`, which would take the focus.
        let _ = ShowWindow(page, if visible { SW_SHOWNOACTIVATE } else { SW_HIDE });
        if !visible || !look.glass {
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

/// Checks the screen from time to time. Windows has no single event for all of
/// this, and the check is cheap.
fn watch(app: AppHandle, window: WebviewWindow) {
    thread::spawn(move || {
        loop {
            thread::sleep(CHECK_INTERVAL);
            let app = app.clone();
            let window_to_check = window.clone();
            let sent = window.run_on_main_thread(move || {
                report(check_screen(&window_to_check, &app.state::<Island>()));
            });
            if sent.is_err() {
                return; // The app is closing.
            }
        }
    });
}

fn check_screen(window: &WebviewWindow, island: &Island) -> tauri::Result<()> {
    if let Some(expected) = screen_rect(window, LARGEST)?
        && window_rect(window.hwnd()?) != Some(expected)
    {
        place(window, island)?;
    }

    let fullscreen = has_fullscreen_app();
    let look = {
        let mut look = lock(&island.look);
        if look.fullscreen == fullscreen {
            return Ok(());
        }
        look.fullscreen = fullscreen;
        *look
    };
    show(window, island, look)
}

/// Puts both windows where they belong on the primary monitor.
fn place(window: &WebviewWindow, island: &Island) -> tauri::Result<()> {
    let size = *lock(&island.size);
    let (Some(page), Some(pane)) = (screen_rect(window, LARGEST)?, screen_rect(window, size)?)
    else {
        return Ok(());
    };
    // Entering a monitor with another scale makes `tao` resize the window, so
    // the second call restores the size.
    for _ in 0..2 {
        // SAFETY: the window is alive and belongs to this thread.
        report(unsafe {
            SetWindowPos(
                window.hwnd()?,
                None,
                page.x,
                page.y,
                page.width,
                page.height,
                SWP_NOACTIVATE | SWP_NOZORDER,
            )
        });
    }
    move_pane(HWND(island.pane as _), pane);
    // In the middle of an animation, the end of it clips the final size.
    clip(window, if size == COLLAPSED { size } else { LARGEST })
}

/// Animates the pane and the clickable area along with the page. Without a
/// height, the island collapses.
#[tauri::command]
pub fn set_island_height(
    app: AppHandle,
    window: WebviewWindow,
    island: State<'_, Island>,
    height: Option<f64>,
) -> tauri::Result<()> {
    let (lowest, highest) = EXPANDED_HEIGHTS;
    let target = match height {
        Some(height) => (EXPANDED_WIDTH, height.clamp(lowest, highest)),
        None => COLLAPSED,
    };
    let id = island.animation.fetch_add(1, Ordering::SeqCst) + 1;
    // Every size fits in the larger one, and the current one may still be on
    // its way.
    let current = *lock(&island.size);
    clip(&window, (current.0.max(target.0), current.1.max(target.1)))?;

    thread::spawn(move || {
        let island = app.state::<Island>();
        if !animate(&window, &island, id, target) {
            return;
        }
        let window_to_clip = window.clone();
        let clip_result = window.run_on_main_thread(move || {
            let island = app.state::<Island>();
            if island.animation.load(Ordering::SeqCst) == id {
                report(clip(&window_to_clip, target));
            }
        });
        report(clip_result);
    });
    Ok(())
}

/// Returns `false` when a newer animation took over.
fn animate(window: &WebviewWindow, island: &Island, id: u64, target: (f64, f64)) -> bool {
    let from = *lock(&island.size);
    let started = Instant::now();
    loop {
        if island.animation.load(Ordering::SeqCst) != id {
            return false;
        }
        let progress = (started.elapsed().as_secs_f64() / ANIMATION.as_secs_f64()).min(1.0);
        let eased = 1.0 - (1.0 - progress).powi(5);
        // Rounding could leave the last size slightly off the target.
        let size = if progress >= 1.0 {
            target
        } else {
            (
                from.0 + (target.0 - from.0) * eased,
                from.1 + (target.1 - from.1) * eased,
            )
        };
        *lock(&island.size) = size;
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
    Ok(Some(rect_on(
        monitor.work_area(),
        monitor.scale_factor(),
        size,
    )))
}

fn rect_on(area: &PhysicalRect<i32, u32>, scale: f64, size: (f64, f64)) -> Rect {
    let width = (size.0 * scale).round() as i32;
    Rect {
        x: area.position.x + (area.size.width as i32 - width) / 2,
        y: area.position.y + (TOP_MARGIN * scale).round() as i32,
        width,
        height: (size.1 * scale).round() as i32,
    }
}

fn window_rect(window: HWND) -> Option<Rect> {
    let mut rect = RECT::default();
    // SAFETY: the pointer is valid during the call.
    unsafe { GetWindowRect(window, &mut rect) }.ok()?;
    Some(rect.into())
}

impl From<RECT> for Rect {
    fn from(rect: RECT) -> Self {
        Self {
            x: rect.left,
            y: rect.top,
            width: rect.right - rect.left,
            height: rect.bottom - rect.top,
        }
    }
}

impl Rect {
    fn covers(self, other: Self) -> bool {
        self.x <= other.x
            && self.y <= other.y
            && self.x + self.width >= other.x + other.width
            && self.y + self.height >= other.y + other.height
    }
}

/// Whether the window in front, on the primary monitor, takes all of it.
pub fn has_fullscreen_app() -> bool {
    let mut info = MONITORINFO {
        cbSize: size_of::<MONITORINFO>() as u32,
        ..Default::default()
    };
    // SAFETY: the pointers are valid during the calls, and `EnumWindows` only
    // returns after the last call to `inspect_window`.
    unsafe {
        let monitor = MonitorFromPoint(POINT::default(), MONITOR_DEFAULTTOPRIMARY);
        if !GetMonitorInfoW(monitor, &mut info).as_bool() {
            return false;
        }
        let mut search = FullscreenSearch {
            monitor,
            area: info.rcMonitor.into(),
            found: false,
        };
        // It returns an error when `inspect_window` stops it, which is expected.
        let _ = EnumWindows(Some(inspect_window), LPARAM(&raw mut search as isize));
        search.found
    }
}

struct FullscreenSearch {
    monitor: HMONITOR,
    area: Rect,
    found: bool,
}

/// Called for each window, from front to back, until it returns `false`.
unsafe extern "system" fn inspect_window(window: HWND, search: LPARAM) -> BOOL {
    const NEXT: BOOL = BOOL(1);
    const STOP: BOOL = BOOL(0);
    // SAFETY: `has_fullscreen_app` passes a pointer to its own `search`, and the
    // other calls only read from a window that may even be gone.
    unsafe {
        let search = &mut *(search.0 as *mut FullscreenSearch);
        if !IsWindowVisible(window).as_bool() || IsIconic(window).as_bool() || is_cloaked(window) {
            return NEXT;
        }
        // The desktop, the taskbar and the overlays of video cards.
        let extended = WINDOW_EX_STYLE(GetWindowLongW(window, GWL_EXSTYLE) as u32);
        if extended.contains(WS_EX_TOOLWINDOW)
            || extended.contains(WS_EX_NOACTIVATE)
            || extended.contains(WS_EX_TRANSPARENT)
        {
            return NEXT;
        }
        let Some(rect) = window_rect(window) else {
            return NEXT;
        };
        // A maximized window also covers the monitor when the taskbar hides
        // itself, but it still has a title bar.
        let style = WINDOW_STYLE(GetWindowLongW(window, GWL_STYLE) as u32);
        let maximized = IsZoomed(window).as_bool() && style.contains(WS_CAPTION);
        if rect.covers(search.area) && !maximized {
            search.found = true;
            return STOP;
        }
        // Small windows kept on top, like the island, may be over the app.
        let on_monitor = MonitorFromWindow(window, MONITOR_DEFAULTTONULL) == search.monitor;
        if !on_monitor || extended.contains(WS_EX_TOPMOST) {
            return NEXT;
        }
        STOP
    }
}

/// Cloaked windows count as visible, but are not on the screen: they are in
/// another virtual desktop or belong to suspended apps.
fn is_cloaked(window: HWND) -> bool {
    let mut cloaked = 0_u32;
    // SAFETY: the pointer and the size describe `cloaked`.
    let result = unsafe {
        DwmGetWindowAttribute(
            window,
            DWMWA_CLOAKED,
            (&raw mut cloaked).cast(),
            size_of::<u32>() as u32,
        )
    };
    result.is_ok() && cloaked != 0
}

/// Limits the window to an island of this size, so clicks outside pass through.
fn clip(window: &WebviewWindow, size: (f64, f64)) -> tauri::Result<()> {
    let (Some(full), Some(visible)) = (screen_rect(window, LARGEST)?, screen_rect(window, size)?)
    else {
        return Ok(());
    };
    let x = visible.x - full.x;
    // SAFETY: the window is alive, and the system takes ownership of the region.
    unsafe {
        let region = CreateRectRgn(x, 0, x + visible.width, visible.height);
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

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(|error| error.into_inner())
}

/// Failures here only affect the looks, so they never stop the app.
fn report<E: std::fmt::Display>(result: Result<(), E>) {
    if let Err(error) = result {
        eprintln!("Island window error: {error}");
    }
}

#[cfg(test)]
mod tests {
    use tauri::{PhysicalPosition, PhysicalSize};

    use super::*;

    fn rect(x: i32, y: i32, width: i32, height: i32) -> Rect {
        Rect {
            x,
            y,
            width,
            height,
        }
    }

    fn area(x: i32, y: i32, width: u32, height: u32) -> PhysicalRect<i32, u32> {
        PhysicalRect {
            position: PhysicalPosition::new(x, y),
            size: PhysicalSize::new(width, height),
        }
    }

    #[test]
    fn centers_the_island_at_the_top_of_the_work_area() {
        let full_hd = area(0, 0, 1920, 1032);
        assert_eq!(rect_on(&full_hd, 1.0, LARGEST), rect(770, 8, 380, 260));
        assert_eq!(rect_on(&full_hd, 1.0, COLLAPSED), rect(880, 8, 160, 32));
        // Taskbar at the top, and a monitor to the left of the origin.
        let offset = area(-1920, 48, 1920, 1032);
        assert_eq!(rect_on(&offset, 1.0, COLLAPSED), rect(-1040, 56, 160, 32));
    }

    #[test]
    fn scales_the_island_with_the_monitor() {
        let four_k = area(0, 0, 3840, 2088);
        assert_eq!(rect_on(&four_k, 1.5, LARGEST), rect(1635, 12, 570, 390));
        assert_eq!(rect_on(&four_k, 1.25, COLLAPSED), rect(1820, 10, 200, 40));
    }

    #[test]
    fn only_a_window_over_the_whole_monitor_covers_it() {
        let monitor = rect(0, 0, 1920, 1080);
        assert!(monitor.covers(monitor));
        assert!(rect(-8, -8, 1936, 1096).covers(monitor));
        assert!(!rect(-8, -8, 1936, 1048).covers(monitor));
        assert!(!rect(-1920, 0, 1920, 1080).covers(monitor));
    }
}
