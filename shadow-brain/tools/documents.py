"""Documents as text, and text as documents: PDF, Word, Excel, PowerPoint and
the words in a picture. The Office formats are zipped XML, read and written
with the standard library; a scanned page or a picture is read by the Mac's
own text reader."""
import csv
import io
import os
import re
import subprocess
import sys
import textwrap
import zipfile
from datetime import datetime, timedelta
from functools import lru_cache
from xml.etree import ElementTree
from xml.sax.saxutils import escape

MAX_BYTES = 200 * 1024 * 1024
MAX_PART = 100 * 1024 * 1024  # one unzipped piece of an Office file
MAX_PAGES = 500
MAX_SCANNED = 30
MAX_ROWS = 5000
LINE = 1000

PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff"}
OLD_FORMATS = {".doc", ".rtf", ".odt"}
READABLE = {".pdf", ".docx", ".xlsx", ".pptx"} | OLD_FORMATS | PICTURES
WRITABLE = {".docx", ".pdf", ".xlsx"}
NOT_TEXT = READABLE | {".xls", ".ppt", ".pages", ".numbers", ".key", ".zip", ".gz", ".mp3", ".wav", ".m4a",
                       ".mp4", ".mov", ".heic", ".ods", ".odp", ".epub"}
KINDS = {".pdf": "PDF", ".docx": "Word document", ".doc": "Word document", ".xlsx": "Excel spreadsheet",
         ".pptx": "PowerPoint", ".md": "Markdown", ".txt": "Text", ".csv": "CSV", ".html": "Web page",
         ".zip": "Zip", ".rtf": "Rich text", ".json": "JSON", ".py": "Python"}


class DocumentError(ValueError):
    pass


