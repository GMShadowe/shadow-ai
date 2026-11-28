"""The mail account: one for the whole app, reached over IMAP (reading,
drafts) and SMTP (sending) with an app password.

Only this computer and the user's own mail server are involved. The account
lives in data/mail.json at 0600; the password never leaves this module except
to log in, and public() reduces it to a hint, as custom.py does for API keys.
"""

import imaplib
import json
import os
import re
import smtplib
import ssl
import tempfile

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(BASE_DIR, "data", "mail.json")
TIMEOUT = 20

# Outlook.com is left out on purpose: Microsoft turned off app-password
# sign-in for IMAP on personal accounts, so a preset would fail at login.
PRESETS = {
    "gmail": {"label": "Gmail", "imap_host": "imap.gmail.com", "imap_port": 993,
              "smtp_host": "smtp.gmail.com", "smtp_port": 465,
              "help": "Needs 2-Step Verification on. Create an app password at "
                      "https://myaccount.google.com/apppasswords"},
    "icloud": {"label": "iCloud Mail", "imap_host": "imap.mail.me.com", "imap_port": 993,
               "smtp_host": "smtp.mail.me.com", "smtp_port": 587,
               "help": "Create an app-specific password at https://account.apple.com"},
    "yahoo": {"label": "Yahoo Mail", "imap_host": "imap.mail.yahoo.com", "imap_port": 993,
              "smtp_host": "smtp.mail.yahoo.com", "smtp_port": 465,
              "help": "Create an app password in Yahoo's Account security settings."},
    "fastmail": {"label": "Fastmail", "imap_host": "imap.fastmail.com", "imap_port": 993,
                 "smtp_host": "smtp.fastmail.com", "smtp_port": 465,
                 "help": "Create an app password in Fastmail's Settings - Privacy & Security."},
    "other": {"label": "Other (IMAP)", "imap_host": "", "imap_port": 993, "smtp_host": "", "smtp_port": 465,
              "help": "Use your provider's IMAP and SMTP servers. Both must use TLS."},
}
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$", re.I)
ADDRESS_RE = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+$")
SECURE_SMTP_PORTS = {465, 587}


class MailError(Exception):
    """Something the user can act on, worded for them."""


def _load() -> dict | None:
    if not os.path.exists(PATH):
        return None
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise MailError(f"Couldn't read {os.path.basename(PATH)}: {e}. Remove the mail account and add it again.") from e
    return data if isinstance(data, dict) and data.get("address") else None


def _save(data: dict) -> None:
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH), prefix=".mail-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        # It holds a password, so it is readable by this user only.
        os.chmod(tmp, 0o600)
        os.replace(tmp, PATH)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def account() -> dict | None:
    """The full account, password included. Internal use only."""
    return _load()


def configured() -> bool:
    try:
        return _load() is not None
    except MailError as e:
        print(f"[mail] {e}")
        return False


def public() -> dict | None:
    data = _load()
    if not data:
        return None
    password = data.get("password") or ""
    out = {k: v for k, v in data.items() if k != "password"}
    out["password_hint"] = f"…{password[-4:]}" if len(password) > 4 else ("set" if password else "")
    out["provider_label"] = PRESETS.get(data.get("provider", ""), PRESETS["other"])["label"]
    return out


