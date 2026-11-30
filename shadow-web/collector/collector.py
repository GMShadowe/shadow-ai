"""Waitlist sign-ups and cookieless page counts for the landing page.

Standard library only, one SQLite file. No IP address or cookie is stored:
a visitor is a hash of IP + browser with a salt that changes every day and
lives only in memory, so visits can be counted but not followed.
"""

import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

DB_PATH = os.environ.get("COLLECT_DB", "collector.db")
ORIGINS = {o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "https://ai.shdw.co.in").split(",") if o.strip()}
PASSWORD = os.environ.get("STATS_PASSWORD", "")
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8787"))

MAX_BODY = 4096
RATE_LIMIT = 60  # requests per address per minute
COMPUTERS = {"", "Mac with Apple silicon", "Windows with an NVIDIA card", "Windows without one", "Linux", "Not sure"}
EVENTS = {"pageview", "form_start", "waitlist_joined", "waitlist_error"}
EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]+\.[^@\s]+")

lock = threading.Lock()
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.executescript("""
    create table if not exists waitlist (email text primary key, computer text, joined text);
    create table if not exists events (
        ts text, day text, name text, path text, referrer text, source text,
        device text, visitor text, prop text
    );
    create index if not exists events_day on events(day);
""")

_salt = {"day": "", "value": b""}
_hits: dict[str, list[float]] = {}


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def visitor_id(ip: str, agent: str) -> str:
    day = today()
    if _salt["day"] != day:
        _salt.update(day=day, value=secrets.token_bytes(16))
    return hashlib.sha256(_salt["value"] + ip.encode() + agent.encode()).hexdigest()[:16]


def limited(ip: str) -> bool:
    now = time.monotonic()
    with lock:
        recent = [t for t in _hits.get(ip, []) if now - t < 60]
        recent.append(now)
        _hits[ip] = recent
        if len(_hits) > 10_000:
            _hits.clear()
    return len(recent) > RATE_LIMIT


def device(width) -> str:
    if not isinstance(width, int):
        return ""
    return "phone" if width < 640 else "tablet" if width < 1024 else "desktop"


def text(value, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def record_event(raw: bytes, ip: str, agent: str) -> int:
    try:
        data = json.loads(raw)
    except ValueError:
        return 400
    if not isinstance(data, dict) or data.get("n") not in EVENTS:
        return 400
    referrer = urlsplit(text(data.get("r"), 500)).hostname or ""
    if any(referrer == urlsplit(o).hostname for o in ORIGINS):
        referrer = ""
    now = datetime.now(timezone.utc)
    with lock:
        db.execute(
            "insert into events values (?,?,?,?,?,?,?,?,?)",
            (now.isoformat(timespec="seconds"), now.date().isoformat(), data["n"], text(data.get("p"), 200),
             referrer, text(data.get("s"), 100), device(data.get("w")), visitor_id(ip, agent),
             text(data.get("x"), 100)),
        )
        db.commit()
    return 204


def record_signup(raw: bytes) -> int:
    form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
    if form.get("bot-field"):
        return 200
    email = form.get("email", "").strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email):
        return 400
    computer = form.get("computer", "")
    if computer not in COMPUTERS:
        computer = ""
    with lock:
        db.execute("insert or ignore into waitlist values (?,?,?)",
                   (email, computer, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        db.commit()
    return 200


def rows(sql: str, *args):
    with lock:
        return db.execute(sql, args).fetchall()


def report() -> str:
    since = (datetime.now(timezone.utc).date() - timedelta(days=29)).isoformat()
    out = ["Last 30 days", ""]
    out.append(f"{'day':<12}{'views':>7}{'visitors':>10}")
    for day, views, people in rows(
        "select day, count(*), count(distinct visitor) from events "
        "where name='pageview' and day>=? group by day order by day desc", since):
        out.append(f"{day:<12}{views:>7}{people:>10}")

    funnel = dict(rows(
        "select name, count(distinct visitor || day) from events where day>=? group by name", since))
    out += ["", "Funnel (visitor-days)",
            f"  saw the page     {funnel.get('pageview', 0)}",
            f"  started the form {funnel.get('form_start', 0)}",
            f"  joined           {funnel.get('waitlist_joined', 0)}",
            f"  form errors      {funnel.get('waitlist_error', 0)}"]

    for title, column in (("Referrers", "referrer"), ("Sources (utm_source)", "source"), ("Devices", "device")):
        out += ["", title]
        for value, n in rows(
            f"select {column}, count(*) from events where name='pageview' and day>=? and {column}!='' "
            f"group by {column} order by 2 desc limit 15", since):
            out.append(f"  {n:>6}  {value}")

    total = rows("select count(*) from waitlist")[0][0]
    out += ["", f"Waitlist: {total}"]
    for computer, n in rows("select computer, count(*) from waitlist group by computer order by 2 desc"):
        out.append(f"  {n:>6}  {computer or 'not given'}")
    return "\n".join(out) + "\n"


def waitlist_csv() -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["email", "computer", "joined"])
    for email, computer, joined in rows("select * from waitlist order by joined"):
        # A spreadsheet runs cells starting with these as formulas.
        writer.writerow(["'" + email if email[0] in "=+-@" else email, computer, joined])
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    server_version = "collector"
    sys_version = ""

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}", flush=True)

    def client_ip(self) -> str:
        if TRUST_PROXY:
            forwarded = self.headers.get("X-Forwarded-For", "")
            if forwarded:
                return forwarded.split(",")[0].strip()
        return self.client_address[0]

    def send(self, status: int, body: str = "", kind: str = "text/plain; charset=utf-8", cors: bool = False):
        self.send_response(status)
        origin = self.headers.get("Origin", "")
        if cors and origin in ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="stats"')
        data = body.encode()
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def authorized(self) -> bool:
        header = self.headers.get("Authorization", "")
        if not PASSWORD or not header.startswith("Basic "):
            return False
        try:
            _, _, given = base64.b64decode(header[6:]).decode().partition(":")
        except ValueError:
            return False
        return hmac.compare_digest(given.encode(), PASSWORD.encode())

    def do_OPTIONS(self):
        self.send_response(204)
        if self.headers.get("Origin", "") in ORIGINS:
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")
        self.end_headers()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/e", "/waitlist"):
            return self.send(404)
        if self.headers.get("Origin", "") not in ORIGINS:
            return self.send(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send(400)
        if not 0 < length <= MAX_BODY:
            return self.send(413 if length > MAX_BODY else 400)
        ip = self.client_ip()
        if limited(ip):
            return self.send(429, cors=True)
        raw = self.rfile.read(length)
        if path == "/e":
            return self.send(record_event(raw, ip, self.headers.get("User-Agent", "")), cors=True)
        status = record_signup(raw)
        self.send(status, json.dumps({"ok": status == 200}), "application/json", cors=True)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            return self.send(200, "ok\n")
        if path not in ("/stats", "/waitlist.csv"):
            return self.send(404)
        if not PASSWORD:
            return self.send(404)
        if not self.authorized():
            return self.send(401)
        if path == "/stats":
            return self.send(200, report())
        self.send(200, waitlist_csv(), "text/csv; charset=utf-8")


def main():
    if not PASSWORD:
        print("STATS_PASSWORD is not set, so /stats and /waitlist.csv are off.", flush=True)
    print(f"Collecting on {HOST}:{PORT} for {', '.join(sorted(ORIGINS))} into {DB_PATH}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
