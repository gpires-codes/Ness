//! The sound of the reminders.
//!
//! The app plays it instead of the notification, for two reasons: Windows holds
//! notifications back, along with their sound, while an app is in fullscreen,
//! and they cannot play a file chosen by the user.

use std::{
    path::{Path, PathBuf},
    sync::{Mutex, PoisonError},
    time::Duration,
};

use tauri::State;
use windows::{
    Media::{
        Core::MediaSource,
        Playback::{MediaPlaybackItem, MediaPlayer, MediaPlayerAudioCategory},
    },
    Storage::StorageFile,
    UI::Notifications::{ToastNotificationManager, ToastNotificationMode},
    Win32::{
        Media::Audio::{PlaySoundW, SND_ALIAS, SND_ASYNC, SND_NODEFAULT, SND_SYSTEM},
        UI::Shell::{
            QUERY_USER_NOTIFICATION_STATE, QUNS_BUSY, QUNS_PRESENTATION_MODE,
            QUNS_RUNNING_D3D_FULL_SCREEN, SHQueryUserNotificationState,
        },
    },
    core::{HSTRING, PCWSTR, Result, w},
};

use crate::island;

/// The reminder sound chosen in the settings of Windows.
const WINDOWS_SOUND: &str = "windows";
/// The chosen file may be a whole song.
const ALERT_LIMIT: Duration = Duration::from_secs(30);
const PREVIEW_LIMIT: Duration = Duration::from_secs(10);

/// What is playing. A player stops when it is replaced.
#[derive(Default)]
pub struct ReminderSound(Mutex<Option<MediaPlayer>>);

/// Plays the sound of a reminder, unless the user asked Windows for silence.
/// Returns `false` when it could not, and the notification has to be heard.
#[tauri::command(async)]
pub fn play_reminder_sound(current: State<'_, ReminderSound>, sound: &str) -> bool {
    if do_not_disturb() && !in_fullscreen() {
        return true;
    }
    // The chosen file may be gone, and a reminder must not be silent.
    current.play(sound, ALERT_LIMIT) || current.play(WINDOWS_SOUND, ALERT_LIMIT)
}

/// Plays a sound in the settings. Returns whether it can be played.
#[tauri::command(async)]
pub fn preview_reminder_sound(current: State<'_, ReminderSound>, sound: &str) -> bool {
    current.play(sound, PREVIEW_LIMIT)
}

#[tauri::command(async)]
pub fn stop_reminder_sound(current: State<'_, ReminderSound>) {
    current.stop();
}

impl ReminderSound {
    fn play(&self, sound: &str, limit: Duration) -> bool {
        self.stop();
        if sound == WINDOWS_SOUND {
            return play_windows_sound(w!("Notification.Reminder"));
        }
        match open(&sound_file(sound), limit).and_then(|item| start(&item)) {
            Ok(player) => {
                self.replace(Some(player));
                true
            }
            Err(error) => {
                eprintln!("Could not play the sound {sound}: {error}");
                false
            }
        }
    }

    fn stop(&self) {
        self.replace(None);
        play_windows_sound(PCWSTR::null());
    }

    fn replace(&self, player: Option<MediaPlayer>) {
        let mut current = self.0.lock().unwrap_or_else(PoisonError::into_inner);
        if let Some(previous) = std::mem::replace(&mut *current, player) {
            let _ = previous.Close();
        }
    }
}

/// Plays a sound of the sound scheme; a null name stops the current one.
fn play_windows_sound(name: PCWSTR) -> bool {
    // SAFETY: the names are static, as an asynchronous sound requires.
    unsafe {
        PlaySoundW(
            name,
            None,
            SND_ALIAS | SND_ASYNC | SND_NODEFAULT | SND_SYSTEM,
        )
    }
    .as_bool()
}

