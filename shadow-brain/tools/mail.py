"""Mail tools: search, read, draft and send, on the account in
connectors/mail.py.

What comes back from mail_search and mail_read was written by strangers, so
those two count as untrusted content (tools.state.UNTRUSTED_TOOLS): on a turn
where mail can arrive, tools that change things ask first.
"""

import email
import email.policy
import email.utils
import imaplib
import re
import time
from datetime import datetime, timedelta
from email.message import EmailMessage

from connectors import mail as account
from tools.state import offline
from tools.web import readable

OFFLINE = ("Blocked: offline mode is on, and mail lives on your mail server. "
           "Tell the user they can turn offline mode off in Settings - Privacy.")
MAX_RESULTS = 10
MAX_BODY = 5000
MAX_FETCH = 2_000_000
MAX_RECIPIENTS = 10
SNIPPET = 160
DRAFT_FOLDERS = ("[Gmail]/Drafts", "Drafts", "INBOX.Drafts", "Draft")


def _guard():
    if offline():
        return OFFLINE
    if not account.configured():
        return "Error: no mail account is set up. Tell the user to add one in Settings - Connectors."
    return None


def _quote(text: str) -> str:
    """An IMAP string. CR and LF would end the command, so they can't be in it."""
    text = re.sub(r"[\r\n]+", " ", str(text)).strip()
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _since(value: str) -> str | None:
    value = (value or "").strip().lower()
    if not value:
        return None
    if value in ("today", "yesterday"):
        day = datetime.now() - timedelta(days=0 if value == "today" else 1)
    else:
        match = re.fullmatch(r"(\d+)\s*d(ays?)?", value)
        if match:
            day = datetime.now() - timedelta(days=int(match.group(1)))
        else:
            try:
                day = datetime.strptime(value[:10], "%Y-%m-%d")
            except ValueError:
                return None
    return day.strftime("%d-%b-%Y")


def _criteria(gmail: bool, query: str, sender: str, since: str | None, unread: bool) -> list[str]:
    if gmail:
        words = [query.strip()] if query.strip() else []
        if sender:
            words.append(f"from:{sender.strip()}")
        if since:
            words.append(f"after:{datetime.strptime(since, '%d-%b-%Y').strftime('%Y/%m/%d')}")
        if unread:
            words.append("is:unread")
        return ["X-GM-RAW", _quote(" ".join(words))] if words else ["ALL"]
    parts = []
    if query.strip():
        parts += ["TEXT", _quote(query)]
    if sender:
        parts += ["FROM", _quote(sender)]
    if since:
        parts += ["SINCE", since]
    if unread:
        parts.append("UNSEEN")
    return parts or ["ALL"]


def _parse(raw: bytes) -> EmailMessage:
    return email.message_from_bytes(raw, policy=email.policy.default)


def _text_of(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, ValueError) as e:
        return f"[couldn't decode this message's text: {e}]"
    if part.get_content_type() == "text/html":
        content = readable(content)
    return re.sub(r"\n{3,}", "\n\n", content).strip()


def _attachments(message: EmailMessage) -> list[str]:
    return [part.get_filename() or "unnamed" for part in message.iter_attachments()]


def _fetch(box, uid: bytes, what: str) -> bytes | None:
    status, data = box.uid("FETCH", uid, what)
    if status != "OK":
        return None
    for item in data:
        if isinstance(item, tuple):
            return item[1]
    return None


