#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod brain;

use std::path::{Path, PathBuf};
use std::process::Child;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use tauri::utils::config::WebviewUrl;
use tauri::webview::cookie::SameSite;
use tauri::webview::{Color, Cookie, DownloadEvent, NewWindowResponse};
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_opener::OpenerExt;

/// The page's own, so nothing flashes white while it loads.
const BACKGROUND: Color = Color(0x29, 0x25, 0x21, 0xff);
const SLOWEST_START: Duration = Duration::from_secs(180);
/// A brain that keeps crashing is only started again this often, or it would go on forever.
const MOST_RESTARTS: usize = 3;
const RESTARTS_WITHIN: Duration = Duration::from_secs(300);

#[derive(Default)]
struct Shadow {
    brain: Option<Child>,
    ollama: Option<Child>,
    /// The page's address, once the brain answers on it.
    page: Option<Url>,
    /// A selection sent over before the page was ready.
    asked: Option<String>,
    quitting: bool,
    /// The start screen is showing what went wrong, with its buttons.
    failed: bool,
}

type Shared = Mutex<Shadow>;

fn shared(app: &AppHandle) -> MutexGuard<'_, Shadow> {
    app.state::<Shared>().inner().lock().unwrap_or_else(PoisonError::into_inner)
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Shared::default())
        .setup(|app| {
            open_window(app.handle())?;
            let handle = app.handle().clone();
            app.deep_link().on_open_url(move |event| {
                if let Some(id) = event.urls().iter().find_map(selection_id) {
                    ask_about(&handle, id);
                }
            });
            begin(app.handle());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("the app's own configuration is valid");

    app.run(|app, event| match event {
        // On a Mac an app outlives its window, and routines and reminders need the brain.
        #[cfg(target_os = "macos")]
        RunEvent::WindowEvent { label, event: tauri::WindowEvent::CloseRequested { api, .. }, .. } => {
            api.prevent_close();
            if let Some(window) = app.get_webview_window(&label) {
                let _ = window.hide();
            }
        }
        #[cfg(target_os = "macos")]
        RunEvent::Reopen { .. } => show(app),
        RunEvent::Exit => quit(app),
        _ => {}
    });
}

fn begin(app: &AppHandle) {
    let app = app.clone();
    thread::spawn(move || {
        let result = catch_unwind(AssertUnwindSafe(|| run(&app))).unwrap_or_else(|_| Err("The app itself had a problem.".into()));
        if let Err(reason) = result {
            fail(&app, &reason);
        }
    });
}

fn open_window(app: &AppHandle) -> tauri::Result<()> {
    let (links, popups) = (app.clone(), app.clone());
    WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("Shadow")
        .inner_size(1200.0, 820.0)
        .min_inner_size(420.0, 560.0)
        .background_color(BACKGROUND)
        .center()
        // Tauri would otherwise take a dropped file before the page sees it.
        .disable_drag_drop_handler()
        .on_navigation(move |url| {
            if url.scheme() == "shadow-app" {
                pressed(&links, url.host_str().unwrap_or_default());
                return false;
            }
            let ours = is_ours(url, shared(&links).page.as_ref());
            if !ours {
                open_outside(&links, url);
            }
            ours
        })
        .on_new_window(move |url, _| {
            open_outside(&popups, &url);
            NewWindowResponse::Deny
        })
        .on_download(|webview, event| {
            if let DownloadEvent::Requested { destination, .. } = event {
                let Ok(folder) = webview.path().download_dir() else { return false };
                let name = destination.file_name().unwrap_or("shadow-export".as_ref()).to_owned();
                *destination = unused(&folder.join(name));
            }
            true
        })
        .build()?;
    Ok(())
}

/// The start screen's buttons. A page can hold any link, so they only work while that screen shows a failure.
fn pressed(app: &AppHandle, button: &str) {
    if !shared(app).failed {
        return;
    }
    match button {
        "again" => {
            shared(app).failed = false;
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.eval("show('starting')");
            }
            begin(app);
        }
        "log" => {
            let shown = places(app).map_err(|e| e.to_string()).and_then(|p| app.opener().reveal_item_in_dir(p.log).map_err(|e| e.to_string()));
            if let Err(e) = shown {
                eprintln!("[shadow] couldn't show the log: {e}");
            }
        }
        _ => {}
    }
}

