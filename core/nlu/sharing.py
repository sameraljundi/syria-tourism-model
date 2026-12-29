"""What may be kept of a question once the traveler agreed to share it for review.

Used by the server and by the same engine on the phone. Leaving out one harmless question costs nothing, so the health
words below are wide. They do not affect how a question is answered.
"""

from __future__ import annotations

from typing import Optional

from core.ingress import NormalizedTurn, redact_for_sharing
from core.nlu.router import _contains_any_phrase
from core.nlu.schemas import QueryFrame

_PRIVATE_INTENTS = {"medical_wellness", "official_contacts", "complaints_audit"}

# Travelers mention their own health in ordinary questions: "معي سكري، وين باكل؟"
_HEALTH_WORDS = (
    "سكري", "حامل", "حبلى", "ربو", "حساسية", "ضغط الدم", "معي ضغط", "عندي ضغط", "مرض", "مريض", "مرضان", "امراض",
    "وجع", "يوجعني", "الم", "دوا", "دواء", "ادوية", "سرطان", "صرع", "اكتئاب", "نفسية", "اعاقة", "معاق", "كرسي متحرك",
    "كرسي بعجلات", "عملية جراحية", "صيدلية", "دكتورة", "طبيبة",
    "diabet", "pregnan", "asthma", "allerg", "blood pressure", "disease", "illness", "sick", "ill", "pain", "medicine",
    "medication", "cancer", "epilep", "depress", "disab", "wheelchair", "surgery", "doctor", "pharmacy", "hiv",
)


def shareable_question(turn: NormalizedTurn, frame: QueryFrame) -> Optional[str]:
    """The question without numbers and addresses, or None when it is about health, an emergency or a complaint."""
    if _PRIVATE_INTENTS & {frame.primary_intent, *frame.secondary_intents}:
        return None
    if any(_contains_any_phrase(text, _HEALTH_WORDS) for text in (turn.normalized_ar, turn.proclitic_stripped)):
        return None
    return redact_for_sharing(turn.latin_text or turn.misspelled_text or turn.clean_text)