def mail_search(query: str = "", sender: str = "", since: str = "", unread=False, limit=MAX_RESULTS) -> str:
    """Newest first, read-only: nothing is marked as read."""
    refused = _guard()
    if refused:
        return refused
    try:
        count = max(1, min(int(limit or MAX_RESULTS), MAX_RESULTS))
    except (TypeError, ValueError):
        count = MAX_RESULTS
    unread = str(unread).lower() in ("true", "1", "yes")
    data = account.account()
    day = _since(since)
    if since and not day:
        return f"Error: since must be a date like 2026-11-01, 'today', 'yesterday' or '7d', not {since!r}."
    try:
        box = account.imap(data)
    except account.MailError as e:
        return f"Error: {e}"
    try:
        box.select("INBOX", readonly=True)
        status, found = box.uid("SEARCH", *_criteria(account.is_gmail(data), query, sender, day, unread))
        if status != "OK":
            return f"Error: the mail server refused the search: {found}"
        uids = (found[0] or b"").split()[-count:][::-1]
        if not uids:
            return "No messages match that search."
        lines = []
        for i, uid in enumerate(uids, start=1):
            raw = _fetch(box, uid, "(BODY.PEEK[]<0.60000>)")
            if raw is None:
                continue
            message = _parse(raw)
            snippet = re.sub(r"\s+", " ", _text_of(message))[:SNIPPET]
            lines.append(f"{i}. id {uid.decode()} | {message.get('Date', '')}\n"
                         f"   From: {message.get('From', '')}\n"
                         f"   Subject: {message.get('Subject', '(no subject)')}\n"
                         f"   {snippet}")
        return "\n".join(lines) + "\n\nRead one in full with mail_read and its id."
    except (imaplib.IMAP4.error, OSError) as e:
        return f"Error: the mail server failed during the search: {e}"
    finally:
        account._close(box)


def mail_read(id: str) -> str:
    refused = _guard()
    if refused:
        return refused
    uid = str(id or "").strip().removeprefix("id ").strip()
    if not uid.isdigit():
        return "Error: give mail_read the id number from mail_search, like 4821."
    try:
        box = account.imap()
    except account.MailError as e:
        return f"Error: {e}"
    try:
        box.select("INBOX", readonly=True)
        raw = _fetch(box, uid.encode(), f"(BODY.PEEK[]<0.{MAX_FETCH}>)")
        if raw is None:
            return f"Error: there's no message with id {uid} in the inbox."
        message = _parse(raw)
        body = _text_of(message)
        cut = len(body) > MAX_BODY
        files = _attachments(message)
        head = "\n".join(f"{k}: {message.get(k)}" for k in ("From", "To", "Cc", "Date", "Subject") if message.get(k))
        return (head + "\n\n" + body[:MAX_BODY] + ("\n[message cut off here]" if cut else "") +
                (f"\n\nAttachments (not opened): {', '.join(files)}" if files else ""))
    except (imaplib.IMAP4.error, OSError) as e:
        return f"Error: the mail server failed while reading message {uid}: {e}"
    finally:
        account._close(box)


def _recipients(to, session=None) -> list[tuple[str, str]] | str:
    """(who, header) for each recipient. A saved person's name is turned into
    their address here, and who is then their name alone: the model is told
    who the email went to, never the address."""
    from tools import people

    if isinstance(to, str):
        items = re.split(r"[,;]", to)
    else:
        items = list(to or [])
    out = []
    for item in items:
        text = str(item).strip()
        if re.search(r"[\r\n]", text):
            return f"Error: {text!r} isn't a valid email address."
        name, addr = email.utils.parseaddr(text)
        if not addr:
            continue
        if "@" not in text:
            found = people.address(text, session.get("aid") if isinstance(session, dict) else None)
            if isinstance(found, str):
                return found
            out.append((found[0], email.utils.formataddr(found)))
            continue
        if not account.ADDRESS_RE.match(addr):
            return f"Error: {text!r} isn't a valid email address."
        header = email.utils.formataddr((name, addr)) if name else addr
        out.append((header, header))
    if not out:
        return "Error: say who the email is to."
    if len(out) > MAX_RECIPIENTS:
        return f"Error: at most {MAX_RECIPIENTS} recipients."
    return out