/// Starts everything and then watches the brain until the app quits, starting it again if it crashes.
fn run(app: &AppHandle) -> Result<(), String> {
    let window = app.get_webview_window("main").ok_or("Its window didn't open.")?;
    let splash = window.url().map_err(|e| e.to_string())?;
    wait_for_ollama(app, &window);

    let places = places(app).map_err(|e| e.to_string())?;
    let mut port = brain::free_port().ok_or(NO_PORT)?;
    start_brain(app, &places, port)?;
    let token = brain::token(&places).map_err(|e| format!("Its access token couldn't be read: {e}"))?;
    open_page(app, &window, port, token.clone())?;

    let mut crashes: Vec<Instant> = Vec::new();
    loop {
        while !has_stopped(app) {
            thread::sleep(Duration::from_secs(1));
        }
        if quitting(app) {
            return Ok(());
        }
        crashes.retain(|at| at.elapsed() < RESTARTS_WITHIN);
        crashes.push(Instant::now());
        let again = if crashes.len() > MOST_RESTARTS {
            Err("Its brain keeps stopping. Your saved chats are safe.".into())
        } else {
            // On the same port the page carries on where it was, with whatever was being typed.
            let same = brain::is_free(port);
            port = if same { port } else { brain::free_port().ok_or(NO_PORT)? };
            match start_brain(app, &places, port) {
                Ok(()) if same => Ok(()),
                Ok(()) => open_page(app, &window, port, token.clone()),
                Err(_) if has_stopped(app) => continue, // one more crash, counted above
                Err(reason) => Err(reason),
            }
        };
        if let Err(reason) = again {
            shared(app).page = None;
            window.navigate(splash).map_err(|e| e.to_string())?;
            return Err(reason);
        }
    }
}

const NO_PORT: &str = "Every port Shadow uses is taken by another program. Restart the computer and try again.";

/// Returns once the brain answers, or once the app is quitting.
fn start_brain(app: &AppHandle, places: &brain::Places, port: u16) -> Result<(), String> {
    let child = brain::start(places, port).map_err(|e| format!("Its brain didn't start: {e}"))?;
    if !keep(app, |shadow| &mut shadow.brain, brain::stop, child) {
        return Ok(());
    }
    let started = Instant::now();
    while !brain::is_up(port) {
        if has_stopped(app) {
            return if quitting(app) { Ok(()) } else { Err("Its brain stopped while starting.".into()) };
        }
        if started.elapsed() > SLOWEST_START {
            return Err("Its brain took too long to answer.".into());
        }
        thread::sleep(Duration::from_millis(200));
    }
    Ok(())
}

fn open_page(app: &AppHandle, window: &WebviewWindow, port: u16, token: String) -> Result<(), String> {
    if quitting(app) {
        return Ok(());
    }
    let page: Url = format!("http://127.0.0.1:{port}/").parse().expect("a plain address");
    // Not Strict: WebKit holds a Strict cookie back when the splash screen, another site to it, opens the page.
    let cookie = Cookie::build(("shadow_token", token)).domain("127.0.0.1").path("/").http_only(true).same_site(SameSite::Lax);
    window.set_cookie(cookie.build()).map_err(|e| e.to_string())?;
    let first = {
        let mut shadow = shared(app);
        shadow.page = Some(page.clone());
        shadow.asked.take().map_or(page.clone(), |id| asking(&page, &id))
    };
    window.navigate(first).map_err(|e| e.to_string())
}

fn wait_for_ollama(app: &AppHandle, window: &WebviewWindow) {
    let mut tried = None;
    while !brain::ollama_is_up() && !quitting(app) {
        // Tried again now and then: the user may be installing it right now.
        if tried.is_none_or(|at: Instant| at.elapsed() > Duration::from_secs(20)) {
            match brain::start_ollama() {
                Some(child) => {
                    tried = Some(Instant::now());
                    keep(app, |shadow| &mut shadow.ollama, brain::stop_ollama, child);
                    let _ = window.eval("show('starting')");
                }
                None => {
                    let _ = window.eval("show('ollama')");
                }
            }
        }
        thread::sleep(Duration::from_millis(500));
    }
}

/// Holds on to a program that was started, or stops it if the app quit in the meantime.
fn keep(app: &AppHandle, place: fn(&mut Shadow) -> &mut Option<Child>, stop: fn(Child), child: Child) -> bool {
    let mut shadow = shared(app);
    if shadow.quitting {
        drop(shadow);
        stop(child);
        return false;
    }
    if let Some(old) = place(&mut shadow).replace(child) {
        drop(shadow);
        stop(old);
    }
    true
}

fn has_stopped(app: &AppHandle) -> bool {
    shared(app).brain.as_mut().is_none_or(|brain| !matches!(brain.try_wait(), Ok(None)))
}

fn quitting(app: &AppHandle) -> bool {
    shared(app).quitting
}

fn quit(app: &AppHandle) {
    // Saving and letting go of the model can take a few seconds, and a window that stays up looks frozen.
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.hide();
    }
    let (brain, ollama) = {
        let mut shadow = shared(app);
        shadow.quitting = true;
        (shadow.brain.take(), shadow.ollama.take())
    };
    // The brain first: it may still be writing memories with the model.
    brain.into_iter().for_each(brain::stop);
    ollama.into_iter().for_each(brain::stop_ollama);
}

