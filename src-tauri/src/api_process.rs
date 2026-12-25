//! The local API: a Python process that runs for as long as the app does.
//!
//! In development it runs from the source with `uv`; in the installed app it is
//! an executable shipped with it. The API picks a free port and announces it on
//! its first line of output.

use std::{
    error::Error,
    io::{self, BufRead, BufReader, Write},
    process::{Child, ChildStdout, Command, Stdio},
    sync::{Condvar, Mutex, MutexGuard, mpsc},
    thread,
    time::Duration,
};

use tauri::{AppHandle, Manager, State};

use crate::auth::AuthState;

/// The first start after installing is slow: the antivirus checks every file.
const STARTUP_TIMEOUT: Duration = Duration::from_secs(60);
const PORT_PREFIX: &str = "NESS_PORT=";

#[derive(Default)]
pub struct ApiProcess {
    child: Mutex<Option<Child>>,
    /// Port of the API, or why it did not start. `None` while starting.
    startup: Mutex<Option<Result<u16, String>>>,
    startup_done: Condvar,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(|error| error.into_inner())
}

/// Starts the API in the background, so the windows do not wait for it.
pub fn start(app: AppHandle) {
    thread::spawn(move || {
        let result = launch(&app).map_err(|error| {
            eprintln!("Could not start the Ness API: {error}");
            stop(&app.state::<ApiProcess>());
            error.to_string()
        });
        let state = app.state::<ApiProcess>();
        *lock(&state.startup) = Some(result);
        state.startup_done.notify_all();
    });
}

fn launch(app: &AppHandle) -> Result<u16, Box<dyn Error>> {
    let mut data_dir = app.path().app_data_dir()?;
    // Development shares the identifier of the installed app, and both open at
    // once would announce the same reminders.
    if cfg!(debug_assertions) {
        data_dir.push("dev");
    }
    let (mut command, mut log) = api_command(app)?;
    let mut child = command
        .env("NESS_TOKEN", app.state::<AuthState>().token())
        .env("NESS_PORT", "0")
        .env("NESS_DEV", "0")
        .env("NESS_DATA_DIR", data_dir)
        // The child exits when this pipe closes, even if the app is killed.
        .env("NESS_EXIT_WITH_PARENT", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()?;
    let stdout = child.stdout.take().ok_or("the API has no output")?;
    *lock(&app.state::<ApiProcess>().child) = Some(child);

    let (sender, port) = mpsc::channel();
    thread::spawn(move || {
        let mut output = BufReader::new(stdout);
        let _ = sender.send(read_port(&mut output));
        // Keeps reading, because the API would stop on a full pipe.
        let _ = io::copy(&mut output, &mut log);
    });
    Ok(port
        .recv_timeout(STARTUP_TIMEOUT)
        .map_err(|_| "the API took too long to start")??)
}

fn read_port(output: &mut BufReader<ChildStdout>) -> io::Result<u16> {
    let mut line = String::new();
    output.read_line(&mut line)?;
    parse_port(&line).ok_or_else(|| io::Error::other("the API stopped while starting"))
}

fn parse_port(line: &str) -> Option<u16> {
    line.trim().strip_prefix(PORT_PREFIX)?.parse().ok()
}

/// How to run the API, and where the rest of its output goes.
#[cfg(debug_assertions)]
fn api_command(_app: &AppHandle) -> Result<(Command, impl Write + Send + 'static), Box<dyn Error>> {
    let api_dir = concat!(env!("CARGO_MANIFEST_DIR"), "/../ness-api");
    // Running `uv run` directly would leave it between the app and the API.
    let python = Command::new("uv")
        .args(["run", "--directory", api_dir])
        .args(["python", "-c", "import sys; print(sys.executable)"])
        .output()
        .map_err(|error| format!("could not run `uv`: {error}"))?;
    if !python.status.success() {
        let details = String::from_utf8_lossy(&python.stderr);
        return Err(format!("`uv` failed: {}", details.trim()).into());
    }

    let mut command = Command::new(String::from_utf8(python.stdout)?.trim());
    command.args(["-m", "ness_api"]).current_dir(api_dir);
    Ok((command, io::stdout()))
}

/// How to run the API, and where the rest of its output goes.
#[cfg(not(debug_assertions))]
fn api_command(app: &AppHandle) -> Result<(Command, impl Write + Send + 'static), Box<dyn Error>> {
    let api_dir = app.path().resource_dir()?.join("ness-api");
    let log_dir = app.path().app_log_dir()?;
    std::fs::create_dir_all(&log_dir)?;
    // Only the last run is kept.
    let log = std::fs::File::create(log_dir.join("ness-api.log"))?;

    let name = if cfg!(windows) {
        "ness-api.exe"
    } else {
        "ness-api"
    };
    let mut command = Command::new(api_dir.join(name));
    command.current_dir(&api_dir).stderr(log.try_clone()?);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    Ok((command, log))
}

/// Address of the API. Waits for it to start.
#[tauri::command(async)]
pub fn get_api_url(state: State<'_, ApiProcess>) -> Result<String, String> {
    let startup = state
        .startup_done
        .wait_while(lock(&state.startup), |startup| startup.is_none())
        .unwrap_or_else(|error| error.into_inner());
    match &*startup {
        Some(Ok(port)) => Ok(format!("http://127.0.0.1:{port}/")),
        Some(Err(error)) => Err(error.clone()),
        None => unreachable!("the wait ends only after the startup"),
    }
}

pub fn stop(state: &ApiProcess) {
    // Fails only if the process is already gone.
    if let Some(mut child) = lock(&state.child).take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_announced_port() {
        assert_eq!(parse_port("NESS_PORT=65457\r\n"), Some(65457));
        assert_eq!(parse_port(""), None);
        assert_eq!(parse_port("NESS_PORT=70000\n"), None);
        assert_eq!(parse_port("Traceback (most recent call last):\n"), None);
    }
}
