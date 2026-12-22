"""Configurable text chunking with overlap and exact character position metadata."""

from dataclasses import dataclass

from app.core.exceptions import InvalidChunkConfigError


@dataclass(frozen=True)
class TextChunk:
    """A single chunk extracted from a document with positional metadata."""

    source_file: str
    chunk_index: int
    content: str
    start_position: int
    end_position: int


def validate_chunk_config(chunk_size: int, chunk_overlap: int) -> None:
    """Validate chunk_size and chunk_overlap parameters."""
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
        raise InvalidChunkConfigError("chunk_size must be a positive integer greater than 0.")
    if isinstance(chunk_overlap, bool) or not isinstance(chunk_overlap, int) or chunk_overlap < 0:
        raise InvalidChunkConfigError("chunk_overlap must be a non-negative integer (>= 0).")
    if chunk_overlap >= chunk_size:
        raise InvalidChunkConfigError(
            f"chunk_overlap ({chunk_overlap}) must be strictly smaller than chunk_size ({chunk_size})."
        )


def _find_word_boundary_end(text: str, start: int, candidate_end: int, min_end: int) -> int:
    """Pull candidate_end back to a whitespace boundary when safe to avoid splitting words."""
    if candidate_end >= len(text):
        return len(text)

    # If the next character is already whitespace, candidate_end is already at a clean boundary
    if text[candidate_end].isspace():
        return candidate_end

    # Search backwards in the trailing region for a space or newline
    for idx in range(candidate_end - 1, min_end - 1, -1):
        if text[idx].isspace():
            # Include up to the character just before whitespace, or keep whitespace?
            # Keeping idx (excluding trailing space if idx > min_end) can create a 1-char gap when overlap=0.
            # Including the whitespace at idx+1 guarantees zero character loss when overlap=0.
            return idx + 1

    return candidate_end


def _find_word_boundary_next_start(text: str, current_start: int, target_next: int, current_end: int) -> int:
    """Adjust next_start to the start of a word when overlapping so chunks begin cleanly."""
    if target_next <= current_start:
        return current_start + 1

    # If target_next already lands right after whitespace or at index 0, keep it
    if text[target_next - 1].isspace():
        return target_next

    # Pull back slightly to the beginning of the current word if it still advances past current_start
    for idx in range(target_next - 1, current_start, -1):
        if text[idx].isspace() and idx + 1 <= current_end:
            return idx + 1

    return target_next


