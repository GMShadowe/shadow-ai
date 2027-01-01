use std::env;
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

const OLLAMA_PORT: u16 = 11434;
/// Ollama keeps up to 8 GB of read chats beside the model unless told otherwise.
const OLLAMA_SAVED_CHATS_MB: &str = "2048";
/// The first port is the usual one: saved preferences belong to the address the page came from.
const PORTS: std::ops::Range<u16> = 8766..8786;

pub struct Places {
    pub python: PathBuf,
    pub brain: PathBuf,
    pub ui: PathBuf,
    pub data: PathBuf,
    pub log: PathBuf,
}

fn address(port: u16) -> SocketAddr {
    SocketAddr::from(([127, 0, 0, 1], port))
}

pub fn free_port() -> Option<u16> {
    PORTS.into_iter().find(|port| is_free(*port))
}

pub fn is_free(port: u16) -> bool {
    TcpListener::bind(address(port)).is_ok()
}

pub fn start(places: &Places, port: u16) -> io::Result<Child> {
    fs::create_dir_all(&places.data)?;
    if let Some(folder) = places.log.parent() {
        fs::create_dir_all(folder)?;
    }
    // The run that crashed is the one worth reading, and by then the next has started.
    let _ = fs::rename(&places.log, places.log.with_extension("log.old"));
    let log = File::create(&places.log)?;
    let mut command = Command::new(&places.python);
    command
        .arg("desktop.py")
        .current_dir(&places.brain)
        .env("SHADOW_DATA", &places.data)
        .env("SHADOW_UI", &places.ui)
        .env("SHADOW_LOG", &places.log)
        .env("SHADOW_PORT", port.to_string())
        .env("SHADOW_UI_URL", "in.co.shdw.shadow://open")
        .env("PATH", search_path(&places.python))
        .env("PYTHONUNBUFFERED", "1")
        .env("PYTHONUTF8", "1")
        .env("PYTHONNOUSERSITE", "1")
        // A file written inside the app would break its signature.
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .env_remove("PYTHONHOME")
        .env_remove("PYTHONPATH")
        // The brain stops when this closes, so it can't outlive the app.
        .stdin(Stdio::piped())
        .stdout(log.try_clone()?)
        .stderr(log);
    quiet(&mut command).spawn()
}

pub fn is_up(port: u16) -> bool {
    let ask = || -> io::Result<String> {
        let mut stream = TcpStream::connect_timeout(&address(port), Duration::from_secs(1))?;
        stream.set_read_timeout(Some(Duration::from_secs(2)))?;
        write!(stream, "GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n")?;
        let mut answer = String::new();
        stream.read_to_string(&mut answer)?;
        Ok(answer)
    };
    ask().is_ok_and(|answer| answer.starts_with("HTTP/1.1 200"))
}

pub fn token(places: &Places) -> io::Result<String> {
    Ok(fs::read_to_string(places.data.join("auth_token"))?.trim().to_string())
}

/// Closing its stdin asks the brain to finish what it is saving; it is only killed if it doesn't.
pub fn stop(mut brain: Child) {
    drop(brain.stdin.take());
    if !ended_within(&mut brain, Duration::from_secs(8)) {
        let _ = brain.kill();
        let _ = brain.wait();
    }
}

