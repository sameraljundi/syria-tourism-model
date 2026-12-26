"""Model-agnostic core pipeline modules for Syria Tourism AI.

Phase A ships:
- `core.ingress`: Arabic normalization, clipped-ASR repair, hotword correction,
  dialect detection, prompt-injection stripping, and PII redaction.
- `core.nlu`: Deterministic intent router, CATEGORY_QUERY vs NAMED_ENTITY
  classifier, location-vs-subject split, and slot/persona-delta extraction.

Phase B ships:
- `core.persona`: On-device privacy-first Traveler GUM (confidence-weighted
  propositions, 10-dimension alignment scoring, GUMBO proactive nudge utility gate).
"""

from core.ingress import NormalizedTurn, process_ingress
from core.nlu import QueryFrame, analyze_message, parse_query_frame
from core.persona import (
    TravelerProfile,
    create_default_profile,
    evaluate_gumbo_nudge,
    observe_and_revise,
    score_item_alignment,
)

__all__ = [
    "NormalizedTurn",
    "QueryFrame",
    "TravelerProfile",
    "analyze_message",
    "create_default_profile",
    "evaluate_gumbo_nudge",
    "observe_and_revise",
    "parse_query_frame",
    "process_ingress",
    "score_item_alignment",
]