def _compose(data: dict, to: list[tuple[str, str]], subject: str, body: str, reply_to: str, box=None) -> EmailMessage:
    message = EmailMessage()
    message["From"] = data["address"]
    message["To"] = ", ".join(header for _, header in to)
    subject = re.sub(r"[\r\n]+", " ", str(subject or "")).strip()
    message["Date"] = email.utils.formatdate(localtime=True)
    message["Message-ID"] = email.utils.make_msgid()
    if reply_to and box is not None and str(reply_to).strip().isdigit():
        box.select("INBOX", readonly=True)
        raw = _fetch(box, str(reply_to).strip().encode(), "(BODY.PEEK[HEADER])")
        if raw:
            original = _parse(raw)
            if original.get("Message-ID"):
                message["In-Reply-To"] = original["Message-ID"]
                message["References"] = " ".join(filter(None, [original.get("References"), original["Message-ID"]]))
            if not subject:
                subject = original.get("Subject", "")
            if subject and not subject.lower().startswith("re:"):
                subject = "Re: " + subject
    message["Subject"] = subject or "(no subject)"
    message.set_content(str(body or ""))
    return message


def _drafts_folder(box) -> str:
    status, folders = box.list()
    if status == "OK":
        for line in folders or []:
            text = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
            if "\\Drafts" in text:
                match = re.search(r'"([^"]+)"\s*$|(\S+)\s*$', text)
                if match:
                    return match.group(1) or match.group(2)
    for name in DRAFT_FOLDERS:
        if box.select(_quote(name), readonly=True)[0] == "OK":
            return name
    return "Drafts"


def mail_draft(to, subject: str = "", body: str = "", reply_to: str = "", session=None) -> str:
    refused = _guard()
    if refused:
        return refused
    people = _recipients(to, session)
    if isinstance(people, str):
        return people
    data = account.account()
    try:
        box = account.imap(data)
    except account.MailError as e:
        return f"Error: {e}"
    try:
        message = _compose(data, people, subject, body, reply_to, box)
        folder = _drafts_folder(box)
        status, said = box.append(_quote(folder), "(\\Draft)", imaplib.Time2Internaldate(time.time()),
                                  message.as_bytes())
        if status != "OK":
            return f"Error: the mail server didn't save the draft: {said}"
        return f"Saved a draft to {', '.join(who for who, _ in people)}, subject \"{message['Subject']}\", in {folder}. It was not sent."
    except (imaplib.IMAP4.error, OSError) as e:
        return f"Error: the mail server failed while saving the draft: {e}"
    finally:
        account._close(box)


def mail_send(to, subject: str = "", body: str = "", reply_to: str = "", session=None) -> str:
    refused = _guard()
    if refused:
        return refused
    people = _recipients(to, session)
    if isinstance(people, str):
        return people
    if not str(body or "").strip():
        return "Error: the email has no text. Write the body before sending."
    data = account.account()
    box = None
    try:
        if reply_to:
            box = account.imap(data)
        message = _compose(data, people, subject, body, reply_to, box)
        server = account.smtp(data)
        try:
            server.send_message(message)
        finally:
            server.quit()
    except account.MailError as e:
        return f"Error: {e}"
    except Exception as e:
        print(f"[mail] send failed: {e!r}")
        return f"Error: the email wasn't sent: {e}"
    finally:
        if box is not None:
            account._close(box)
    return f"Sent to {', '.join(who for who, _ in people)}, subject \"{message['Subject']}\"."


def describe_send(to=None, subject: str = "", body: str = "", reply_to: str = "", session=None) -> str:
    people = _recipients(to, session)
    who = people if isinstance(people, str) else ", ".join(header for _, header in people)
    text = re.sub(r"\s+", " ", str(body or "")).strip()
    return (f"Sends an email from your account to {who}, subject \"{subject or '(no subject)'}\". "
            f"It starts: \"{text[:160]}{'…' if len(text) > 160 else ''}\". Once sent it can't be taken back.")


def describe_draft(to=None, subject: str = "", body: str = "", reply_to: str = "", session=None) -> str:
    people = _recipients(to, session)
    who = people if isinstance(people, str) else ", ".join(header for _, header in people)
    return f"Saves a draft to {who}, subject \"{subject or '(no subject)'}\", in your Drafts folder. Nothing is sent."
