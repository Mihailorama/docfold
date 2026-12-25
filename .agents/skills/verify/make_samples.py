"""Write verify inputs into argv[1]: text, scan, encrypted, empty, corrupt, huge PDFs, odd text."""

import pathlib
import sys

import pymupdf

out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
BODY = "Total due for services rendered: 1000.00 EUR, Ünïcödé café"

doc = pymupdf.open()
for title in ["Invoice No. 1", "continued, page 2 of 2", "Act No. 2", "UPD No. 3"]:
    page = doc.new_page()
    page.insert_text((72, 72), title, fontsize=18)
    page.insert_text((72, 120), BODY)
doc.save(out / "text.pdf")

scan = pymupdf.open()  # same pages as images, no text layer
for page in pymupdf.open(out / "text.pdf"):
    image_page = scan.new_page(width=page.rect.width, height=page.rect.height)
    image_page.insert_image(image_page.rect, pixmap=page.get_pixmap(dpi=100))
scan.save(out / "scan.pdf")

pymupdf.open(out / "text.pdf").save(
    out / "encrypted.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o"
)
(out / "empty.pdf").write_bytes(b"")
(out / "corrupt.pdf").write_bytes(b"%PDF-1.7\n garbage")
(out / "fake.pdf").write_bytes(b"PK\x03\x04 not a pdf")

big = pymupdf.open()
for i in range(400):
    big.new_page().insert_text((72, 72), f"page {i}")
big.save(out / "big.pdf")

(out / "odd.txt").write_text("مرحبا שלום 你好 😀\n" * 3, encoding="utf-8")
(out / "cp1251.txt").write_bytes("Счёт-фактура № 1".encode("cp1251"))
print(sorted(p.name for p in out.iterdir()))
