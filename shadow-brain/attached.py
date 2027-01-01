"""The line in a message that carries an attached file or folder. In the text
itself, so history, a re-run, an edit and an export all keep it."""
import re

LINE_RE = re.compile(r"\n*\[Attached (file|folder): ([^\[\]\n]+)\]")


def line(path: str, folder: bool) -> str:
    return f"\n\n[Attached {'folder' if folder else 'file'}: {path}]"


def split(text: str) -> tuple[str, list[str]]:
    """The user's own words, and the attached paths."""
    text = text or ""
    paths = [m[1] for m in LINE_RE.findall(text)]
    return (LINE_RE.sub("", text).strip() if paths else text), paths


def lines(text: str) -> str:
    """Only the attachment lines, as the message carries them."""
    return "".join(m[0] for m in LINE_RE.finditer(text or ""))
