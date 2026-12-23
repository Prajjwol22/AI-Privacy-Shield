"""Extract plain text, never return an original document or its metadata."""

import io
import platform
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from .engine import validate_text, MAX_TEXT

MAX_BYTES = 5 * 1024 * 1024
MAX_EXPANDED = 25 * 1024 * 1024
MAX_PAGES = 100
ALLOWED = {".txt", ".pdf", ".docx", ".csv"}


def extract_document(name: str, data: bytes) -> str:
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED or not data or len(data) > MAX_BYTES:
        raise ValueError("Unsupported, empty or oversized file (5 MB max).")
    if suffix in {".txt", ".csv"}:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            raise ValueError("Use UTF-8 text.") from None
        validate_text(text)
        return text
    # Separate process with wall-clock timeout; not a hardened OS sandbox.
    try:
        result = subprocess.run(
            [sys.executable, "-m", "privacyshield.documents", suffix],
            input=data,
            capture_output=True,
            timeout=20,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Extraction timed out.") from None
    if result.returncode or len(result.stdout) > MAX_TEXT * 4:
        raise ValueError("Cannot safely extract this document; paste its text instead.")
    try:
        text = result.stdout.decode("utf-8")
    except UnicodeError:
        raise ValueError("Cannot safely decode extracted text.") from None
    validate_text(text)
    if not text.strip():
        raise ValueError("No readable text; OCR is not supported.")
    return text


def _extract(suffix, data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Size")
    chunks = []
    length = 0
    if suffix == ".pdf":
        from pypdf import PdfReader

        if not data.startswith(b"%PDF-"):
            raise ValueError("Signature")
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
            raise ValueError("Unsupported PDF")
        for page in reader.pages:
            text = page.extract_text() or ""
            if not text.strip():
                raise ValueError("Page has no readable text")
            chunks.append(text)
            length += len(text) + 1
            if length > MAX_TEXT:
                raise ValueError("Text limit")
    elif suffix == ".docx":
        from lxml import etree

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 500 or sum(m.file_size for m in members) > MAX_EXPANDED:
                raise ValueError("Archive limit")
            names = set()
            for member in members:
                path = PurePosixPath(member.filename)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in member.filename
                    or member.flag_bits & 1
                    or member.filename in names
                ):
                    raise ValueError("Unsafe archive")
                names.add(member.filename)
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                raise ValueError("Not a Word document")
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            for name in sorted(names, key=lambda n: (n != "word/document.xml", n)):
                if not (
                    name == "word/document.xml"
                    or name.startswith(
                        (
                            "word/header",
                            "word/footer",
                            "word/comments",
                            "word/footnotes",
                            "word/endnotes",
                        )
                    )
                    and name.endswith(".xml")
                ):
                    continue
                parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
                root = etree.fromstring(archive.read(name), parser)
                if root.getroottree().docinfo.doctype:
                    raise ValueError("DTD not allowed")
                for para in root.xpath("//w:p", namespaces=ns):
                    chunks.append(
                        "".join(para.xpath(".//w:t/text() | .//w:delText/text()", namespaces=ns))
                    )
                    length += len(chunks[-1]) + 1
                    if length > MAX_TEXT:
                        raise ValueError("Text limit")
    else:
        raise ValueError("Unsupported type")
    text = "\n".join(chunks)
    validate_text(text)
    return text


def _lower_limit(resource, name, desired):
    kind = getattr(resource, name)
    soft, hard = resource.getrlimit(kind)
    target = min([desired] + [n for n in (soft, hard) if n != resource.RLIM_INFINITY])
    resource.setrlimit(kind, (target, target))
    return target


def _worker_limits(resource, system):
    _lower_limit(resource, "RLIMIT_CPU", 15)
    try:
        _lower_limit(resource, "RLIMIT_AS", 768 * 1024 * 1024)
    except (ValueError, OSError):
        if system != "Darwin":
            raise
        # macOS may reject RLIMIT_AS even with a clamped limit. No equivalent
        # reliably enforced RSS cap is assumed. CPU/wall-clock and input caps
        # remain. Use only trusted documents; not a hardened parser sandbox.
        return False
    return True


def _windows_limits(job_api, process):
    """Constrain the parser before it reads any input. Keep the handle alive."""
    # pywin32 requires a string for the job name. Use a fresh name per worker.
    job = job_api.CreateJobObject(None, "PrivacyShield-" + uuid.uuid4().hex)
    kind = job_api.JobObjectExtendedLimitInformation
    info = job_api.QueryInformationJobObject(job, kind)
    basic = info["BasicLimitInformation"]
    basic["LimitFlags"] |= (
        job_api.JOB_OBJECT_LIMIT_PROCESS_MEMORY | job_api.JOB_OBJECT_LIMIT_PROCESS_TIME
    )
    basic["PerProcessUserTimeLimit"] = 15 * 10_000_000  # 100 ns ticks
    info["ProcessMemoryLimit"] = 768 * 1024 * 1024
    job_api.SetInformationJobObject(job, kind, info)
    job_api.AssignProcessToJobObject(job, process)
    return job


def _configure_worker():
    if sys.platform == "win32":
        import win32api
        import win32job

        return _windows_limits(win32job, win32api.GetCurrentProcess())
    import resource

    return _worker_limits(resource, platform.system())


if __name__ == "__main__":
    try:
        worker_guard = _configure_worker()
        sys.stdout.buffer.write(
            _extract(sys.argv[1], sys.stdin.buffer.read(MAX_BYTES + 1)).encode("utf-8")
        )
    except Exception:
        sys.exit(1)