fn ended_within(child: &mut Child, limit: Duration) -> bool {
    let until = Instant::now() + limit;
    while Instant::now() < until {
        if !matches!(child.try_wait(), Ok(None)) {
            return true;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    false
}

pub fn ollama_is_up() -> bool {
    env::var_os("OLLAMA_HOST").is_some()
        || TcpStream::connect_timeout(&address(OLLAMA_PORT), Duration::from_secs(1)).is_ok()
}

pub fn start_ollama() -> Option<Child> {
    let mut command = Command::new(find_ollama()?);
    command
        .arg("serve")
        .env("LLAMA_ARG_CACHE_RAM", OLLAMA_SAVED_CHATS_MB)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    quiet(&mut command).spawn().ok()
}

/// Ollama unloads its model when asked to stop; killed, it would leave the model's process behind.
pub fn stop_ollama(mut ollama: Child) {
    #[cfg(unix)]
    unsafe {
        libc::kill(ollama.id() as i32, libc::SIGTERM);
    }
    #[cfg(windows)]
    let _ = quiet(Command::new("taskkill").args(["/T", "/F", "/PID", &ollama.id().to_string()])).status();
    if !ended_within(&mut ollama, Duration::from_secs(5)) {
        let _ = ollama.kill();
        let _ = ollama.wait();
    }
}

fn find_ollama() -> Option<PathBuf> {
    let name = if cfg!(windows) { "ollama.exe" } else { "ollama" };
    let mut places: Vec<PathBuf> = env::var_os("PATH").map(|p| env::split_paths(&p).collect()).unwrap_or_default();
    if cfg!(target_os = "macos") {
        places.extend(["/Applications/Ollama.app/Contents/Resources", "/usr/local/bin", "/opt/homebrew/bin"].map(PathBuf::from));
        if let Some(home) = env::home_dir() {
            places.push(home.join("Applications/Ollama.app/Contents/Resources"));
        }
    } else if let Some(local) = env::var_os("LOCALAPPDATA") {
        places.push(Path::new(&local).join("Programs").join("Ollama"));
    }
    places.into_iter().map(|folder| folder.join(name)).find(|file| file.is_file())
}

/// An app opened from the Dock gets a bare PATH, so commands Shadow runs wouldn't find what the user installed.
/// Shadow's own Python comes last, for computers with none.
fn search_path(python: &Path) -> std::ffi::OsString {
    let known = shell_path().or_else(|| env::var("PATH").ok()).unwrap_or_default();
    let mut folders: Vec<PathBuf> = env::split_paths(&known).collect();
    if let Some(own) = python.parent().map(Path::to_path_buf) {
        // Without Apple's developer tools, /usr/bin/python3 only opens a window offering to install them.
        let stub = cfg!(target_os = "macos")
            && !Path::new("/Library/Developer/CommandLineTools").exists()
            && !Path::new("/Applications/Xcode.app").exists();
        let at = if stub { folders.iter().position(|f| f == Path::new("/usr/bin")) } else { None };
        folders.insert(at.unwrap_or(folders.len()), own);
    }
    env::join_paths(folders).unwrap_or_else(|_| known.into())
}

#[cfg(not(target_os = "macos"))]
fn shell_path() -> Option<String> {
    None
}

#[cfg(target_os = "macos")]
fn shell_path() -> Option<String> {
    let shell = env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".into());
    let mut child = Command::new(shell)
        .args(["-ilc", "/usr/bin/printf '<path>%s</path>' \"$PATH\""])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    if !ended_within(&mut child, Duration::from_secs(5)) {
        let _ = child.kill();
        let _ = child.wait();
        return None;
    }
    let mut said = String::new();
    child.stdout.take()?.read_to_string(&mut said).ok()?;
    between(&said, "<path>", "</path>").filter(|path| path.contains('/'))
}

#[cfg(any(target_os = "macos", test))]
fn between(text: &str, start: &str, end: &str) -> Option<String> {
    let rest = &text[text.rfind(start)? + start.len()..];
    Some(rest[..rest.find(end)?].to_string())
}

#[cfg(windows)]
fn quiet(command: &mut Command) -> &mut Command {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    command.creation_flags(CREATE_NO_WINDOW)
}

#[cfg(not(windows))]
fn quiet(command: &mut Command) -> &mut Command {
    command
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_path_is_found_among_what_a_shell_prints_on_start() {
        assert_eq!(between("Welcome!\n<path>/usr/bin:/bin</path>", "<path>", "</path>").as_deref(), Some("/usr/bin:/bin"));
        assert_eq!(between("Welcome!", "<path>", "</path>"), None);
    }

    #[test]
    fn a_port_in_use_is_passed_over() {
        let taken = free_port().unwrap();
        let _held = TcpListener::bind(address(taken)).unwrap();
        assert!(free_port().unwrap() > taken);
    }

    #[test]
    fn something_else_on_the_port_is_not_the_brain() {
        let other = TcpListener::bind(address(0)).unwrap();
        let port = other.local_addr().unwrap().port();
        std::thread::spawn(move || {
            let (mut stream, _) = other.accept().unwrap();
            let _ = stream.read(&mut [0; 512]);
            let _ = stream.write_all(b"HTTP/1.1 404 Not Found\r\n\r\n");
        });
        assert!(!is_up(port));
    }
}
