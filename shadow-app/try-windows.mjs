/* Installs the finished app on a throwaway Windows machine, opens it, quits it, and fails if any of it goes wrong.
   Ollama isn't there: OLLAMA_HOST makes the app skip waiting for it, and no model is asked. */
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const bundle = path.join(import.meta.dirname, "src-tauri/target/release/bundle/nsis");
const installer = path.join(bundle, fs.readdirSync(bundle).find((f) => f.endsWith(".exe")));
const home = path.join(os.homedir(), ".shadow-app");
const log = path.join(home, "brain.log");
const pause = (ms) => new Promise((done) => setTimeout(done, ms));

const running = () =>
  execFileSync("powershell", ["-NoProfile", "-Command",
    "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '*\\Shadow\\*' } | ForEach-Object { \"$($_.ProcessId) $($_.Name)\" }"], { encoding: "utf8" })
    .split(/\r?\n/).filter(Boolean);

async function until(what, seconds, check) {
  const began = Date.now();
  while (Date.now() - began < seconds * 1000) {
    if (await check()) return console.log(`${what}: ${((Date.now() - began) / 1000).toFixed(1)}s`);
    await pause(200);
  }
  console.log(running().join("\n"));
  if (fs.existsSync(log)) console.log(fs.readFileSync(log, "utf8"));
  throw new Error(`${what}: not within ${seconds}s`);
}

const get = (at, headers) => fetch(`http://127.0.0.1:8766${at}`, { headers }).catch(() => null);

execFileSync(installer, ["/S"], { stdio: "inherit" });
const app = path.join(process.env.LOCALAPPDATA, "Shadow/shadow.exe");
console.log(`installed: ${fs.existsSync(app)}`);

spawn(app, { detached: true, stdio: "ignore", env: { ...process.env, OLLAMA_HOST: "127.0.0.1:1" } }).unref();
await until("the brain answers", 180, async () => (await get("/health"))?.ok);
const token = fs.readFileSync(path.join(home, "data/auth_token"), "utf8").trim();
const cookie = { cookie: `shadow_token=${token}` };
const page = await get("/", cookie);
const status = await get("/api/status", cookie);
if (!(await page.text()).includes('id="root"') || !status.ok) throw new Error(`the page or its status didn't load (${page.status}, ${status.status})`);
console.log("the page and its status load");

await pause(3000);
const [pid] = running().find((p) => p.toLowerCase().endsWith("shadow.exe")).split(" ");
execFileSync("taskkill", ["/PID", pid], { stdio: "inherit" }); // asks the window to close, as its X does
await until("nothing of it is left running", 20, () => running().length === 0);
console.log(fs.readFileSync(log, "utf8"));
