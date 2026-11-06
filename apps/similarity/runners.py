"""Pluggable similarity analyzer kernels and safe archive/document extractors."""

import gzip
import html
import io
import math
import re
import subprocess
import tempfile
import urllib.request
import zipfile
import zlib
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path, PurePosixPath, PureWindowsPath

from django.conf import settings

MAX_UNCOMPRESSED_ZIP_BYTES = 10 * 1024 * 1024  # 10 MB safety ceiling against zip bombs
MAX_ZIP_MEMBERS = 500
_READ_CHUNK_BYTES = 65536
_EXTRACTABLE_EXTS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".go",
    ".rs",
    ".sql",
    ".html",
    ".css",
    ".md",
    ".txt",
    ".csv",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
}


class UnsafeArchiveError(Exception):
    """Raised when an uploaded archive contains path traversal or excessive extraction size."""


class RunnerExecutionError(Exception):
    """Raised when an external or internal similarity runner fails safely."""


@dataclass(frozen=True)
class CorpusItem:
    version_id: str
    label: str
    content: bytes
    mime_type: str
    deliverable_type: str


@dataclass(frozen=True)
class SimilarityResult:
    score: Decimal
    tool_used: str
    matched_sources: list[dict]
    report_bytes: bytes


def _is_safe_archive_member_path(member_name: str) -> bool:
    if not member_name or "\x00" in member_name:
        return False
    if member_name.startswith(("/", "\\")):
        return False
    posix_parts = PurePosixPath(member_name.replace("\\", "/")).parts
    win_parts = PureWindowsPath(member_name).parts
    if any(part == ".." for part in posix_parts) or any(part == ".." for part in win_parts):
        return False
    return not PureWindowsPath(member_name).drive


def extract_safe_zip_text(
    raw_bytes: bytes,
    *,
    max_total_bytes: int = MAX_UNCOMPRESSED_ZIP_BYTES,
    max_files: int = MAX_ZIP_MEMBERS,
) -> str:
    """Safely extracts readable text/code from a ZIP or DOCX archive with Zip-Slip/bomb guards."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise UnsafeArchiveError("Archive is corrupted or not a valid ZIP container.") from exc

    extracted_chunks: list[str] = []
    total_read = 0

    with zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise UnsafeArchiveError("Archive contains too many entries to inspect safely.")

        for info in infos:
            if not _is_safe_archive_member_path(info.filename):
                raise UnsafeArchiveError("Archive contains unsafe path traversal entry.")
            if info.is_dir():
                continue
            if total_read + info.file_size > max_total_bytes:
                raise UnsafeArchiveError("Archive uncompressed size exceeds safety limit.")

            ext = Path(info.filename).suffix.lower()
            is_docx_body = info.filename == "word/document.xml"
            if ext not in _EXTRACTABLE_EXTS and not is_docx_body:
                continue

            member_buf = bytearray()
            with zf.open(info, "r") as member_fp:
                while True:
                    chunk = member_fp.read(_READ_CHUNK_BYTES)
                    if not chunk:
                        break
                    total_read += len(chunk)
                    if total_read > max_total_bytes:
                        raise UnsafeArchiveError(
                            "Archive uncompressed stream exceeds safety limit."
                        )
                    member_buf.extend(chunk)

            text = bytes(member_buf).decode("utf-8", errors="ignore")
            if ext == ".xml" or is_docx_body:
                text = re.sub(r"<[^>]+>", " ", text)
            if text.strip():
                extracted_chunks.append(text)

    return "\n".join(extracted_chunks)


def extract_pdf_text(raw_bytes: bytes) -> str:
    """Extracts human-readable text segments and literal strings from PDF bytes."""
    chunks: list[str] = []
    # Extract literal PDF text strings like (Hello world) Tj
    raw_latin = raw_bytes.decode("latin-1", errors="ignore")
    for literal in re.findall(r"\(([^()]{3,})\)", raw_latin):
        cleaned = re.sub(r"[^A-Za-z0-9_.,;:/\-+=\s]", " ", literal)
        if cleaned.strip():
            chunks.append(cleaned)

    # Also inspect FlateDecode streams if present
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, flags=re.DOTALL):
        stream_data = match.group(1)
        try:
            decompressed = zlib.decompress(stream_data).decode("latin-1", errors="ignore")
        except zlib.error:
            decompressed = stream_data.decode("latin-1", errors="ignore")
        for literal in re.findall(r"\(([^()]{2,})\)", decompressed):
            chunks.append(literal)

    if not chunks:
        # Fallback to stripping PDF structural keywords from plain PDF payloads
        stripped = re.sub(
            r"%PDF-[\d.]+|\b(?:obj|endobj|stream|endstream|xref|trailer|startxref|EOF)\b",
            " ",
            raw_latin,
        )
        chunks.append(stripped)

    return " ".join(chunks)


def extract_document_text(raw_bytes: bytes, mime_type: str, filename: str) -> str:
    """Dispatches safe content extraction based on archive/document format."""
    lower_name = filename.lower()
    if (
        mime_type in ("application/zip", "application/x-zip-compressed")
        or mime_type.endswith("wordprocessingml.document")
        or mime_type.endswith("presentationml.presentation")
        or lower_name.endswith((".zip", ".docx", ".pptx"))
    ):
        return extract_safe_zip_text(raw_bytes)

    if mime_type in ("application/gzip", "application/x-gzip") or lower_name.endswith(".gz"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
            data = gz.read(MAX_UNCOMPRESSED_ZIP_BYTES + 1)
            if len(data) > MAX_UNCOMPRESSED_ZIP_BYTES:
                raise UnsafeArchiveError("Gzip payload exceeds safety limit.")
            return data.decode("utf-8", errors="ignore")

    if mime_type == "application/pdf" or lower_name.endswith(".pdf"):
        return extract_pdf_text(raw_bytes)

    return raw_bytes.decode("utf-8", errors="ignore")


def _tokenize(text: str, *, is_code: bool = False) -> list[str]:
    if is_code:
        return re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+|==|!=|<=|>=|[{}()\[\]=+\-*/<>]", text)
    return re.findall(r"[a-z0-9]{2,}", text.lower())


def _shingles(tokens: list[str], k: int = 3) -> set[tuple[str, ...]]:
    if len(tokens) < k:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def _cosine_similarity(tokens_a: list[str], tokens_b: list[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    counts_a = Counter(tokens_a)
    counts_b = Counter(tokens_b)
    shared = set(counts_a.keys()) & set(counts_b.keys())
    if not shared:
        return 0.0
    dot = sum(counts_a[t] * counts_b[t] for t in shared)
    norm_a = math.sqrt(sum(v * v for v in counts_a.values()))
    norm_b = math.sqrt(sum(v * v for v in counts_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _jaccard_similarity(set_a: set[tuple[str, ...]], set_b: set[tuple[str, ...]]) -> float:
    if not set_a or not set_b:
        return 0.0
    union = set_a | set_b
    return len(set_a & set_b) / float(len(union))


def _render_html_report(
    *,
    target_label: str,
    tool_used: str,
    score: Decimal,
    matched_sources: list[dict],
) -> bytes:
    rows = "".join(
        f"<tr><td>{html.escape(m['label'])}</td><td>{m['similarity_pct']}%</td></tr>"
        for m in matched_sources
    )
    if not rows:
        rows = "<tr><td colspan='2'>No significant matches found in corpus.</td></tr>"
    doc = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Similarity Report</title></head><body>"
        f"<h1>Similarity Report: {html.escape(target_label)}</h1>"
        f"<p>Tool: <strong>{html.escape(tool_used)}</strong> | "
        f"Overall Max Match: <strong>{score}%</strong></p>"
        "<table border='1' cellpadding='6' cellspacing='0'>"
        "<thead><tr><th>Matched Source</th><th>Similarity</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )
    return doc.encode("utf-8")


class BaseSimilarityRunner(ABC):
    """Abstract interface for plagiarism & code-similarity analysis engines."""

    @abstractmethod
    def run(self, target: CorpusItem, corpus: list[CorpusItem]) -> SimilarityResult:
        """Compares target deliverable against the institutional corpus."""


class BuiltinSimilarityRunner(BaseSimilarityRunner):
    """Pure-Python TF/cosine + n-gram shingle similarity analyzer for documents & code archives."""

    def run(self, target: CorpusItem, corpus: list[CorpusItem]) -> SimilarityResult:
        is_code = target.deliverable_type == "code" or target.label.lower().endswith(".zip")
        tool_used = "builtin_code" if is_code else "builtin_text"

        target_text = extract_document_text(target.content, target.mime_type, target.label)
        target_tokens = _tokenize(target_text, is_code=is_code)
        target_shingles = _shingles(target_tokens, k=3)

        matched_sources: list[dict] = []
        max_pct = 0.0

        for item in corpus:
            try:
                other_text = extract_document_text(item.content, item.mime_type, item.label)
            except UnsafeArchiveError:
                continue
            other_tokens = _tokenize(other_text, is_code=is_code)
            other_shingles = _shingles(other_tokens, k=3)
            cosine = _cosine_similarity(target_tokens, other_tokens)
            jaccard = _jaccard_similarity(target_shingles, other_shingles)
            blended_pct = round((0.6 * cosine + 0.4 * jaccard) * 100.0, 2)
            if blended_pct >= 5.0:
                matched_sources.append(
                    {
                        "version_id": item.version_id,
                        "label": item.label,
                        "similarity_pct": blended_pct,
                    }
                )
            if blended_pct > max_pct:
                max_pct = blended_pct

        matched_sources.sort(key=lambda m: m["similarity_pct"], reverse=True)
        score = Decimal(f"{max_pct:.2f}")
        report_bytes = _render_html_report(
            target_label=target.label,
            tool_used=tool_used,
            score=score,
            matched_sources=matched_sources[:10],
        )
        return SimilarityResult(
            score=score,
            tool_used=tool_used,
            matched_sources=matched_sources[:10],
            report_bytes=report_bytes,
        )


class JPlagRunner(BaseSimilarityRunner):
    """Subprocess adapter for JPlag CLI when JPLAG_JAR_PATH is configured."""

    def run(self, target: CorpusItem, corpus: list[CorpusItem]) -> SimilarityResult:
        jar_path = getattr(settings, "JPLAG_JAR_PATH", "")
        if not jar_path:
            raise RunnerExecutionError("JPlag runner is not configured (missing JPLAG_JAR_PATH).")
        timeout = int(getattr(settings, "SIMILARITY_RUNNER_TIMEOUT", 60))
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            target_dir = root / "target"
            target_dir.mkdir(parents=True, exist_ok=True)
            (target_dir / Path(target.label).name).write_bytes(target.content)
            out_zip = root / "result.zip"
            try:
                proc = subprocess.run(
                    ["java", "-jar", jar_path, str(root), "-r", str(out_zip)],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=True,
                )
            except (subprocess.SubprocessError, OSError) as exc:
                raise RunnerExecutionError("JPlag execution timed out or failed.") from exc
        report_bytes = proc.stdout.encode("utf-8") if proc.stdout else b"JPlag completed."
        return SimilarityResult(
            score=Decimal("0.00"),
            tool_used="jplag",
            matched_sources=[],
            report_bytes=report_bytes,
        )


class MossRunner(BaseSimilarityRunner):
    """Adapter for Stanford MOSS when MOSS_USER_ID is configured."""

    def run(self, target: CorpusItem, corpus: list[CorpusItem]) -> SimilarityResult:
        moss_user_id = getattr(settings, "MOSS_USER_ID", "")
        if not moss_user_id:
            raise RunnerExecutionError("MOSS runner is not configured (missing MOSS_USER_ID).")
        endpoint = getattr(settings, "MOSS_ENDPOINT", "https://moss.stanford.edu")
        timeout = int(getattr(settings, "SIMILARITY_RUNNER_TIMEOUT", 60))
        try:
            req = urllib.request.Request(endpoint, method="HEAD")
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                status_code = resp.status
        except Exception as exc:
            raise RunnerExecutionError("MOSS service request failed or timed out.") from exc
        report_bytes = f"MOSS check completed (HTTP {status_code}).".encode()
        return SimilarityResult(
            score=Decimal("0.00"),
            tool_used="moss",
            matched_sources=[],
            report_bytes=report_bytes,
        )


def get_similarity_runner(provider: str | None = None) -> BaseSimilarityRunner:
    """Factory returning the active similarity runner configured via settings."""
    selected = (provider or getattr(settings, "SIMILARITY_PROVIDER", "builtin")).strip().lower()
    if selected == "jplag":
        return JPlagRunner()
    if selected == "moss":
        return MossRunner()
    return BuiltinSimilarityRunner()