def extension(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def is_document(path: str) -> bool:
    return extension(path) in READABLE


def read(full: str) -> str:
    stat = os.stat(full)
    if stat.st_size > MAX_BYTES:
        raise DocumentError(f"it is over {MAX_BYTES // (1024 * 1024)} MB")
    return _read(full, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=64)
def _read(full: str, changed: int, size: int) -> str:
    ext = extension(full)
    reader = {".pdf": _read_pdf, ".docx": _read_docx, ".xlsx": _read_xlsx, ".pptx": _read_pptx}.get(ext)
    if reader is None:
        reader = _read_old if ext in OLD_FORMATS else _read_picture
    try:
        text = reader(full)
    except DocumentError:
        raise
    except Exception as e:
        print(f"[documents] couldn't read {os.path.basename(full)}: {type(e).__name__}: {e}")
        raise DocumentError(f"it is damaged or isn't really a {ext} file ({type(e).__name__})") from e
    return "\n".join(piece for line in text.splitlines()
                     for piece in (textwrap.wrap(line, LINE) if len(line) > LINE else [line]))


def _read_pdf(full: str) -> str:
    from pypdf import PdfReader
    pdf = PdfReader(full)
    if pdf.is_encrypted and not pdf.decrypt(""):
        raise DocumentError("it is locked with a password")
    total = len(pdf.pages)
    pages, scanned, unread = [], 0, 0
    for number in range(1, min(total, MAX_PAGES) + 1):
        text = (pdf.pages[number - 1].extract_text() or "").strip()
        if len(text) < 10:
            scanned += 1
            seen = _read_image(_page_image(full, number)) if scanned <= MAX_SCANNED else None
            if seen:
                text = seen
            elif not text:
                unread += 1
                text = "(no readable text on this page)"
        pages.append(f"[Page {number} of {total}]\n{text}")
    if unread == len(pages):
        raise DocumentError("its pages are pictures with no text Shadow can read")
    if total > MAX_PAGES:
        pages.append(f"[Only the first {MAX_PAGES} of {total} pages were read]")
    return "\n\n".join(pages)


def _page_image(full: str, number: int):
    """A PDF page as a picture, for a scan. None off the Mac."""
    try:
        import Quartz
        from Foundation import NSURL
    except ImportError:
        return None
    from PIL import Image
    page = Quartz.CGPDFDocumentGetPage(Quartz.CGPDFDocumentCreateWithURL(NSURL.fileURLWithPath_(full)), number)
    if page is None:
        return None
    size = Quartz.CGPDFPageGetBoxRect(page, Quartz.kCGPDFCropBox).size
    wide, high = size.width, size.height
    if Quartz.CGPDFPageGetRotationAngle(page) % 180:
        wide, high = high, wide
    scale = 2200 / max(wide, high, 1)
    width, height = max(1, round(wide * scale)), max(1, round(high * scale))
    context = Quartz.CGBitmapContextCreate(None, width, height, 8, width * 4, Quartz.CGColorSpaceCreateDeviceRGB(),
                                           Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextSetRGBFillColor(context, 1, 1, 1, 1)
    Quartz.CGContextFillRect(context, Quartz.CGRectMake(0, 0, width, height))
    Quartz.CGContextScaleCTM(context, scale, scale)
    Quartz.CGContextConcatCTM(context, Quartz.CGPDFPageGetDrawingTransform(
        page, Quartz.kCGPDFCropBox, Quartz.CGRectMake(0, 0, wide, high), 0, True))
    Quartz.CGContextDrawPDFPage(context, page)
    image = Quartz.CGBitmapContextCreateImage(context)
    data = bytes(Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(image)))
    return Image.frombytes("RGBA", (width, height), data, "raw", "RGBA", Quartz.CGImageGetBytesPerRow(image))


def _read_image(image) -> str | None:
    from tools import video
    return "\n".join(video.read_text(image, limit=400) or []) or None if image is not None else None


def _read_picture(full: str) -> str:
    from PIL import Image, ImageOps
    with Image.open(full) as image:
        image = ImageOps.exif_transpose(image)
        text = _read_image(image)
        size = f"{image.width} x {image.height}"
    return (f"[A picture, {size}. Its text:]\n{text}" if text else
            f"[A picture, {size}, with no text Shadow could read. To ask what it shows, the user can attach it "
            "in the chat as a photo.]")


def _read_old(full: str) -> str:
    if sys.platform != "darwin":
        raise DocumentError("this older format can only be read on a Mac. Save it as .docx or .pdf")
    done = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", full], capture_output=True, timeout=60)
    if done.returncode:
        raise DocumentError(done.stderr.decode(errors="replace").strip() or "the Mac couldn't convert it")
    return done.stdout.decode("utf-8", errors="replace")


def _part(archive: zipfile.ZipFile, name: str):
    if archive.getinfo(name).file_size > MAX_PART:
        raise DocumentError("it unpacks to far more than a normal document")
    return ElementTree.fromstring(archive.read(name))


def _tag(node) -> str:
    return node.tag.rsplit("}", 1)[-1]


def _attr(node, name: str) -> str | None:
    return next((v for k, v in node.attrib.items() if k.rsplit("}", 1)[-1] == name), None)


def _words(node) -> str:
    out = []
    for n in node.iter():
        kind = _tag(n)
        if kind == "t":
            out.append(n.text or "")
        elif kind == "tab" and not n.attrib:
            out.append("\t")
        elif kind in ("br", "cr"):
            out.append("\n")
    return "".join(out).strip()


def _table(node) -> list[str]:
    return [" | ".join(_words(cell).replace("\n", " ") for cell in row if _tag(cell) == "tc")
            for row in node if _tag(row) == "tr"]


def _read_docx(full: str) -> str:
    with zipfile.ZipFile(full) as archive:
        body = next(n for n in _part(archive, "word/document.xml") if _tag(n) == "body")
    lines = []

    def walk(parent):
        for node in parent:
            kind = _tag(node)
            if kind == "tbl":
                lines.extend([*_table(node), ""])
            elif kind == "p":
                text = _words(node)
                style = next((_attr(n, "val") or "" for n in node.iter() if _tag(n) == "pStyle"), "")
                level = re.fullmatch(r"Heading(\d)", style)
                if text and level:
                    text = "#" * int(level[1]) + " " + text
                elif text and any(_tag(n) == "numPr" for n in node.iter()):
                    text = "- " + text
                elif text.startswith("•"):
                    text = "- " + text[1:].strip()
                if text:
                    lines.append(text)
            elif kind in ("sdt", "sdtContent"):
                walk(node)

    walk(body)
    return "\n".join(lines) or "(this document has no text)"


def _read_pptx(full: str) -> str:
    with zipfile.ZipFile(full) as archive:
        slides = sorted((int(m[1]), m[0]) for n in archive.namelist() if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", n)))
        out = []
        for place, (_, name) in enumerate(slides, start=1):
            slide = _part(archive, name)
            lines = [_words(n) for n in slide.iter() if _tag(n) == "p"]
            out.append(f"[Slide {place} of {len(slides)}]\n" + "\n".join(line for line in lines if line))
    return "\n\n".join(out) or "(no slides)"


DATE_FORMATS = {*range(14, 23), *range(45, 48)}


def _date_styles(archive: zipfile.ZipFile) -> set[int]:
    if "xl/styles.xml" not in archive.namelist():
        return set()
    styles = _part(archive, "xl/styles.xml")
    dated = set(DATE_FORMATS)
    for n in styles.iter():
        if _tag(n) == "numFmt" and re.search(r"[ymdhs]", re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", n.get("formatCode", "")), re.I):
            dated.add(int(n.get("numFmtId", 0)))
    formats = next((n for n in styles if _tag(n) == "cellXfs"), [])
    return {i for i, n in enumerate(formats) if int(n.get("numFmtId", 0)) in dated}


def _as_date(value: str) -> str:
    try:
        when = datetime(1899, 12, 30) + timedelta(days=float(value))
    except (ValueError, OverflowError):
        return value
    if float(value) < 1:
        return when.strftime("%H:%M")
    return when.strftime("%Y-%m-%d" if when.time() == datetime.min.time() else "%Y-%m-%d %H:%M")


def _column(ref: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]*", ref)[0]:
        number = number * 26 + ord(letter) - 64
    return max(0, number - 1)


def _cell(node, shared: list[str], dates: set[int]) -> str:
    kind = node.get("t")
    if kind == "inlineStr":
        return _words(node)
    value = next((n.text or "" for n in node if _tag(n) == "v"), "")
    if kind == "s" and value:
        return shared[int(value)]
    if kind == "b":
        return "TRUE" if value == "1" else "FALSE"
    if kind is None and value and int(node.get("s", 0)) in dates:
        return _as_date(value)
    return value


def xlsx_rows(full: str, limit: int | None = None):
    """(sheet name, rows of cells, how many rows the sheet has) for each sheet."""
    with zipfile.ZipFile(full) as archive:
        names = archive.namelist()
        shared = ([_words(n) for n in _part(archive, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else [])
        dates = _date_styles(archive)
        targets = {n.get("Id"): n.get("Target", "") for n in _part(archive, "xl/_rels/workbook.xml.rels")}
        for sheet in (n for n in _part(archive, "xl/workbook.xml").iter() if _tag(n) == "sheet"):
            target = targets.get(_attr(sheet, "id"), "").lstrip("/")
            target = target if target.startswith("xl/") else f"xl/{target}"
            if target not in names:
                continue
            rows = [n for n in _part(archive, target).iter() if _tag(n) == "row"]
            kept = []
            for row in rows[:limit]:
                cells: list[str] = []
                for cell in row:
                    at = min(_column(cell.get("r", "")) if cell.get("r") else len(cells), 500)
                    cells += [""] * (at - len(cells))
                    cells.append(_cell(cell, shared, dates).replace("\n", " "))
                if any(cells):
                    kept.append(cells)
            yield sheet.get("name"), kept, len(rows)


def _read_xlsx(full: str) -> str:
    out = []
    for name, rows, total in xlsx_rows(full, MAX_ROWS):
        lines = [" | ".join(cells) for cells in rows]
        if total > MAX_ROWS:
            lines.append(f"[Only the first {MAX_ROWS} of {total} rows were read]")
        out.append(f"[Sheet: {name}]\n" + ("\n".join(lines) or "(empty)"))
    return "\n\n".join(out) or "(no sheets)"


# --- writing ---------------------------------------------------------------

INLINE = re.compile(r"\*\*(?P<bold>.+?)\*\*|(?<![\w*])\*(?P<italic>[^*\s][^*]*)\*(?![\w*])|`(?P<code>[^`]+)`"
                    r"|\[(?P<label>[^\]]+)\]\((?P<link>[^)\s]+)\)")
SIZES = {1: 40, 2: 30, 3: 25}  # half-points


def _runs(text: str) -> list[tuple[str, str]]:
    out, at = [], 0
    for m in INLINE.finditer(text):
        if m.start() > at:
            out.append(("", text[at:m.start()]))
        if m["label"]:
            out.append(("", m["label"] if m["label"] == m["link"] else f"{m['label']} ({m['link']})"))
        else:
            out.append((m.lastgroup, m[m.lastgroup]))
        at = m.end()
    if at < len(text):
        out.append(("", text[at:]))
    return out


def _row(line: str) -> list[str]:
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().removeprefix("|").removesuffix("|"))]


def _is_rule_row(line: str) -> bool:
    return bool(re.fullmatch(r"\s*\|?[\s:|-]*-[\s:|-]*\|?\s*", line)) and "|" in line


def blocks(markdown: str) -> list[tuple[str, object, int]]:
    """(kind, content, level) for the markdown Shadow's models actually write."""
    lines, out, i = markdown.replace("\r\n", "\n").split("\n"), [], 0
    joining = False
    while i < len(lines):
        line = lines[i]
        i += 1
        text = line.strip()
        if text.startswith("```"):
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append(("code", code, 0))
        elif i < len(lines) and "|" in text and _is_rule_row(lines[i]):
            rows = [_row(text)]
            i += 1
            while i < len(lines) and "|" in lines[i]:
                rows.append(_row(lines[i]))
                i += 1
            out.append(("table", rows, 0))
        elif not text or re.fullmatch(r"([-*_])\1{2,}", text):
            joining = False
            continue
        elif m := re.match(r"(#{1,6})\s+(.*)", text):
            out.append(("heading", m[2].rstrip("# "), min(len(m[1]), 3)))
        elif m := re.match(r"([-*+]|\d+[.)])\s+(.*)", text):
            mark = "•" if m[1] in "-*+" else m[1]
            out.append(("item", (mark, m[2]), (len(line) - len(line.lstrip())) // 2))
        elif joining:
            out[-1] = ("text", f"{out[-1][1]} {text}", 0)
        else:
            out.append(("text", text.removeprefix("> "), 0))
        joining = bool(out) and out[-1][0] == "text"
    return out


def _clean(text: str) -> str:
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text))


def _run_xml(text: str, style: str = "", size: int = 22) -> str:
    font = "Menlo" if style == "code" else "Helvetica Neue"
    marks = {"bold": "<w:b/>", "italic": "<w:i/>"}.get(style, "")
    return (f'<w:r><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}"/>{marks}<w:sz w:val="{size}"/></w:rPr>'
            f'<w:t xml:space="preserve">{_clean(text)}</w:t></w:r>')


def _paragraph(runs: str, properties: str = '<w:spacing w:after="140" w:line="288" w:lineRule="auto"/>') -> str:
    return f"<w:p><w:pPr>{properties}</w:pPr>{runs}</w:p>"


def _block_xml(kind: str, content, level: int) -> str:
    if kind == "heading":
        size = SIZES[level]
        runs = "".join(_run_xml(t, "bold", size) for _, t in _runs(content))
        return _paragraph(runs, f'<w:pStyle w:val="Heading{level}"/><w:keepNext/><w:spacing w:before="260" w:after="120"/>')
    if kind == "item":
        mark, text = content
        left = 400 + 360 * min(level, 4)
        runs = _run_xml(mark) + "<w:r><w:tab/></w:r>" + "".join(_run_xml(t, s) for s, t in _runs(text))
        return _paragraph(runs, f'<w:tabs><w:tab w:val="left" w:pos="{left}"/></w:tabs><w:spacing w:after="80" w:line="276" '
                                f'w:lineRule="auto"/><w:ind w:left="{left}" w:hanging="320"/>')
    if kind == "code":
        return "".join(_paragraph(_run_xml(line or " ", "code", 18), '<w:spacing w:after="0"/><w:ind w:left="240"/>')
                       for line in content) + _paragraph("")
    if kind == "table":
        columns = max(len(r) for r in content)
        width = 9600 // columns
        edges = "".join(f'<w:{e} w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
                        for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
        rows = ""
        for n, row in enumerate(content):
            cells = "".join(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
                + _paragraph("".join(_run_xml(t, "bold" if n == 0 else s, 20) for s, t in _runs(cell)), '<w:spacing w:before="40" w:after="40"/>')
                + "</w:tc>" for cell in row + [""] * (columns - len(row)))
            rows += f"<w:tr>{cells}</w:tr>"
        grid = f'<w:gridCol w:w="{width}"/>' * columns
        return (f'<w:tbl><w:tblPr><w:tblW w:w="9600" w:type="dxa"/><w:tblBorders>{edges}</w:tblBorders></w:tblPr>'
                f"<w:tblGrid>{grid}</w:tblGrid>{rows}</w:tbl>" + _paragraph(""))
    return _paragraph("".join(_run_xml(t, s) for s, t in _runs(content)))


OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
# Word and Excel replace this with their own name when someone saves the file.
APP = f'{XML}<Properties xmlns="{OFFICE}/extended-properties"><Application>Shadow</Application></Properties>'


def _package(main: str, kind: str, parts: dict[str, tuple[str, str]], related: dict[str, tuple[str, str]]) -> bytes:
    """An Office file: parts as {path: (content type, xml)}, related as {id: (relationship, target)}."""
    overrides = "".join(f'<Override PartName="/{p}" ContentType="application/vnd.openxmlformats-officedocument.{t}+xml"/>'
                        for p, (t, _) in {**parts, "docProps/app.xml": ("extended-properties", "")}.items())
    folder, name = main.split("/")

    def rels(entries):
        return (f'{XML}<Relationships xmlns="{PACKAGE}/relationships">' + "".join(
            f'<Relationship Id="{i}" Type="{OFFICE}/relationships/{t}" Target="{target}"/>' for i, (t, target) in entries.items())
            + "</Relationships>")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{XML}<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" '
                   f'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" '
                   f'ContentType="application/xml"/>{overrides}</Types>')
        z.writestr("_rels/.rels", rels({"rId1": ("officeDocument", main), "rId2": ("extended-properties", "docProps/app.xml")}))
        z.writestr("docProps/app.xml", APP)
        z.writestr(f"{folder}/_rels/{name}.rels", rels(related))
        for path, (_, xml) in parts.items():
            z.writestr(path, XML + xml)
    return out.getvalue()


def docx(markdown: str) -> bytes:
    space = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(_block_xml(*b) for b in blocks(markdown)) or _paragraph("")
    headings = "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/><w:basedOn w:val="Normal"/>'
        f'<w:pPr><w:outlineLvl w:val="{n - 1}"/></w:pPr><w:rPr><w:b/><w:sz w:val="{size}"/></w:rPr></w:style>'
        for n, size in SIZES.items())
    return _package("word/document.xml", "word", {
        "word/document.xml": ("wordprocessingml.document.main",
                              f'<w:document {space}><w:body>{body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                              '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" '
                              'w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>'),
        "word/styles.xml": ("wordprocessingml.styles",
                            f'<w:styles {space}><w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
                            f'<w:name w:val="Normal"/><w:rPr><w:sz w:val="22"/></w:rPr></w:style>{headings}</w:styles>'),
    }, {"rId1": ("styles", "styles.xml")})


def pdf(markdown: str) -> bytes:
    """Laid out by the Mac's own text system from the Word version, on A4."""
    if sys.platform != "darwin":
        raise DocumentError("Shadow can make a PDF only on a Mac for now. Write a .docx instead and save it as a PDF")
    import AppKit
    import Quartz
    from Foundation import NSData, NSMakeRect, NSMakeSize, NSMutableData
    source = docx(markdown)
    text, _, error = AppKit.NSAttributedString.alloc().initWithData_options_documentAttributes_error_(
        NSData.dataWithBytes_length_(source, len(source)),
        {AppKit.NSDocumentTypeDocumentOption: AppKit.NSOfficeOpenXMLTextDocumentType}, None, None)
    if text is None:
        raise DocumentError(f"the Mac couldn't lay it out ({error})")
    storage = AppKit.NSTextStorage.alloc().initWithAttributedString_(text)
    # The Mac's Word import drops the hanging indent a wrapped list line needs.
    for item in re.finditer(r"^(?:•|\d+[.)])\t.*$", storage.string(), re.M):
        # NSString counts in UTF-16, so an emoji before this point is two.
        start, length = (len(s.encode("utf-16-le")) // 2 for s in (storage.string()[:item.start()], item[0]))
        style, _ = storage.attribute_atIndex_effectiveRange_(AppKit.NSParagraphStyleAttributeName, start, None)
        style = (style or AppKit.NSParagraphStyle.defaultParagraphStyle()).mutableCopy()
        at = min(style.firstLineHeadIndent(), style.headIndent())
        style.setFirstLineHeadIndent_(at)
        style.setHeadIndent_(at + 20)
        style.setTabStops_([AppKit.NSTextTab.alloc().initWithTextAlignment_location_options_(
            AppKit.NSTextAlignmentLeft, at + 20, {})])
        storage.addAttribute_value_range_(AppKit.NSParagraphStyleAttributeName, style, (start, length))
    layout = AppKit.NSLayoutManager.alloc().init()
    storage.addLayoutManager_(layout)
    wide, high, margin = 595, 842, 57
    out = NSMutableData.data()
    context = Quartz.CGPDFContextCreate(Quartz.CGDataConsumerCreateWithCFData(out), NSMakeRect(0, 0, wide, high),
                                        {Quartz.kCGPDFContextCreator: "Shadow"})
    done = 0
    while True:
        box = AppKit.NSTextContainer.alloc().initWithContainerSize_(NSMakeSize(wide - 2 * margin, high - 2 * margin))
        box.setLineFragmentPadding_(0)
        layout.addTextContainer_(box)
        glyphs = layout.glyphRangeForTextContainer_(box)
        if done and not glyphs.length:
            break
        Quartz.CGPDFContextBeginPage(context, None)
        Quartz.CGContextTranslateCTM(context, 0, high)
        Quartz.CGContextScaleCTM(context, 1, -1)
        AppKit.NSGraphicsContext.saveGraphicsState()
        AppKit.NSGraphicsContext.setCurrentContext_(
            AppKit.NSGraphicsContext.graphicsContextWithCGContext_flipped_(context, True))
        layout.drawBackgroundForGlyphRange_atPoint_(glyphs, (margin, margin))
        layout.drawGlyphsForGlyphRange_atPoint_(glyphs, (margin, margin))
        AppKit.NSGraphicsContext.restoreGraphicsState()
        Quartz.CGPDFContextEndPage(context)
        done += glyphs.length
        if done >= layout.numberOfGlyphs() or not glyphs.length:
            break
    Quartz.CGPDFContextClose(context)
    return bytes(out)


def _rows(content: str) -> list[list[str]]:
    lines = [line for line in content.strip().splitlines() if not line.strip().startswith("```")]
    if lines and lines[0].strip().startswith("|"):
        return [_row(line) for line in lines if "|" in line and not _is_rule_row(line)]
    return list(csv.reader(lines, delimiter="\t" if lines and "\t" in lines[0] else ",", skipinitialspace=True))


def _letters(column: int) -> str:
    out = ""
    column += 1
    while column:
        column, rest = divmod(column - 1, 26)
        out = chr(65 + rest) + out
    return out


def xlsx(content: str) -> bytes:
    """One sheet from CSV or a markdown table. Numbers go in as numbers, but
    0091 or a phone number stays text. Nothing becomes a formula."""
    rows = ""
    for r, row in enumerate(_rows(content), start=1):
        cells = ""
        for c, value in enumerate(row):
            at = f'r="{_letters(c)}{r}"' + (' s="1"' if r == 1 else "")
            if re.fullmatch(r"-?(0|[1-9]\d{0,14})(\.\d+)?", value.strip()):
                cells += f"<c {at}><v>{value.strip()}</v></c>"
            elif value:
                cells += f'<c {at} t="inlineStr"><is><t xml:space="preserve">{_clean(value)}</t></is></c>'
        rows += f'<row r="{r}">{cells}</row>'
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    fill = '<fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    return _package("xl/workbook.xml", "xl", {
        "xl/workbook.xml": ("spreadsheetml.sheet.main",
                            f'<workbook {space} xmlns:r="{OFFICE}/relationships"><sheets>'
                            '<sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'),
        "xl/worksheets/sheet1.xml": ("spreadsheetml.worksheet",
                                     f'<worksheet {space}><sheetFormatPr defaultColWidth="18" defaultRowHeight="15"/>'
                                     f"<sheetData>{rows}</sheetData></worksheet>"),
        "xl/styles.xml": ("spreadsheetml.styles",
                          f'<styleSheet {space}><fonts count="2"><font><sz val="11"/></font><font><b/><sz val="11"/></font></fonts>'
                          f'<fills count="2">{fill}</fills><borders count="1"><border/></borders>'
                          '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/>'
                          '<xf fontId="1" applyFont="1"/></cellXfs></styleSheet>'),
    }, {"rId1": ("worksheet", "worksheets/sheet1.xml"), "rId2": ("styles", "styles.xml")})


def make(path: str, content: str) -> bytes:
    return {".docx": docx, ".pdf": pdf, ".xlsx": xlsx}[extension(path)](content)


def made_by_shadow(full: str) -> bool:
    """Whether writing it again loses nothing: a file someone else made, or has
    since saved in Word, holds layout and pictures Shadow can't write back."""
    try:
        if extension(full) == ".pdf":
            from pypdf import PdfReader
            return (PdfReader(full).metadata or {}).get("/Creator") == "Shadow"
        with zipfile.ZipFile(full) as archive:
            return b"<Application>Shadow</Application>" in archive.read("docProps/app.xml")
    except Exception as e:
        print(f"[documents] couldn't tell who made {os.path.basename(full)}: {type(e).__name__}")
        return False