fn fail(app: &AppHandle, reason: &str) {
    eprintln!("[shadow] {reason}");
    let Some(window) = app.get_webview_window("main") else { return };
    let words = serde_json::Value::from(reason);
    shared(app).failed = true;
    // The page may still be loading, and showing the same words twice changes nothing.
    for _ in 0..10 {
        if !shared(app).failed {
            return; // already trying again
        }
        let _ = window.eval(format!("show('failed', {words})"));
        thread::sleep(Duration::from_millis(200));
    }
}

fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn places(app: &AppHandle) -> tauri::Result<brain::Places> {
    let paths = app.path();
    // Not the usual "Application Support": the model runs skills' scripts from here and forgets to quote the space.
    let home = paths.home_dir()?.join(".shadow-app");
    let (data, log) = (home.join("data"), home.join("brain.log"));
    if cfg!(debug_assertions) {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        let venv = repo.join("shadow-brain/.venv");
        let python = venv.join(if cfg!(windows) { "Scripts/python.exe" } else { "bin/python" });
        return Ok(brain::Places { python, brain: repo.join("shadow-brain"), ui: repo.join("shadow-ui/dist"), data, log });
    }
    // Windows gives this as \\?\C:\..., which Python and the libraries it loads can't all read.
    let inside = dunce::simplified(&paths.resource_dir()?).to_path_buf();
    let python = inside.join(if cfg!(windows) { "python/python.exe" } else { "python/bin/python3" });
    Ok(brain::Places { python, brain: inside.join("brain"), ui: inside.join("ui"), data, log })
}

fn ask_about(app: &AppHandle, id: String) {
    show(app);
    let mut shadow = shared(app);
    let Some(page) = shadow.page.clone() else {
        shadow.asked = Some(id);
        return;
    };
    drop(shadow);
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.navigate(asking(&page, &id));
    }
}

fn asking(page: &Url, id: &str) -> Url {
    let mut url = page.clone();
    url.set_query(Some(&format!("ask={id}")));
    url
}

/// Any web page can open Shadow's own links, so only an id in the brain's own form is passed on.
fn selection_id(url: &Url) -> Option<String> {
    let (_, id) = url.query_pairs().find(|(name, _)| name == "ask")?;
    (id.len() == 32 && id.bytes().all(|b| b.is_ascii_hexdigit())).then(|| id.into_owned())
}

fn is_ours(url: &Url, page: Option<&Url>) -> bool {
    match url.scheme() {
        "tauri" | "about" | "blob" => true,
        "http" | "https" => url.host_str() == Some("tauri.localhost") || page.is_some_and(|p| p.origin() == url.origin()),
        _ => false,
    }
}

fn open_outside(app: &AppHandle, url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto") {
        if let Err(e) = app.opener().open_url(url.as_str(), None::<&str>) {
            eprintln!("[shadow] couldn't open {url}: {e}");
        }
    }
}

fn unused(wanted: &Path) -> PathBuf {
    let stem = wanted.file_stem().unwrap_or_default().to_string_lossy();
    let ending = wanted.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default();
    (1..)
        .map(|n| if n == 1 { wanted.to_path_buf() } else { wanted.with_file_name(format!("{stem} {n}{ending}")) })
        .find(|path| !path.exists())
        .expect("some number is free")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn url(text: &str) -> Url {
        text.parse().unwrap()
    }

    #[test]
    fn only_shadows_own_page_opens_in_the_window() {
        let page = url("http://127.0.0.1:8766/");
        assert!(is_ours(&url("http://127.0.0.1:8766/?ask=1"), Some(&page)));
        assert!(is_ours(&url("tauri://localhost/index.html"), None));
        for other in ["http://127.0.0.1:3000/", "https://example.com/", "http://127.0.0.1.example.com:8766/", "file:///etc/passwd"] {
            assert!(!is_ours(&url(other), Some(&page)), "{other}");
        }
    }

    #[test]
    fn a_link_carries_only_a_selection_id() {
        let id = "0123456789abcdef0123456789abcdef";
        assert_eq!(selection_id(&url(&format!("in.co.shdw.shadow://open/?ask={id}"))).as_deref(), Some(id));
        for bad in ["in.co.shdw.shadow://open/?ask=../x", "in.co.shdw.shadow://open/", "in.co.shdw.shadow://open/?ask=1"] {
            assert_eq!(selection_id(&url(bad)), None);
        }
    }

    #[test]
    fn a_download_never_replaces_a_file() {
        let folder = std::env::temp_dir().join(format!("shadow-test-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        let file = folder.join("chat.md");
        assert_eq!(unused(&file), file);
        std::fs::write(&file, "x").unwrap();
        assert_eq!(unused(&file), folder.join("chat 2.md"));
        std::fs::remove_dir_all(&folder).unwrap();
    }
}
