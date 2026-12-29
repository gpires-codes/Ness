//! The sound of the notices: reminders, requests for permission and so on.
//!
//! The app plays it instead of the notification, for two reasons: Windows holds
//! notifications back, along with their sound, while an app is in fullscreen,
//! and they cannot play a file chosen by the user.

use std::{
    path::{Path, PathBuf},
    sync::{Mutex, MutexGuard, PoisonError},
    time::{Duration, Instant},
};

use serde::Deserialize;
use tauri::State;
use windows::{
    Media::{
        Core::MediaSource,
        Playback::{MediaPlaybackItem, MediaPlaybackState, MediaPlayer, MediaPlayerAudioCategory},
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

/// The sound chosen in the settings of Windows, which depends on the tone.
const WINDOWS_SOUND: &str = "windows";
/// Windows does not tell when these sounds end; its own take about 2 seconds.
const WINDOWS_SOUND_LENGTH: Duration = Duration::from_secs(3);
const PREVIEW_LIMIT: Duration = Duration::from_secs(10);

/// How much a notice insists.
#[derive(Clone, Copy, Debug, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Tone {
    Reminder,
    Notification,
}

impl Tone {
    fn windows_sound(self) -> PCWSTR {
        match self {
            Self::Reminder => w!("Notification.Reminder"),
            Self::Notification => w!("Notification.Default"),
        }
    }

    /// The chosen file may be a whole song.
    fn limit(self) -> Duration {
        match self {
            Self::Reminder => Duration::from_secs(30),
            Self::Notification => Duration::from_secs(5),
        }
    }
}

/// The last sound, which may be over. Only one plays at a time.
#[derive(Default)]
pub struct CurrentSound(Mutex<Option<Sound>>);

enum Sound {
    Windows { started: Instant },
    File(MediaPlayer),
}

/// Plays the sound of a notice, unless the user asked Windows for silence.
/// Returns `false` when it could not, and the notification has to be heard.
#[tauri::command(async)]
pub fn play_sound(current: State<'_, CurrentSound>, sound: &str, tone: Tone) -> bool {
    if do_not_disturb() && !in_fullscreen() {
        return true;
    }
    // The chosen file may be gone, and a notice must not be silent.
    current.play(sound, tone, tone.limit()) || current.play(WINDOWS_SOUND, tone, tone.limit())
}

/// Plays a sound in the settings. Returns whether it can be played.
#[tauri::command(async)]
pub fn preview_sound(current: State<'_, CurrentSound>, sound: &str, tone: Tone) -> bool {
    current.play(sound, tone, PREVIEW_LIMIT)
}

#[tauri::command(async)]
pub fn stop_sound(current: State<'_, CurrentSound>) {
    current.stop();
}

#[tauri::command(async)]
pub fn is_sound_playing(current: State<'_, CurrentSound>) -> bool {
    current.is_playing()
}

impl CurrentSound {
    fn play(&self, sound: &str, tone: Tone, limit: Duration) -> bool {
        self.stop();
        if sound == WINDOWS_SOUND {
            let playing = play_windows_sound(tone.windows_sound());
            if playing {
                self.replace(Some(Sound::Windows {
                    started: Instant::now(),
                }));
            }
            return playing;
        }
        match open(&sound_file(sound), limit).and_then(|item| start(&item)) {
            Ok(player) => {
                self.replace(Some(Sound::File(player)));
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

    fn is_playing(&self) -> bool {
        self.lock().as_ref().is_some_and(Sound::is_playing)
    }

    fn replace(&self, sound: Option<Sound>) {
        if let Some(Sound::File(player)) = std::mem::replace(&mut *self.lock(), sound) {
            let _ = player.Close();
        }
    }

    fn lock(&self) -> MutexGuard<'_, Option<Sound>> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

impl Sound {
    fn is_playing(&self) -> bool {
        match self {
            Self::Windows { started } => started.elapsed() < WINDOWS_SOUND_LENGTH,
            Self::File(player) => player
                .PlaybackSession()
                .and_then(|session| session.PlaybackState())
                .is_ok_and(|state| {
                    [
                        MediaPlaybackState::Opening,
                        MediaPlaybackState::Buffering,
                        MediaPlaybackState::Playing,
                    ]
                    .contains(&state)
                }),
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
/// that the user wants to miss a notice.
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
            assert!(open(&file, PREVIEW_LIMIT).is_ok(), "{}", file.display());
        }
    }

    #[test]
    fn refuses_a_missing_file_and_one_that_is_not_a_sound() {
        let missing = sound_file(r"C:\ness\missing.mp3");
        assert_eq!(missing, Path::new(r"C:\ness\missing.mp3"));
        assert!(open(&missing, PREVIEW_LIMIT).is_err());

        let text = std::env::temp_dir().join(format!("ness-{} ção#%.mp3", std::process::id()));
        std::fs::write(&text, "not a sound").unwrap();
        let result = open(&text, PREVIEW_LIMIT);
        std::fs::remove_file(&text).unwrap();
        assert!(result.is_err());
    }

    #[test]
    #[ignore = "makes a sound, and needs an audio device"]
    fn plays_up_to_the_limit() {
        let current = CurrentSound::default();
        assert!(!current.is_playing());
        assert!(current.play("Alarm01", Tone::Reminder, Duration::from_secs(1)));
        assert!(current.is_playing());
        std::thread::sleep(Duration::from_millis(2500));
        assert!(!current.is_playing());
        let position: Duration = match &*current.lock() {
            Some(Sound::File(player)) => player
                .PlaybackSession()
                .and_then(|session| session.Position())
                .unwrap()
                .into(),
            _ => panic!("the sound is not a file"),
        };
        assert!(position >= Duration::from_millis(800), "{position:?}");
        assert!(position <= Duration::from_millis(1200), "{position:?}");
    }

    #[test]
    #[ignore = "makes a sound, and needs an audio device"]
    fn stops_the_sounds_of_windows() {
        let current = CurrentSound::default();
        for tone in [Tone::Reminder, Tone::Notification] {
            assert!(current.play(WINDOWS_SOUND, tone, tone.limit()));
            assert!(current.is_playing());
            std::thread::sleep(Duration::from_millis(500));
            current.stop();
            assert!(!current.is_playing());
        }
    }
}
