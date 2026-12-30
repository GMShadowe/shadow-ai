/* Builds the app people download: the finished UI, the brain, and a Python of its own with everything the brain
   needs, so nothing has to be installed but Ollama. Needs Node, Rust and uv. */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const PYTHON = "3.14.6";
const here = import.meta.dirname;
const repo = path.dirname(here);
const build = path.join(here, "build");
const windows = process.platform === "win32";
const run = (program, args, cwd = here) => execFileSync(program, args, { cwd, stdio: "inherit", shell: windows && program === "npm" });

function ui() {
  run("npm", ["run", "build"], path.join(repo, "shadow-ui"));
  fs.cpSync(path.join(repo, "shadow-ui/dist"), path.join(build, "ui"), { recursive: true });
}

function brain() {
  // Only what git tracks, so nothing personal in the data folder can end up in the app.
  const skip = /^(tests|evals)\/|^test_|^requirements-dev|^pytest\.ini$/;
  const from = path.join(repo, "shadow-brain");
  const files = execFileSync("git", ["ls-files", "-z"], { cwd: from, encoding: "utf8" }).split("\0");
  for (const file of files.filter((f) => f && !skip.test(f) && fs.existsSync(path.join(from, f)))) {
    fs.cpSync(path.join(from, file), path.join(build, "brain", file));
  }
}

function python() {
  const requirements = path.join(repo, "shadow-brain/requirements.txt");
  const stamp = path.join(build, "python.stamp");
  const wanted = `${PYTHON} ${process.platform} ${process.arch}\n${fs.readFileSync(requirements, "utf8")}${fs.readFileSync(import.meta.filename, "utf8")}`;
  if (fs.existsSync(stamp) && fs.readFileSync(stamp, "utf8") === wanted) return;

  const target = path.join(build, "python");
  const download = path.join(build, "download");
  for (const old of [target, download, stamp]) fs.rmSync(old, { recursive: true, force: true });
  run("uv", ["python", "install", PYTHON, "--install-dir", download, "--no-bin", "--managed-python"]);
  const found = fs.readdirSync(download, { withFileTypes: true }).find((d) => d.isDirectory() && d.name.startsWith(`cpython-${PYTHON}`));
  fs.renameSync(path.join(download, found.name), target);
  fs.rmSync(download, { recursive: true });

  const exe = path.join(target, windows ? "python.exe" : "bin/python3");
  run("uv", ["pip", "install", "--python", exe, "--break-system-packages", "--link-mode", "copy", "-r", requirements]);
  slim(target);
  // These load only when first used, so a missing piece would otherwise show up on someone's computer.
  const late = ["laya", "silero_vad", "faster_whisper", "piper", "av", "pypdf", "ddgs", "recurring_ical_events"];
  if (process.platform === "darwin") late.push("Vision", "Quartz", "AppKit");
  run(exe, ["-c", `import ${late.join(", ")}`]);
  // Compiled now, because the installed app is never written to.
  run(exe, ["-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", target]);
  fs.writeFileSync(stamp, wanted);
}

/** Leaves out what only building other programs needs. */
function slim(target) {
  const lib = windows ? path.join(target, "Lib") : path.join(target, "lib/python3.14");
  const packages = path.join(lib, "site-packages");
  const unused = [
    ...["include", "share", "tcl"].map((d) => path.join(target, d)),
    ...["test", "idlelib", "ensurepip", "tkinter", "turtledemo"].map((d) => path.join(lib, d)),
    ...["torch/include", "torch/share", "pip"].map((d) => path.join(packages, d)),
  ];
  for (const folder of unused) fs.rmSync(folder, { recursive: true, force: true });
}

/** Tauri's own disk image step mounts it and fails at random while macOS is still scanning it; this never mounts. */
function diskImage() {
  const { version } = JSON.parse(fs.readFileSync(path.join(here, "package.json"), "utf8"));
  const bundle = path.join(here, "src-tauri/target/release/bundle");
  const folder = path.join(build, "image");
  fs.rmSync(folder, { recursive: true, force: true });
  fs.mkdirSync(folder);
  run("cp", ["-Rc", path.join(bundle, "macos/Shadow.app"), folder]);
  fs.symlinkSync("/Applications", path.join(folder, "Applications"));
  const image = path.join(bundle, `Shadow-${version}-mac.dmg`);
  // Packed beside the last one, then swapped in: overwriting an image that is still open in Finder hangs.
  const fresh = path.join(build, "fresh.dmg");
  run("hdiutil", ["create", "-volname", "Shadow", "-srcfolder", folder, "-ov", "-format", "ULMO", fresh]);
  fs.renameSync(fresh, image);
  fs.rmSync(folder, { recursive: true });
  console.log(`\nReady: ${image}`);
}

for (const part of ["ui", "brain"]) fs.rmSync(path.join(build, part), { recursive: true, force: true });
fs.mkdirSync(build, { recursive: true });
ui();
brain();
python();
const mac = process.platform === "darwin";
run(process.execPath, [path.join(here, "node_modules/@tauri-apps/cli/tauri.js"), "build", "--config", "src-tauri/tauri.bundle.conf.json", ...(mac ? ["--bundles", "app"] : [])]);
if (mac) diskImage();
