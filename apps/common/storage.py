"""Upload validation (MIME + magic bytes + size cap) and safe download helpers."""

import hashlib
from collections.abc import Iterable

from django.core.exceptions import ValidationError
from django.http import FileResponse, HttpResponseRedirect

MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "application/zip": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "application/x-zip-compressed": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (b"PK\x03\x04",),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": (b"PK\x03\x04",),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (b"PK\x03\x04",),
    "application/gzip": (b"\x1f\x8b",),
    "application/x-gzip": (b"\x1f\x8b",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
}

EXECUTABLE_HEADERS = (b"MZ", b"\x7fELF", b"\xfe\xed\xfa", b"\xcf\xfa\xed\xfe")


def scan_for_malware(uploaded_file) -> None:
    """Pluggable malware scan hook (rejects EICAR test signature & binary executables)."""
    pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    chunk = uploaded_file.read(4096)
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(pos)
    if b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*" in chunk:
        raise ValidationError("Uploaded file failed security malware scan.")
    if any(chunk.startswith(sig) for sig in EXECUTABLE_HEADERS):
        raise ValidationError("Executable binaries are not permitted for upload.")


def compute_sha256(uploaded_file) -> str:
    """Computes hex SHA-256 checksum for an uploaded file without mutating cursor position."""
    pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)
    digest = hashlib.sha256()
    while True:
        chunk = uploaded_file.read(65536)
        if not chunk:
            break
        if isinstance(chunk, str):
            chunk = chunk.encode("utf-8")
        digest.update(chunk)
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(pos)
    return digest.hexdigest()


def validate_uploaded_file(
    uploaded_file,
    *,
    allowed_mimes: Iterable[str],
    max_bytes: int,
) -> None:
    """Validates file size, declared content type, magic-byte header, and malware hook."""
    if uploaded_file is None:
        return

    allowed = set(allowed_mimes)
    if uploaded_file.size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"File size exceeds the {max_mb} MB limit.")

    content_type = getattr(uploaded_file, "content_type", "") or ""
    if content_type not in allowed:
        raise ValidationError(f"Unsupported file content type: {content_type or 'unknown'}.")

    signatures = MAGIC_SIGNATURES.get(content_type)
    if signatures:
        pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
        header = uploaded_file.read(16)
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(pos)
        if not any(header.startswith(sig) for sig in signatures):
            raise ValidationError("File content does not match its declared MIME type.")

    scan_for_malware(uploaded_file)


def generate_presigned_download_url(file_field) -> str | None:
    """Returns a time-limited remote pre-signed URL when S3/MinIO storage is active."""
    storage = file_field.storage
    try:
        url = storage.url(file_field.name)
        if url.startswith(("http://", "https://")):
            return url
    except NotImplementedError:
        return None
    return None


def build_protected_file_response(file_field, filename: str):
    """Returns a pre-signed S3 redirect when remote URL exists, else streams attachment."""
    remote_url = generate_presigned_download_url(file_field)
    if remote_url:
        return HttpResponseRedirect(remote_url)

    file_obj = file_field.open("rb")
    return FileResponse(file_obj, as_attachment=True, filename=filename)
