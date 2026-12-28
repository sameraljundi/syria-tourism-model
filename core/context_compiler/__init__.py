"""Public exports for `core.context_compiler`."""

from core.context_compiler.compiler import (
    EvidencePack,
    compile_evidence_pack,
    render_deterministic_answer,
    render_sources_prompt,
    visit_note_lines,
)

__all__ = [
    "EvidencePack",
    "compile_evidence_pack",
    "render_deterministic_answer",
    "render_sources_prompt",
    "visit_note_lines",
]
