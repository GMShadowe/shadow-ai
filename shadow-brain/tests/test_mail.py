"""The mail connector against a fake mail server: nothing here touches a real
inbox. What matters most is that the password stays put, nothing is marked
read, mail counts as untrusted content, and sending can't happen quietly."""
import os
import stat
from email.message import EmailMessage

import pytest

from connectors import mail as account
from tools import mail
from tools.state import DANGEROUS_DEFAULT_ASK, OUTBOUND_TOOLS, UNTRUSTED_TOOLS, default_state


def message(uid, sender, subject, body, html=False):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, "me@example.com", subject
    m["Date"], m["Message-ID"] = "Fri, 27 Nov 2026 10:00:00 +0530", f"<msg{uid}@example.com>"
    if html:
        m.set_content(f"<html><body><nav>Menu</nav><main><p>{body}</p></main></body></html>", subtype="html")
    else:
        m.set_content(body)
    return m.as_bytes()


INBOX = {
    b"101": message(101, "LDCE Admissions <admissions@ldce.example>", "Your application", "Fees are 6,000 a year."),
    b"102": message(102, "Manchester <ug@manchester.example>", "Offer", "Tuition is £31,000.", html=True),
}


class FakeIMAP:
    instances = []

    def __init__(self, host, port, ssl_context=None, timeout=None):
        self.host, self.calls, self.appended, self.readonly = host, [], [], None
        FakeIMAP.instances.append(self)

    def login(self, user, password):
        if password != "right-password":
            raise account.imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] Invalid credentials")
        return "OK", [b"logged in"]

    def select(self, box, readonly=False):
        self.readonly = readonly
        return "OK", [b"2"]

    def status(self, box, what):
        return "OK", [b'INBOX (MESSAGES 2 UNSEEN 1)']

    def uid(self, command, *args):
        self.calls.append((command, args))
        if command == "SEARCH":
            return "OK", [b"101 102"]
        if command == "FETCH":
            assert "PEEK" in args[1], "a fetch must never mark mail as read"
            raw = INBOX.get(args[0])
            return ("OK", [(b"1 (BODY[] {n})", raw), b")"]) if raw else ("OK", [None])
        return "NO", [b"unknown"]

    def list(self):
        return "OK", [b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Drafts"']

    def append(self, folder, flags, when, raw):
        self.appended.append((folder, flags, raw))
        return "OK", [b"APPEND completed"]

    def logout(self):
        return "BYE", []


class FakeSMTP:
    sent = []

    def __init__(self, host, port=None, context=None, timeout=None):
        self.host = host

    def login(self, user, password):
        if password != "right-password":
            raise account.smtplib.SMTPAuthenticationError(535, b"bad credentials")

    def starttls(self, context=None):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture
def server(monkeypatch):
    FakeIMAP.instances, FakeSMTP.sent = [], []
    monkeypatch.setattr(account.imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(account.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(account.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mail, "offline", lambda: False)


@pytest.fixture
def signed_in(server):
    account.save({"provider": "gmail", "address": "me@gmail.com", "password": "right-password"})


def test_a_wrong_password_stores_nothing(server):
    with pytest.raises(account.MailError, match="refused the sign-in"):
        account.save({"provider": "gmail", "address": "me@gmail.com", "password": "wrong"})
    assert not os.path.exists(account.PATH)


def test_the_password_stays_in_its_file(signed_in):
    if os.name != "nt":  # there the user's own folder is what keeps others out
        assert stat.S_IMODE(os.stat(account.PATH).st_mode) == 0o600
    shown = account.public()
    assert "password" not in shown and shown["password_hint"] == "…word"
    assert "right-password" not in str(shown)


def test_moving_servers_needs_the_password_again(signed_in):
    with pytest.raises(account.MailError, match="password again"):
        account.save({"provider": "other", "address": "me@gmail.com", "imap_host": "imap.evil.example",
                      "smtp_host": "smtp.evil.example"})


def test_only_tls_ports(server):
    with pytest.raises(account.MailError, match="TLS"):
        account.save({"provider": "other", "address": "a@b.example", "password": "right-password",
                      "imap_host": "imap.b.example", "imap_port": 143, "smtp_host": "smtp.b.example"})


def test_search_lists_newest_first_and_marks_nothing_read(signed_in):
    out = mail.mail_search(query="application")
    assert out.index("id 102") < out.index("id 101")
    assert "Tuition is £31,000." in out
    box = FakeIMAP.instances[-1]
    assert box.readonly is True
    assert box.calls[0][1][0] == "X-GM-RAW"


def test_search_quotes_what_the_model_wrote(signed_in):
    mail.mail_search(query='fees" OR ALL\r\nA1 DELETE INBOX')
    criteria = FakeIMAP.instances[-1].calls[0][1]
    assert "\r" not in criteria[1] and "\n" not in criteria[1]
    assert criteria[1].startswith('"') and '\\"' in criteria[1]


def test_read_gives_the_text_and_names_attachments_only(signed_in):
    out = mail.mail_read("101")
    assert "From: LDCE Admissions" in out and "Fees are 6,000 a year." in out
    assert mail.mail_read("abc").startswith("Error")


def test_a_draft_goes_to_drafts_and_is_not_sent(signed_in):
    out = mail.mail_draft("admissions@ldce.example", body="Thanks!", reply_to="101")
    folder, flags, raw = FakeIMAP.instances[-1].appended[0]
    assert '"[Gmail]/Drafts"' == folder and "Draft" in flags
    assert b"In-Reply-To: <msg101@example.com>" in raw and b"Subject: Re: Your application" in raw
    assert "not sent" in out and FakeSMTP.sent == []


def test_send_checks_every_address(signed_in):
    assert mail.mail_send("not an address", body="hi").startswith("Error")
    assert mail.mail_send("a@b.example\r\nBcc: x@evil.example", body="hi").startswith("Error")
    assert mail.mail_send("a@b.example", body="  ").startswith("Error")
    assert FakeSMTP.sent == []
    assert mail.mail_send("a@b.example", subject="Hi", body="Hello").startswith("Sent to a@b.example")
    assert FakeSMTP.sent[0]["To"] == "a@b.example"


def test_mail_is_untrusted_outbound_and_sending_asks():
    assert {"mail_search", "mail_read"} <= set(UNTRUSTED_TOOLS)
    assert set(mail_tools := ["mail_search", "mail_read", "mail_draft", "mail_send"]) <= set(OUTBOUND_TOOLS)
    assert default_state("mail_send") == "ask" and default_state("mail_draft") == "ask"
    assert "mail_send" in DANGEROUS_DEFAULT_ASK and mail_tools


def test_offline_and_no_account_refuse(monkeypatch, server):
    assert "no mail account" in mail.mail_search(query="x")
    monkeypatch.setattr(mail, "offline", lambda: True)
    assert mail.mail_search(query="x").startswith("Blocked: offline mode")