def _clean(fields: dict, old: dict | None) -> dict:
    provider = fields.get("provider") or "other"
    if provider not in PRESETS:
        raise MailError(f"Unknown provider {provider!r}. Pick one from the list.")
    preset = PRESETS[provider]
    address = str(fields.get("address") or "").strip()
    if not ADDRESS_RE.match(address):
        raise MailError("That doesn't look like an email address.")
    out = {"provider": provider, "address": address}
    for key in ("imap_host", "smtp_host"):
        host = str(fields.get(key) or preset[key]).strip().lower()
        if not HOST_RE.match(host):
            raise MailError(f"{key.replace('_', ' ').upper().replace(' HOST', ' server')} isn't a valid host name.")
        out[key] = host
    for key in ("imap_port", "smtp_port"):
        try:
            out[key] = int(fields.get(key) or preset[key])
        except (TypeError, ValueError) as e:
            raise MailError(f"{key.replace('_', ' ')} must be a number.") from e
    if out["imap_port"] != 993:
        raise MailError("IMAP must use TLS on port 993.")
    if out["smtp_port"] not in SECURE_SMTP_PORTS:
        raise MailError("SMTP must use TLS, on port 465 or 587.")
    password = str(fields.get("password") or "").strip()
    if not password and old:
        moved = any(old.get(k) != out[k] for k in ("address", "imap_host", "smtp_host", "imap_port", "smtp_port"))
        if moved:
            raise MailError("Enter the password again: the account or its servers changed.")
        password = old.get("password", "")
    if not password:
        raise MailError("Enter the app password.")
    out["password"] = password.replace(" ", "") if provider == "gmail" else password
    return out


def save(fields: dict) -> tuple[dict, dict]:
    """Checks the account can sign in, then stores it, and returns it with
    the inbox counts. Nothing is stored for an account that can't sign in."""
    data = _clean(fields, _load())
    status = check(data)
    _save(data)
    return public(), status


def remove() -> None:
    if os.path.exists(PATH):
        os.remove(PATH)


def _tls() -> ssl.SSLContext:
    return ssl.create_default_context()


def imap(data: dict | None = None) -> imaplib.IMAP4_SSL:
    data = data or _load()
    if not data:
        raise MailError("No mail account is set up. Add one in Settings - Connectors.")
    try:
        box = imaplib.IMAP4_SSL(data["imap_host"], data["imap_port"], ssl_context=_tls(), timeout=TIMEOUT)
    except OSError as e:
        raise MailError(f"Couldn't reach {data['imap_host']}: {e}") from e
    try:
        box.login(data["address"], data["password"])
    except imaplib.IMAP4.error as e:
        raise MailError(f"{data['imap_host']} refused the sign-in: {_said(e)}. Check the app password.") from e
    return box


def smtp(data: dict | None = None) -> smtplib.SMTP:
    data = data or _load()
    if not data:
        raise MailError("No mail account is set up. Add one in Settings - Connectors.")
    try:
        if data["smtp_port"] == 465:
            server = smtplib.SMTP_SSL(data["smtp_host"], 465, context=_tls(), timeout=TIMEOUT)
        else:
            server = smtplib.SMTP(data["smtp_host"], data["smtp_port"], timeout=TIMEOUT)
            server.starttls(context=_tls())
        server.login(data["address"], data["password"])
    except smtplib.SMTPAuthenticationError as e:
        raise MailError(f"{data['smtp_host']} refused the sign-in: {_said(e)}. Check the app password.") from e
    except (OSError, smtplib.SMTPException) as e:
        raise MailError(f"Couldn't sign in to {data['smtp_host']} to send: {e}") from e
    return server


def _said(error: Exception) -> str:
    text = error.args[0] if error.args else error
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    if isinstance(text, tuple):
        text = text[-1].decode("utf-8", "replace") if isinstance(text[-1], bytes) else str(text[-1])
    return str(text).strip() or "no reason given"


def check(data: dict | None = None) -> dict:
    """Signs in to both servers and counts the inbox: what Test connection shows."""
    data = data or _load()
    box = imap(data)
    try:
        status, counts = box.status("INBOX", "(MESSAGES UNSEEN)")
        found = re.findall(rb"(MESSAGES|UNSEEN) (\d+)", counts[0] or b"") if status == "OK" else []
        numbers = {k.decode(): int(v) for k, v in found}
    finally:
        _close(box)
    smtp(data).quit()
    return {"messages": numbers.get("MESSAGES"), "unread": numbers.get("UNSEEN")}


def _close(box) -> None:
    try:
        box.logout()
    except Exception as e:
        print(f"[mail] logout failed, ignored: {e}")


def is_gmail(data: dict) -> bool:
    return data.get("imap_host") == "imap.gmail.com"
