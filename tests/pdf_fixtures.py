"""PDF files built inside tests, so no binary fixtures are committed."""

from pathlib import Path

import pypdfium2 as pdfium
import typst
from PIL import Image, ImageDraw

PREAMBLE = """#set page(width: {width}pt, height: {height}pt, margin: 30pt)
#set text(lang: "tr", size: 10pt)
#set par(justify: true)
"""


def typst_pdf(tmp_path: Path, body: str, name: str = "doc", width=300, height=400) -> Path:
    source = tmp_path / f"{name}.typ"
    source.write_text(PREAMBLE.format(width=width, height=height) + body, encoding="utf-8")
    target = tmp_path / f"{name}.pdf"
    typst.compile(str(source), output=str(target))
    return target


def rotated_copy(source: Path, degrees: int) -> Path:
    return _edited_copy(source, f"rot{degrees}", lambda page: page.set_rotation(degrees))


def cropped_copy(source: Path, box: tuple[float, float, float, float]) -> Path:
    return _edited_copy(source, "crop", lambda page: page.set_cropbox(*box))


def _edited_copy(source: Path, suffix: str, edit) -> Path:
    target = source.with_name(f"{source.stem}-{suffix}.pdf")
    document = pdfium.PdfDocument(source)
    for page in document:
        edit(page)
    document.save(target)
    document.close()
    return target


def image_pdf(tmp_path: Path) -> Path:
    """A page that is only a picture, like a scanner would produce."""
    image = Image.new("RGB", (600, 800), "white")
    ImageDraw.Draw(image).rectangle((60, 60, 540, 120), fill="black")
    target = tmp_path / "scan.pdf"
    image.save(target, "PDF")
    return target


def encrypted_pdf(tmp_path: Path) -> Path:
    """A file that declares password protection, so no empty password can open it."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>",
        b"<< /Filter /Standard /V 1 /R 2 /P -4 /O <%s> /U <%s> >>" % (b"ab" * 32, b"cd" * 32),
    ]
    body = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    xref = len(body)
    body += b"xref\n0 5\n0000000000 65535 f \n"
    body += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    body += b"trailer\n<< /Size 5 /Root 1 0 R /Encrypt 4 0 R /ID [<00> <00>] >>\n"
    body += b"startxref\n%d\n%%%%EOF\n" % xref
    target = tmp_path / "locked.pdf"
    target.write_bytes(bytes(body))
    return target
