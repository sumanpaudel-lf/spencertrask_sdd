import math
import re

from ..config import settings


def naive_chunks(text: str) -> list[str]:
    """Fixed word-window chunks with overlap. Structure-agnostic baseline."""
    words = text.split()
    size, overlap = settings.naive_words, settings.naive_overlap
    if len(words) <= size:
        return [text.strip()] if text.strip() else []
    step = max(1, size - overlap)
    out: list[str] = []
    for i in range(0, len(words), step):
        seg = words[i : i + size]
        if seg:
            out.append(" ".join(seg))
        if i + size >= len(words):
            break
    return out


def _paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", text)
    return [p.strip() for p in parts if p.strip()]


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


async def semantic_chunks(text: str, embedder) -> list[str]:
    """Group consecutive paragraphs by embedding similarity — a new chunk starts when the
    next paragraph's embedding diverges from the current group or the word cap is hit."""
    paras = _paragraphs(text)
    if not paras:
        return []
    vecs = await embedder.embed_many(paras)

    chunks: list[str] = []
    cur: list[str] = [paras[0]]
    cur_words = len(paras[0].split())
    prev_vec = vecs[0]
    for para, vec in zip(paras[1:], vecs[1:]):
        pw = len(para.split())
        similar = _cos(prev_vec, vec) >= settings.semantic_threshold
        if similar and cur_words + pw <= settings.semantic_max_words:
            cur.append(para)
            cur_words += pw
        else:
            chunks.append("\n\n".join(cur))
            cur = [para]
            cur_words = pw
        prev_vec = vec
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks
