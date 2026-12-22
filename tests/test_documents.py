import io
import unittest
import zipfile
from privacyshield.documents import extract_document, MAX_BYTES, _extract
from pypdf import PdfWriter
from lxml import etree

CONTENT = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>a@example.org</w:t></w:r></w:p></w:body></w:document>'


def docx(extra=None, content=CONTENT):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", content)
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return stream.getvalue()


class Documents(unittest.TestCase):
    def test_txt(self):
        self.assertEqual(extract_document("file.txt", b"a@example.org"), "a@example.org")

    def test_utf8_bom(self):
        self.assertEqual(extract_document("file.csv", b"\xef\xbb\xbfhello"), "hello")

    def test_invalid_utf8(self):
        with self.assertRaises(ValueError):
            extract_document("file.txt", b"\xff")

    def test_binary(self):
        with self.assertRaises(ValueError):
            extract_document("file.txt", b"\x00")

    def test_size(self):
        with self.assertRaises(ValueError):
            extract_document("file.txt", b"x" * (MAX_BYTES + 1))

    def test_unsupported_type(self):
        with self.assertRaises(ValueError):
            extract_document("file.exe", b"hello")

    def test_docx_worker(self):
        self.assertEqual(extract_document("file.docx", docx()), "a@example.org")

    def test_docx_header(self):
        header = CONTENT.replace(b"a@example.org", b"header@example.org")
        self.assertIn(
            "header@example.org", extract_document("file.docx", docx({"word/header1.xml": header}))
        )

    def test_docx_path(self):
        with self.assertRaises(ValueError):
            extract_document("file.docx", docx({"../evil": "x"}))

    def test_docx_dtd(self):
        with self.assertRaises(ValueError):
            extract_document(
                "file.docx",
                docx(content=b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>' + CONTENT),
            )

    def test_docx_expanded_limit(self):
        with self.assertRaises(ValueError):
            extract_document("file.docx", docx({"word/media/large": b"x" * (26 * 1024 * 1024)}))

    def test_bad_pdf(self):
        with self.assertRaises(ValueError):
            extract_document("file.pdf", b"not a PDF")

    def test_pdf_text(self):
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

        w = PdfWriter()
        page = w.add_blank_page(width=200, height=200)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(font)})}
        )
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 10 100 Td (a@example.org) Tj ET")
        page[NameObject("/Contents")] = w._add_object(content)
        buf = io.BytesIO()
        w.write(buf)
        self.assertIn("a@example.org", extract_document("file.pdf", buf.getvalue()))

    def test_pdf_blank(self):
        w = PdfWriter()
        w.add_blank_page(100, 100)
        buf = io.BytesIO()
        w.write(buf)
        with self.assertRaises(ValueError):
            extract_document("file.pdf", buf.getvalue())

    def test_pdf_encrypted(self):
        w = PdfWriter()
        w.add_blank_page(100, 100)
        w.encrypt("demo")
        buf = io.BytesIO()
        w.write(buf)
        with self.assertRaises(ValueError):
            extract_document("file.pdf", buf.getvalue())

    def test_end_to_end_document(self):
        from privacyshield.engine import (
            detect_sensitive,
            CATEGORY_LABELS,
            RulesOnly,
            protect_text,
            restore_text,
        )

        text = extract_document("file.docx", docx())
        spans = detect_sensitive(text, dict.fromkeys(CATEGORY_LABELS, True), RulesOnly())
        out, mapping = protect_text(text, spans, reversible=True)
        self.assertNotIn("a@example.org", out)
        self.assertEqual(restore_text(out, mapping), text)
