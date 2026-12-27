//! Sound for reminders while an app is in fullscreen, when Windows holds the
//! notifications back, along with their sound.

use windows::{
    Win32::{
        Media::Audio::{PlaySoundW, SND_ALIAS, SND_ASYNC, SND_NODEFAULT, SND_SYSTEM},
        UI::Shell::{
            QUERY_USER_NOTIFICATION_STATE, QUNS_BUSY, QUNS_PRESENTATION_MODE,
            QUNS_RUNNING_D3D_FULL_SCREEN, SHQueryUserNotificationState,
        },
    },
    core::w,
};

use crate::island;

/// Plays the reminder sound chosen in Windows if an app is in fullscreen.
/// Returns whether it played, so that the notification does not repeat it.
#[tauri::command(async)]
pub fn play_fullscreen_alert() -> bool {
    // The island only looks at its own monitor, and Windows misses a video that
    // is not the active window.
    if !island::has_fullscreen_app() && !notification_state().is_some_and(is_fullscreen) {
        return false;
    }
    // SAFETY: the name is static, as an asynchronous sound requires.
    unsafe {
        PlaySoundW(
            w!("Notification.Reminder"),
            None,
            SND_ALIAS | SND_ASYNC | SND_NODEFAULT | SND_SYSTEM,
        )
    }
    .as_bool()
}

fn notification_state() -> Option<QUERY_USER_NOTIFICATION_STATE> {
    // SAFETY: takes no arguments.
    unsafe { SHQueryUserNotificationState() }.ok()
}

fn is_fullscreen(state: QUERY_USER_NOTIFICATION_STATE) -> bool {
    [
        QUNS_BUSY,
        QUNS_RUNNING_D3D_FULL_SCREEN,
        QUNS_PRESENTATION_MODE,
    ]
    .contains(&state)
}

#[cfg(test)]
mod tests {
    use windows::Win32::UI::Shell::{QUNS_ACCEPTS_NOTIFICATIONS, QUNS_NOT_PRESENT};

    use super::*;

    #[test]
    fn only_fullscreen_states_need_the_sound() {
        assert!(is_fullscreen(QUNS_BUSY));
        assert!(is_fullscreen(QUNS_RUNNING_D3D_FULL_SCREEN));
        assert!(!is_fullscreen(QUNS_ACCEPTS_NOTIFICATIONS));
        assert!(!is_fullscreen(QUNS_NOT_PRESENT));
    }
}