def chunk_text(
    text: str,
    source_file: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[TextChunk]:
    """Split text into ordered chunks while preserving all content and overlap.

    Guarantees:
    - Exact slice invariant: text[chunk.start_position:chunk.end_position] == chunk.content.
    - Full coverage: chunks[0].start_position == 0 and chunks[-1].end_position == len(text).
    - No content loss: chunks[i+1].start_position <= chunks[i].end_position.
    """
    validate_chunk_config(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    if not text or not text.strip():
        return []

    text_length = len(text)
    if text_length <= chunk_size:
        return [
            TextChunk(
                source_file=source_file,
                chunk_index=0,
                content=text,
                start_position=0,
                end_position=text_length,
            )
        ]

    chunks: list[TextChunk] = []
    start = 0
    chunk_index = 0

    while start < text_length:
        candidate_end = min(start + chunk_size, text_length)
        # Ensure end stays far enough ahead so next_start always advances strictly past start
        min_end = min(text_length, start + max(chunk_overlap + 1, chunk_size // 2))
        end = _find_word_boundary_end(text, start=start, candidate_end=candidate_end, min_end=min_end)

        chunk_content = text[start:end]
        chunks.append(
            TextChunk(
                source_file=source_file,
                chunk_index=chunk_index,
                content=chunk_content,
                start_position=start,
                end_position=end,
            )
        )
        chunk_index += 1

        if end >= text_length:
            break

        if chunk_overlap == 0:
            next_start = end
        else:
            raw_next_start = max(start + 1, end - chunk_overlap)
            next_start = _find_word_boundary_next_start(
                text,
                current_start=start,
                target_next=raw_next_start,
                current_end=end,
            )

        start = next_start

    return chunks


# --- Phase 4: Structure-aware & Recursive Chunking with full source provenance ---

import hashlib
import re

_HEADING_LINE_RE = re.compile(r"^(#{1,4})\s+(.+)$")
_PAGE_MARKER_RE = re.compile(r"^\[\[PAGE:(\d+)\]\]$")


@dataclass(frozen=True)
class StructuredChunk:
    """Chunk enriched with section heading, page number, content hash, and strategy."""

    source_file: str
    chunk_index: int
    content: str
    start_position: int
    end_position: int
    content_sha256: str
    section: str | None = None
    page_number: int | None = None
    strategy: str = "fixed"


def _find_preferred_boundary_end(
    text: str,
    *,
    start: int,
    candidate_end: int,
    min_end: int,
    strategy: str,
) -> int:
    """Prefer natural structural/recursive boundaries (headings, paragraphs, lines, sentences) before word split."""
    if candidate_end >= len(text):
        return len(text)

    window = text[min_end:candidate_end]
    if strategy == "structure_aware":
        # Prefer splitting right before a new Markdown heading or PDF page marker.
        for match in re.finditer(r"\n(?=#{1,4}\s+|\[\[PAGE:\d+\]\])", window):
            pos = min_end + match.start() + 1
            if pos > min_end:
                return pos

    # Recursive hierarchy: paragraph break -> newline (preserves table rows) -> sentence end -> word boundary.
    for sep in ("\n\n", "\n", ". ", "! ", "? "):
        rel = window.rfind(sep)
        if rel != -1:
            pos = min_end + rel + len(sep)
            if pos > min_end:
                return pos

    return _find_word_boundary_end(text, start=start, candidate_end=candidate_end, min_end=min_end)


def _chunk_with_strategy(
    text: str,
    source_file: str,
    chunk_size: int,
    chunk_overlap: int,
    strategy: str,
) -> list[TextChunk]:
    """Split text using recursive or structure-aware boundary selection while preserving exact offsets."""
    text_length = len(text)
    if text_length <= chunk_size:
        return [
            TextChunk(
                source_file=source_file,
                chunk_index=0,
                content=text,
                start_position=0,
                end_position=text_length,
            )
        ]

    chunks: list[TextChunk] = []
    start = 0
    chunk_index = 0
    while start < text_length:
        candidate_end = min(start + chunk_size, text_length)
        min_end = min(text_length, start + max(chunk_overlap + 1, chunk_size // 2))
        end = _find_preferred_boundary_end(
            text,
            start=start,
            candidate_end=candidate_end,
            min_end=min_end,
            strategy=strategy,
        )
        chunks.append(
            TextChunk(
                source_file=source_file,
                chunk_index=chunk_index,
                content=text[start:end],
                start_position=start,
                end_position=end,
            )
        )
        chunk_index += 1
        if end >= text_length:
            break
        if chunk_overlap == 0:
            start = end
        else:
            raw_next = max(start + 1, end - chunk_overlap)
            start = _find_word_boundary_next_start(text, current_start=start, target_next=raw_next, current_end=end)
    return chunks


def chunk_structured_document(
    text: str,
    source_file: str,
    chunk_size: int,
    chunk_overlap: int,
    *,
    strategy: str = "structure_aware",
) -> list[StructuredChunk]:
    """Chunk a document while preserving active Markdown/DOCX/XLSX headings, PDF pages, and content hashes.

    Strategies: 'fixed', 'recursive', 'structure_aware', 'semantic'.
    """
    validate_chunk_config(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if strategy not in {"fixed", "recursive", "structure_aware", "semantic"}:
        raise InvalidChunkConfigError(f"Unsupported chunking strategy: {strategy!r}")
    if not text or not text.strip():
        return []

    if strategy == "fixed":
        base = chunk_text(text=text, source_file=source_file, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        return [
            StructuredChunk(
                source_file=c.source_file,
                chunk_index=c.chunk_index,
                content=c.content,
                start_position=c.start_position,
                end_position=c.end_position,
                content_sha256=hashlib.sha256(c.content.encode("utf-8")).hexdigest(),
                strategy="fixed",
            )
            for c in base
        ]

    # Pre-scan line offsets to track active heading & PDF page marker at any character offset.
    page_markers: list[tuple[int, int]] = []
    heading_markers: list[tuple[int, str]] = []
    cursor = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        pm = _PAGE_MARKER_RE.match(stripped)
        if pm:
            page_markers.append((cursor, int(pm.group(1))))
        else:
            hm = _HEADING_LINE_RE.match(stripped)
            if hm:
                heading_markers.append((cursor, hm.group(2).strip()))
        cursor += len(line)

    base_chunks = (
        _semantic_chunk(text=text, source_file=source_file, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        if strategy == "semantic"
        else _chunk_with_strategy(
            text=text,
            source_file=source_file,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            strategy=strategy,
        )
    )

    def _resolve_marker(markers: list[tuple[int, object]], start_pos: int, end_pos: int) -> object | None:
        val: object | None = None
        for m_pos, m_val in markers:
            if m_pos <= start_pos:
                val = m_val
            elif start_pos < m_pos < end_pos and (m_pos - start_pos) <= max(24, (end_pos - start_pos) // 2):
                val = m_val
            elif m_pos >= end_pos:
                break
        return val

    enriched: list[StructuredChunk] = []
    for c in base_chunks:
        sec = _resolve_marker(heading_markers, c.start_position, c.end_position)
        pg = _resolve_marker(page_markers, c.start_position, c.end_position)
        enriched.append(
            StructuredChunk(
                source_file=c.source_file,
                chunk_index=c.chunk_index,
                content=c.content,
                start_position=c.start_position,
                end_position=c.end_position,
                content_sha256=hashlib.sha256(c.content.encode("utf-8")).hexdigest(),
                section=str(sec) if sec is not None else None,
                page_number=int(pg) if pg is not None else None,
                strategy=strategy,
            )
        )
    return enriched


def _sentence_trigram_vec(text: str) -> list[float]:
    import math as _math

    vec = [0.0] * 64
    norm = f" {text.lower().strip()} "
    for i in range(max(0, len(norm) - 2)):
        tri = norm[i : i + 3]
        vec[sum(ord(c) for c in tri) % 64] += 1.0
    mag = _math.sqrt(sum(x * x for x in vec))
    return [x / mag for x in vec] if mag > 0 else vec


def _semantic_chunk(
    *,
    text: str,
    source_file: str,
    chunk_size: int,
    chunk_overlap: int,
    similarity_threshold: float = 0.25,
) -> list[TextChunk]:
    """Group consecutive sentences by cosine similarity while obeying chunk_size and exact slice invariant."""
    import re as _re

    spans: list[tuple[int, int]] = []
    start = 0
    for m in _re.finditer(r"[.!?\n]+(?:\s+|$)", text):
        end = m.end()
        if end > start:
            spans.append((start, end))
            start = end
    if start < len(text):
        spans.append((start, len(text)))

    if len(spans) <= 1:
        return chunk_text(text=text, source_file=source_file, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    vecs = [_sentence_trigram_vec(text[s:e]) for s, e in spans]
    chunks: list[TextChunk] = []
    grp_start, grp_end = spans[0]
    for i in range(1, len(spans)):
        s, e = spans[i]
        sim = sum(a * b for a, b in zip(vecs[i - 1], vecs[i]))
        if (e - grp_start) > chunk_size or (sim < similarity_threshold and (grp_end - grp_start) >= max(40, chunk_size // 3)):
            if (grp_end - grp_start) > chunk_size:
                sub = chunk_text(text[grp_start:grp_end], source_file, chunk_size, chunk_overlap)
                for sc in sub:
                    chunks.append(
                        TextChunk(source_file, len(chunks), sc.content, grp_start + sc.start_position, grp_start + sc.end_position)
                    )
            else:
                chunks.append(TextChunk(source_file, len(chunks), text[grp_start:grp_end], grp_start, grp_end))
            grp_start, grp_end = s, e
        else:
            grp_end = e

    if (grp_end - grp_start) > chunk_size:
        sub = chunk_text(text[grp_start:grp_end], source_file, chunk_size, chunk_overlap)
        for sc in sub:
            chunks.append(
                TextChunk(source_file, len(chunks), sc.content, grp_start + sc.start_position, grp_start + sc.end_position)
            )
    else:
        chunks.append(TextChunk(source_file, len(chunks), text[grp_start:grp_end], grp_start, grp_end))
    return chunks


@dataclass(frozen=True)
class ParentChildChunk:
    """Two-tier Contextual Retrieval unit: small child chunk for retrieval + full parent section for LLM."""

    source_file: str
    parent_index: int
    child_index: int
    contextual_child_content: str
    raw_child_content: str
    parent_content: str
    section: str | None = None


def build_parent_child_chunks(
    text: str,
    source_file: str,
    *,
    parent_size: int = 1200,
    child_size: int = 260,
    child_overlap: int = 40,
) -> list[ParentChildChunk]:
    """Split text into structure-aware Parent sections, then 200-300 char Child chunks with Contextual Header."""
    if not text.strip():
        return []
    parents = chunk_structured_document(
        text,
        source_file,
        parent_size,
        min(100, parent_size // 6),
        strategy="structure_aware",
    )
    results: list[ParentChildChunk] = []
    for p_idx, parent in enumerate(parents):
        children = chunk_text(parent.content, source_file, chunk_size=child_size, chunk_overlap=child_overlap)
        sec_label = parent.section or f"Phần {p_idx + 1}"
        header = f"[Tài liệu: {source_file} | Mục: {sec_label}] "
        for child in children:
            results.append(
                ParentChildChunk(
                    source_file=source_file,
                    parent_index=p_idx,
                    child_index=len(results),
                    contextual_child_content=header + child.content,
                    raw_child_content=child.content,
                    parent_content=parent.content,
                    section=parent.section,
                )
            )
    return results