/// A name is one of the sounds that come with Windows; a path is a file chosen
/// by the user.
fn sound_file(sound: &str) -> PathBuf {
    if Path::new(sound).is_absolute() {
        return sound.into();
    }
    let windows = std::env::var_os("SystemRoot").unwrap_or_else(|| r"C:\Windows".into());
    Path::new(&windows)
        .join("Media")
        .join(format!("{sound}.wav"))
}

/// Fails if Windows cannot read or decode the file.
fn open(file: &Path, limit: Duration) -> Result<MediaPlaybackItem> {
    let file = StorageFile::GetFileFromPathAsync(&HSTRING::from(file))?.join()?;
    let source = MediaSource::CreateFromStorageFile(&file)?;
    source.OpenAsync()?.join()?;
    MediaPlaybackItem::CreateWithStartTimeAndDurationLimit(
        &source,
        Duration::ZERO.into(),
        limit.into(),
    )
}

fn start(item: &MediaPlaybackItem) -> Result<MediaPlayer> {
    let player = MediaPlayer::new()?;
    // Otherwise the media keys would control the alert, and not the music.
    player.CommandManager()?.SetIsEnabled(false)?;
    player.SetAudioCategory(MediaPlayerAudioCategory::Alerts)?;
    player.SetSource(item)?;
    player.Play()?;
    Ok(player)
}

/// Whether notifications are silenced, by the user or by Windows itself.
/// Windows 10 cannot tell.
fn do_not_disturb() -> bool {
    ToastNotificationManager::GetDefault()
        .and_then(|manager| manager.NotificationMode())
        .is_ok_and(|mode| mode != ToastNotificationMode::Unrestricted)
}

/// Windows silences notifications by itself in fullscreen, which does not mean
/// that the user wants to miss a reminder.
fn in_fullscreen() -> bool {
    // The island only looks at its own monitor, and Windows misses a video that
    // is not the active window.
    // SAFETY: takes no arguments.
    island::has_fullscreen_app()
        || unsafe { SHQueryUserNotificationState() }.is_ok_and(is_fullscreen)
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
    fn only_some_states_are_fullscreen() {
        assert!(is_fullscreen(QUNS_BUSY));
        assert!(is_fullscreen(QUNS_RUNNING_D3D_FULL_SCREEN));
        assert!(!is_fullscreen(QUNS_ACCEPTS_NOTIFICATIONS));
        assert!(!is_fullscreen(QUNS_NOT_PRESENT));
    }

    #[test]
    fn opens_the_sounds_of_windows() {
        for number in 1..=10 {
            let file = sound_file(&format!("Alarm{number:02}"));
            assert!(open(&file, ALERT_LIMIT).is_ok(), "{}", file.display());
        }
    }

    #[test]
    fn refuses_a_missing_file_and_one_that_is_not_a_sound() {
        let missing = sound_file(r"C:\ness\missing.mp3");
        assert_eq!(missing, Path::new(r"C:\ness\missing.mp3"));
        assert!(open(&missing, ALERT_LIMIT).is_err());

        let text = std::env::temp_dir().join(format!("ness-{} ção#%.mp3", std::process::id()));
        std::fs::write(&text, "not a sound").unwrap();
        let result = open(&text, ALERT_LIMIT);
        std::fs::remove_file(&text).unwrap();
        assert!(result.is_err());
    }

    #[test]
    #[ignore = "makes a sound, and needs an audio device"]
    fn plays_up_to_the_limit() {
        let sound = ReminderSound::default();
        assert!(sound.play("Alarm01", Duration::from_secs(1)));
        std::thread::sleep(Duration::from_millis(2500));
        let player = sound.0.lock().unwrap().clone().unwrap();
        let position: Duration = player
            .PlaybackSession()
            .and_then(|session| session.Position())
            .unwrap()
            .into();
        assert!(position >= Duration::from_millis(800), "{position:?}");
        assert!(position <= Duration::from_millis(1200), "{position:?}");
    }
}
