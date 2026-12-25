"""Shadow read a PDF or Word file as raw bytes, and write_file("report.docx")
saved plain text under a Word name, which Word refuses to open."""
import io
import sys
import zipfile

import pytest

from config import get_workspace
from tools import documents, files

mac = pytest.mark.skipif(sys.platform != "darwin", reason="uses the Mac's text system")
REPORT = """# Lenses

A **convex** lens *bends* light inwards, see [NCERT](https://ncert.nic.in).

- First point
- Second & <third>

1. Step one

| Lens | Power |
|---|---|
| Convex | 2.5 |
| Concave | -1 |

```
f = 1 / p
```
"""


@pytest.fixture
def workspace(tmp_path):
    import settings
    folder = tmp_path / "space"
    folder.mkdir()
    settings.update_settings({"workspace": str(folder)})
    return folder


def zipped(path, parts):
    with zipfile.ZipFile(path, "w") as z:
        for name, text in parts.items():
            z.writestr(name, text)


def test_a_word_file_is_real_and_reads_back(workspace):
    assert files.write_file("notes/report.docx", REPORT).startswith("Wrote notes/report.docx, a real Word document")
    text = files.read_file("notes/report.docx")
    assert "# Lenses" in text and "convex" in text and "Second & <third>" in text
    assert "Convex | 2.5" in text and "f = 1 / p" in text
    assert "**" not in text and "NCERT (https://ncert.nic.in)" in text


def test_a_spreadsheet_keeps_numbers_as_numbers_and_never_makes_a_formula(workspace):
    files.write_file("marks.xlsx", 'Name,Marks,Phone\n"Rao, A",91.5,09812345678\nMeera,88,=1+1\n')
    text = files.read_file("marks.xlsx")
    assert "[Sheet: Sheet1]" in text and "Rao, A | 91.5 | 09812345678" in text and "Meera | 88 | =1+1" in text
    with zipfile.ZipFile(workspace / "marks.xlsx") as z:
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
    assert "<v>91.5</v>" in sheet and "<v>09812345678" not in sheet and "<f>" not in sheet


@mac
def test_a_pdf_is_real_has_pages_and_reads_back(workspace):
    files.write_file("report.pdf", REPORT + "\n\n" + "\n\n".join(f"Paragraph {n} about light and glass." for n in range(120)))
    data = (workspace / "report.pdf").read_bytes()
    assert data.startswith(b"%PDF")
    text = documents.read(str(workspace / "report.pdf"))
    assert "Lenses" in text and "Paragraph 119" in text and "[Page 2 of" in text


@mac
def test_a_scanned_page_is_read_by_the_mac(workspace):
    from PIL import Image, ImageDraw, ImageFont
    page = Image.new("RGB", (1200, 1600), "white")
    ImageDraw.Draw(page).text((100, 200), "Physics homework due Monday", fill="black", font=ImageFont.load_default(60))
    page.save(workspace / "scan.pdf")
    page.save(workspace / "photo.png")
    assert "Physics homework due Monday" in files.read_file("scan.pdf")
    assert "Physics homework due Monday" in files.read_file("photo.png")


def test_slides_and_dates_in_a_sheet(workspace):
    zipped(workspace / "talk.pptx", {f"ppt/slides/slide{n}.xml": f'<p:sld xmlns:p="p" xmlns:a="a"><a:p><a:r><a:t>Slide {n} words</a:t></a:r></a:p></p:sld>'
                                     for n in (10, 2, 1)})
    text = files.read_file("talk.pptx")
    assert text.index("Slide 2 words") < text.index("Slide 10 words") and "[Slide 3 of 3]" in text
    zipped(workspace / "dates.xlsx", {
        "xl/workbook.xml": '<workbook xmlns:r="r"><sheets><sheet name="Trip" r:id="a"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<R><Relationship Id="a" Target="worksheets/sheet1.xml"/></R>',
        "xl/styles.xml": '<s><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></s>',
        "xl/worksheets/sheet1.xml": '<w><sheetData><row><c r="A1" s="1"><v>46028</v></c><c r="C1"><v>450</v></c></row></sheetData></w>'})
    assert "2026-01-06 |  | 450" in files.read_file("dates.xlsx")


def test_a_file_someone_else_made_is_never_written_over(workspace):
    zipped(workspace / "essay.docx", {"word/document.xml": '<d><body><p><t>My essay</t></p></body></d>',
                                      "docProps/app.xml": "<Properties><Application>Microsoft Word</Application></Properties>"})
    before = (workspace / "essay.docx").read_bytes()
    out = files.write_file("essay.docx", "new")
    assert out.startswith("Error:") and "essay (Shadow).docx" in out
    assert files.edit_file("essay.docx", "My", "Your").startswith("Error:")
    assert (workspace / "essay.docx").read_bytes() == before
    files.write_file("mine.docx", "one")
    assert "previous version was kept" in files.write_file("mine.docx", "two")
    assert files.read_file("mine.docx") == "two"


def test_what_cant_be_read_or_made_says_why(workspace):
    (workspace / "broken.pdf").write_bytes(b"not a pdf")
    (workspace / "app.bin").write_bytes(b"\x00\x01\x02")
    for name in ("broken.pdf", "app.bin"):
        assert files.read_file(name).startswith("Error: couldn't read")
    for name in ("deck.pptx", "photo.png", "all.zip"):
        assert files.write_file(name, "x").startswith("Error: write_file can't make")
        assert not (workspace / name).exists()


def test_a_zip_bomb_is_refused(workspace, monkeypatch):
    monkeypatch.setattr(documents, "MAX_PART", 100)
    zipped(workspace / "big.docx", {"word/document.xml": "<d>" + " " * 500 + "</d>"})
    assert "unpacks to far more" in files.read_file("big.docx")


def test_search_and_find_look_inside_documents_and_find_folders(workspace):
    files.write_file("physics/week 1/optics.docx", "Total internal reflection needs a denser medium.")
    files.write_file("physics/plan.txt", "revise")
    assert "optics.docx:1:" in files.search_text("internal reflection")
    assert files.find_files("physics") == "physics/"
    assert files.find_files("optic") == "physics/week 1/optics.docx"
    assert files.find_files("*.txt") == "physics/plan.txt"
    listing = files.list_dir(".")
    assert "[dir ] physics  (2 files)" in listing and "[file] physics/week 1/optics.docx" in listing
    assert "is a folder" in files.read_file("physics")


def test_long_documents_are_read_in_parts(workspace):
    files.write_file("long.docx", "\n\n".join(f"Line {n} " + "word " * 30 for n in range(200)))
    first = files.read_file("long.docx")
    assert "start_line=" in first and len(first) < 9000
    assert "Line 150" in files.read_file("long.docx", start_line=151)
