"""Load the cached, pre-generated book briefs that ground every decomposition.

The full books (~1.2 MB) are never sent to the model. `scripts/summarize_books.py` distills each
into a compact strategic brief under app/knowledge/*.summary.md; those briefs are injected into the
decomposer/validator system prompts. Loaded once at import and cached.
"""

from __future__ import annotations

import functools
import pathlib

KNOWLEDGE_DIR = pathlib.Path(__file__).resolve().parent.parent / "knowledge"

_SOURCES = [
    ("Blockbusters (Gary Lynn) — decision guardrail", "blockbusters.summary.md"),
    ("The Entrepreneur's Manual (Richard White) — operating playbook", "entrepreneurs_manual.summary.md"),
]

_FALLBACK = {
    "blockbusters.summary.md": (
        "# Blockbusters — fallback brief (summaries not yet generated)\n"
        "Score every path against the 5 Blockbuster practices: (1) strong senior-management engagement, "
        "(2) clear product pillars / differentiation, (3) rapid 'lickety-stick' iterative innovation, "
        "(4) deep voice-of-customer immersion, (5) disciplined market focus. A milestone that scores low "
        "on any single pillar should be flagged for human review."
    ),
    "entrepreneurs_manual.summary.md": (
        "# The Entrepreneur's Manual — fallback brief (summaries not yet generated)\n"
        "Decompose the venture by lifecycle phase (concept -> plan -> build -> launch -> scale). For each "
        "objective define measurable milestones, then tasks, then atomic actions. Guard against classic "
        "start-up failure modes: no validated market need, premature scaling, weak team, and running out "
        "of cash before product-market fit."
    ),
}


@functools.lru_cache(maxsize=1)
def load_briefs() -> list[tuple[str, str]]:
    """Return [(label, brief_text), ...]. Falls back to a terse built-in brief if a file is missing."""
    out: list[tuple[str, str]] = []
    for label, fname in _SOURCES:
        path = KNOWLEDGE_DIR / fname
        text = path.read_text(encoding="utf-8") if path.exists() else _FALLBACK[fname]
        out.append((label, text))
    return out


def briefs_block() -> str:
    """Formatted block for injection into a system prompt."""
    parts = []
    for label, text in load_briefs():
        parts.append(f"### REFERENCE — {label}\n{text}")
    return "\n\n".join(parts)


def source_labels() -> list[str]:
    return [label for label, _ in _SOURCES]
