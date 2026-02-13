"""
Document comparison utilities for Crew AI.
Provides tools to load PDF/text content safely and compute quick similarity signals.
"""

from __future__ import annotations

import difflib
import os
import re
from typing import Dict, List, Tuple

import pdfplumber
from crewai.tools import tool


# Basic stop words to keep keyword lists useful
STOP_WORDS = {
    "the",
    "and",
    "for",
    "that",
    "with",
    "from",
    "this",
    "have",
    "will",
    "your",
    "about",
    "there",
    "their",
    "which",
    "been",
    "into",
    "such",
    "within",
    "between",
    "also",
    "should",
    "would",
    "could",
    "while",
    "where",
    "when",
    "whose",
    "what",
    "ever",
    "here",
    "only",
    "other",
    "than",
    "more",
    "over",
    "under",
    "using",
    "include",
    "includes",
    "including",
    "page",
    "pages",
}


def _clean_text(text: str) -> str:
    """Normalize whitespace and strip control characters."""
    text = re.sub(r"[^\x09\x0a\x0d\x20-\x7E]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _read_pdf_text(file_path: str, max_chars: int) -> Tuple[str, Dict[str, int]]:
    """Extract text from a PDF file with an upper character bound."""
    text_parts: List[str] = []
    chars_collected = 0
    page_count = 0

    with pdfplumber.open(file_path) as pdf:
        page_count = len(pdf.pages)
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            cleaned = _clean_text(page_text)
            remaining = max_chars - chars_collected
            if remaining <= 0:
                break

            text_parts.append(cleaned[:remaining])
            chars_collected += len(cleaned[:remaining])

            if chars_collected >= max_chars:
                break

    combined = " ".join(text_parts)
    return combined, {"page_count": page_count, "chars_captured": len(combined)}


def _read_plain_text(file_path: str, max_chars: int) -> Tuple[str, Dict[str, int]]:
    """Read a plain text-like file up to a maximum number of characters."""
    with open(file_path, "r", encoding="utf-8", errors="ignore") as handle:
        text = handle.read(max_chars + 1)
    return _clean_text(text[:max_chars]), {"page_count": None, "chars_captured": len(text[:max_chars])}


def _load_document_text(file_path: str, max_chars: int = 120_000) -> Tuple[str, Dict[str, object]]:
    """Load text content from a PDF or text file with safety limits."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    if max_chars < 10_000:
        raise ValueError("max_chars must be at least 10_000 characters to preserve context.")

    file_size = os.path.getsize(file_path)
    ext = os.path.splitext(file_path)[1].lower()
    is_pdf = ext == ".pdf"

    text = ""
    extra_meta: Dict[str, int] = {}

    if is_pdf:
        text, extra_meta = _read_pdf_text(file_path, max_chars)
    else:
        text, extra_meta = _read_plain_text(file_path, max_chars)

    truncated = len(text) >= max_chars

    metadata: Dict[str, object] = {
        "file_name": os.path.basename(file_path),
        "extension": ext or "unknown",
        "size_bytes": file_size,
        "size_mb": round(file_size / (1024 * 1024), 2),
        "truncated": truncated,
        "max_chars": max_chars,
    }
    metadata.update(extra_meta)
    return text, metadata


def _top_keywords(text: str, limit: int = 20) -> List[str]:
    """Get top keywords by simple frequency, excluding stop words."""
    freq: Dict[str, int] = {}
    for token in re.findall(r"[a-zA-Z][a-zA-Z\-]{2,}", text.lower()):
        if token in STOP_WORDS:
            continue
        freq[token] = freq.get(token, 0) + 1

    sorted_pairs = sorted(freq.items(), key=lambda pair: pair[1], reverse=True)
    return [word for word, _ in sorted_pairs[:limit]]


@tool("Extract Document Text")
def extract_document_text(file_path: str, max_chars: int = 40_000) -> str:
    """
    Load a document (PDF or text) and return metadata, keywords, and a short preview.

    Args:
        file_path: Path to the document to load.
        max_chars: Maximum characters to read from the file to keep prompts small.
    """
    try:
        text, metadata = _load_document_text(file_path, max_chars=max_chars)
        keywords = _top_keywords(text, limit=18)
        preview = text[:1_600]

        details = [
            f"File: {metadata['file_name']} ({metadata['size_mb']} MB, ext={metadata['extension']})",
        ]
        if metadata.get("page_count") is not None:
            details.append(f"   Pages: {metadata['page_count']}")
        details.append(f"   Characters captured: {metadata['chars_captured']}")
        details.append(f"   Truncated: {'yes' if metadata['truncated'] else 'no'} (limit {metadata['max_chars']} chars)")
        details.append(f"   Top keywords: {', '.join(keywords) if keywords else 'n/a'}")
        details.append("")
        details.append("Preview (first ~1600 chars):")
        details.append(preview)

        return "\n".join(details)
    except Exception as exc:
        return f"Error loading document: {exc}"


@tool("Document Similarity Signals")
def document_similarity_signals(
    file_path_a: str,
    file_path_b: str,
    max_chars_per_doc: int = 30_000,
) -> str:
    """
    Compute light-weight similarity signals between two documents.

    Args:
        file_path_a: First document path.
        file_path_b: Second document path.
        max_chars_per_doc: Character cap per document to keep computations fast.
    """
    try:
        text_a, meta_a = _load_document_text(file_path_a, max_chars=max_chars_per_doc)
        text_b, meta_b = _load_document_text(file_path_b, max_chars=max_chars_per_doc)

        keywords_a = _top_keywords(text_a, limit=25)
        keywords_b = _top_keywords(text_b, limit=25)
        shared_keywords = sorted(set(keywords_a).intersection(keywords_b))

        # Use a limited slice for the diff to avoid heavy computations on large files
        slice_len = min(len(text_a), len(text_b), 8_000)
        overlap_ratio = difflib.SequenceMatcher(None, text_a[:slice_len], text_b[:slice_len]).ratio() if slice_len else 0.0

        stats = [
            "Document similarity signals",
            f"A: {meta_a['file_name']} ({meta_a['size_mb']} MB, {len(keywords_a)} keywords, chars={meta_a['chars_captured']})",
            f"B: {meta_b['file_name']} ({meta_b['size_mb']} MB, {len(keywords_b)} keywords, chars={meta_b['chars_captured']})",
            f"Sequence overlap (first {slice_len} chars): {overlap_ratio:.2f}",
            f"Shared keywords ({len(shared_keywords)}): {', '.join(shared_keywords[:15]) if shared_keywords else 'none'}",
            f"Unique to A (sample): {', '.join([kw for kw in keywords_a if kw not in keywords_b][:10]) or 'n/a'}",
            f"Unique to B (sample): {', '.join([kw for kw in keywords_b if kw not in keywords_a][:10]) or 'n/a'}",
        ]

        return "\n".join(stats)
    except Exception as exc:
        return f"Error computing similarity: {exc}"
