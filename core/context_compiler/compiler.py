"""Model-agnostic `EvidencePack` compiler & renderer (`core.context_compiler`).

Single source of truth consumed identically by:
- 0B deterministic CPU/offline rendering
- Any LLM backend (`llama-server` GGUF, MLX, future fine-tuned v10+)
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

from pydantic import BaseModel, Field

from core.context_compiler.traveler_text import safety_note, site_danger_note, traveler_text, visit_note
from core.crag_gate.gate import CRAGDecision, CRAGVerdict, evaluate_evidence, get_curated_dining_district_note, is_kind_of_place
from core.governorates import GOVERNORATE_NAMES, governorate_name
from core.ingress.english_spelling import is_known
from core.ingress.schemas import NormalizedTurn
from core.nlu.lexicons import PLACE_KINDS
from core.nlu.only_asks import words_left
from core.nlu.regions import REGIONS, governorates_of
from core.nlu.schemas import QueryFrame
from core.nlu.stay_wishes import PRICE_CLASSES, wish_called
from core.nlu.visiting_rules import ABOUT_TRAVEL_PAPERS, PHOTO_FORBIDDEN, leaves_words_unread, mentions_the_weather
from core.retrieval.crossings import BORDER_CROSSING
from core.retrieval.plans import months_text
from core.retrieval.history import asks_about_history, asks_what_happened, date_text
from core.retrieval.language import mark_language, says_only_what_and_where
from core.retrieval.lexicon import BRACKETS_RE, split_words
from core.retrieval.names import SIGHT_TABLES
from core.retrieval.nearness import IN_THE_PLACE_KM
from core.retrieval.kinds_of_sights import KINDS, nature_asked_about
from core.nlu.shopping import GOODS
from core.nlu.plans import PLAN, WEATHER
from core.nlu.where_here import EMBASSY, FLIGHT, SERVICES
from core.retrieval.sqlite_retriever import DayOfPlan, RetrievedCandidate, match_tokens, retrieve_days_of_plan, retrieve_for_frame, retrieve_local_dishes, retrieve_top_places
from core.retrieval.visiting_rules import VISITING_RULES
from core.safety import (
    CLOSEST_RESULTS,
    EMERGENCY_NUMBERS,
    EMERGENCY_NUMBERS_FIRST,
    FOOD_ALLERGY,
    NOT_KNOWN_IF_CARDS,
    NOT_KNOWN_IF_SAFE,
    LOST_PAPERS,
    NOT_KNOWN_ENTRY,
    NOT_KNOWN_HOURS,
    NOT_KNOWN_PRICES,
    NOT_KNOWN_RULES,
    OTHER_LANGUAGE,
    AreaAdvisory,
    add_advisories,
    advisories_for,
    asks_something,
    calls_for_help,
    emergency_reply,
    is_reference_only,
    no_bridge_photos,
    tells_what_happened,
)
from search_geo.arabic_normalizer import normalize_arabic
from search_geo.query_engine import DEFAULT_DB_PATH

_DIALECT_OPENINGS: Dict[str, str] = {
    "msa": "إليك",
    "damascene": "تكرم عينك، هي",
    "aleppine": "يا خيو، هي",
    "coastal": "أهلاً فيك، هي",
    "central": "يا هلا، هي",
    "southern": "حياك الله، هي",
    "eastern": "يا هلا بالغالي، هي",
}
# Checked information, and information that nobody checked on site
_DIALECT_GREETINGS: Dict[str, Tuple[str, str]] = {
    **{d: (f"{opening} المعلومات الموثّقة:", f"{opening} المعلومات المتوفّرة:") for d, opening in _DIALECT_OPENINGS.items()},
    "en": ("Here is what is verified in the offline Syria registry:", "Here is what the offline Syria registry has:"),
    "fr": ("Voici les informations vérifiées :", "Voici les informations disponibles :"),
    "tr": ("Doğrulanmış bilgiler:", "Mevcut bilgiler:"),
}
_STAY_TABLES = ("stays_v2", "stays_guide")
_PRICE_WISHES = [wish_called(name) for name in PRICE_CLASSES]
_STRAIGHT_LINE = (
    "ℹ️ المسافات تقديرية وبخط مستقيم، والطريق أطول منها.",
    "ℹ️ Distances are estimates in a straight line. The way there is longer.",
)
_FOOD_TABLES = ("dishes", "multi_day_itineraries", "editorial_stories")  # Recipes, food trails and stories about food
_NO_PLACE_FOR = {
    "dining_discovery": ("مكاناً للأكل", "place to eat"),
    "specialty_coffee": ("مقهى", "café"),
    "evening_culture": ("مقهى أو مكاناً للسهرة", "café or place for an evening out"),
}
_FOOD_NOT_CHECKED = (
    "ℹ️ لم نتحقّق من هذه الأماكن حديثاً. اسأل عن الدوام والأسعار قبل أن تذهب. قوائم أحدث: **syrian.zone/mishwar**.",
    "ℹ️ These places were not checked recently. Ask about opening hours and prices before you go. For newer lists, see **syrian.zone/mishwar**.",
)
# Answers that already say so: about bus lines, about what comes from abroad, and about services without records
_SAYS_IT_IS_NOT_KNOWN = frozenset({"bus_lines", "asks_about_entry", "service_not_on_record"})
_LINES_NOT_CHECKED = (
    "ℹ️ خطوط الباص والسرفيس من قوائم عامة ولم نتحقّق منها في المكان، وقد تكون تغيّرت. اسأل السائق قبل أن تركب. لا أعرف الأجرة الحالية ولا المواعيد.",
    "ℹ️ The lines come from public lists and were not checked on site, and they may have changed. Ask the driver before you get in. I do not know the current fare or the times.",
)
_STAYS_NOT_CHECKED = (
    "ℹ️ معلومات أماكن الإقامة من قوائم عامة ولم نتحقّق منها في المكان. تأكّد قبل الحجز من أن المكان يعمل ومن السعر.",
    "ℹ️ Details of places to stay come from public lists and were not checked on site. "
    "Before you book, make sure the place is open and confirm the price.",
)
MAX_SHOWN_RECORDS = 4
_KINDS_OF_PLACES = {normalize_arabic(kind) for kind in PLACE_KINDS}
_TABLES_OF_ONE_KIND = {*SIGHT_TABLES, *_STAY_TABLES} - {"places"}


_ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064a]")


class EvidencePack(BaseModel):
    """Canonical compiled evidence object shared by deterministic & LLM narrators."""

    turn: NormalizedTurn
    query_frame: QueryFrame
    crag_verdict: CRAGVerdict
    verified_records: List[RetrievedCandidate] = Field(default_factory=list)
    filtered_ui_sources: List[Dict[str, Any]] = Field(default_factory=list)
    policy_directives: List[str] = Field(default_factory=list)
    disclosures: List[str] = Field(default_factory=list)
    area_advisories: List[AreaAdvisory] = Field(default_factory=list)
    live_handoff_links: List[Dict[str, str]] = Field(default_factory=list)
    district_note_ar: str = ""
    district_note_en: str = ""
    reason: str = ""
    # True when nothing matches the question, and the records are the top places of the governorate it names
    top_places_instead: bool = False
    # For "شو ناكل بحلب؟", shown above the places to eat
    local_dishes: List[RetrievedCandidate] = Field(default_factory=list)
    days_of_plan: List[DayOfPlan] = Field(default_factory=list, description="Each day of the first plan shown, with its places.")
    asks_about_history: bool = False
    # True when the reply must be the built-in text, because a model would only distort it
    fixed_text_only: bool = False

    @property
    def shown_governorates(self) -> List[str]:
        """Governorates that the answer is about."""
        shown = dict.fromkeys(r.governorate_id for r in self.verified_records[:MAX_SHOWN_RECORDS])
        if len(self.query_frame.governorate_ids) == 1:
            return self.query_frame.governorate_ids
        return [g for g in shown if g in GOVERNORATE_NAMES]

    @property
    def _answers_about_places(self) -> bool:
        verdicts = ("CORRECT", "CATEGORY_DISTRICT_FALLBACK", "UNKNOWN_NAMED_ENTITY")
        return self.crag_verdict in verdicts and self.query_frame.primary_intent != "medical_wellness"

    @property
    def same_name_choices(self) -> List[str]:
        """Governorates to choose from, when several have a place with the name asked for."""
        names = self.query_frame.same_name_governorates if self._answers_about_places else []
        if len(self.shown_governorates) > 1:
            return names
        return [g for g in names if g not in self.shown_governorates]


def _to_ui_source(cand: RetrievedCandidate) -> Dict[str, Any]:
    return {
        "slug": cand.slug,
        "name_ar": cand.name_ar,
        "name_en": cand.name_en,
        "governorate": cand.governorate_label,
        "governorate_ar": cand.governorate_label_ar,
        "unesco_status": cand.unesco_status,
        "source_table": cand.source_table,
        "lat": cand.lat,
        "lon": cand.lon,
    }


def _only_names_a_place(words: List[str], frame: QueryFrame, records: List[RetrievedCandidate]) -> bool:
    """True when the traveler's words are just the name of a place that was found ("خان الوزير", "qal3et 7alab")."""
    if any(len(match_tokens(" ".join([r.name_ar, r.name_en, *r.other_names]), words)) == len(words) for r in records):
        return True
    words = [w for w in words if w not in ("el", "al", "il")]
    return bool(records) and any(len(words) <= len(name.split()) for name in frame.canonical_names)


def _says_more_than_a_name(turn: NormalizedTurn, frame: QueryFrame, records: List[RetrievedCandidate]) -> bool:
    """ "My children swimming, Latakia", but not "Lake Assad"."""
    if "tells_where_somebody_is" not in frame.hard_constraints:
        return False
    kinds = [word for _, word in nature_asked_about(turn.clean_text)]
    return all(words_left(turn.clean_text, [*kinds, r.name_ar, r.name_en, *r.other_names]) for r in records)


def _says_there_is_no_fee(rec: RetrievedCandidate) -> bool:
    last = rec.history.last_about_access if rec.history else None
    return bool(last and re.search(r"\b(?:without a fee|is free)\b", last.text_en))


def _is_a_dish(turn: NormalizedTurn, records: List[RetrievedCandidate]) -> bool:
    """ "رز ببزاليا وجزر", where جزر are carrots and no islands."""
    asked = set(split_words(turn.clean_text))
    return any(asked <= set(split_words(name)) for r in records if r.source_table == "dishes" for name in (r.name_ar, r.name_en))


def _lacks_what_was_asked(turn: NormalizedTurn, frame: QueryFrame, asked_words: List[str], candidates: List[RetrievedCandidate], decision: CRAGDecision) -> bool:
    """True for "museum of cars in Damascus": the list has museums, and no museum that was found says anything of cars.

    Only for English, as Arabic names begin with the kind of place and the evidence gate says when it does not know one. A word
    that is not English can be another spelling of a name on the list ("Azem Palace"), and a message that says anything else
    can come from somebody in trouble.
    """
    if decision.reason != "subject_match_gate_passed" or any(r.named_in_question for r in decision.accepted_candidates):
        return False
    asked = re.search(r"\b(?:(\w+) of (?:the )?(\w+)|(\w+) (\w+))(?= (?:in|near|at)\b|$)", " ".join(split_words(turn.clean_text)))
    if not asked:
        return False
    kind, what = (asked[1], asked[2]) if asked[1] else (asked[4], asked[3])
    if not is_kind_of_place(kind) or is_kind_of_place(what) or what not in asked_words or not (what.isascii() and is_known(what)):
        return False
    is_a_question = bool(asked[1]) or asks_something(turn.clean_text) or bool(frame.hard_constraints.get("governorate_ids"))
    if not is_a_question or not words_left(what) or words_left(turn.clean_text, [kind, what]):
        return False
    texts = [" ".join([r.name_ar, r.name_en, r.summary_ar, r.summary_en, *r.other_names]).lower() for r in candidates]
    return not any(match_tokens(text, [what]) or re.search(rf"\b{what[:5]}", text) for text in texts)  # "medicine" for "medical"


def _is_the_name(text: str, record: RetrievedCandidate) -> bool:
    words = [w for w in re.findall(r"\w+", text) if len(w) > 1]
    return len(match_tokens(" ".join([record.name_ar, record.name_en, *record.other_names]), words)) == len(words)


def _names_what_it_shows(frame: QueryFrame) -> bool:
    """For a message in another language: whether it says where, and also what ("Que voir à Palmyre ?", "Welche Hotels in Aleppo?")."""
    if frame.primary_intent in ("money_and_payment", "is_it_safe", "visiting_rules"):
        return True
    says_what = frame.primary_intent != "general_syria" or bool(frame.canonical_names)
    return says_what and bool(frame.hard_constraints.get("governorate_ids"))


def _top_places_instead(turn: NormalizedTurn, frame: QueryFrame, decision: CRAGDecision, db_path) -> List[RetrievedCandidate]:
    """What to show when no record matches the words of a general question about one governorate ("What makes Homs special?").

    The answer says that nothing matches, and the question still counts as not answered. A place, a hotel or a dish
    that the guide does not know gets no list, because the list would read as if it were about that. Neither does a
    message that asks nothing: it can be an emergency in words that the rules do not know.
    """
    said = frame.hard_constraints.get("governorate_ids") or frame.unknown_kind_in  # not the one the conversation was about before
    if (
        decision.verdict != "UNKNOWN_NAMED_ENTITY"
        or (frame.primary_intent != "general_syria" and not frame.unknown_kind)
        or frame.named_entity_candidate
        or frame.hard_constraints.get("food_allergy")
        or len(said) != 1
        or not (asks_something(turn.clean_text) or frame.unknown_kind)
        or not {"service_not_on_record", "is_no_visit"}.isdisjoint(frame.hard_constraints)
    ):
        return []
    return retrieve_top_places(said[0], question=turn.clean_text, db_path=db_path, limit=MAX_SHOWN_RECORDS)


def _open_ones_first(records: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """A closed bathhouse stands behind the open ones that are shown with it, but not behind a museum that only fills up the list."""

    def is_closed(rec: RetrievedCandidate) -> bool:
        dated = rec.history.last_about_access if rec.history else None
        return dated.access == "closed" if dated else rec.access_status in ("closed_needs_field_check", "restricted_access")

    if any(rec.named_in_question for rec in records[:1]):
        return records  # "قلعة المرقب"
    shown = enumerate(records[:MAX_SHOWN_RECORDS], 1)
    end = max((i for i, rec in shown if rec.source_table in _TABLES_OF_ONE_KIND and not is_closed(rec)), default=0)
    return sorted(records[:end], key=is_closed) + records[end:]


def compile_evidence_pack(
    turn: NormalizedTurn,
    frame: QueryFrame,
    *,
    db_path=DEFAULT_DB_PATH,
    limit: int = 6,
) -> EvidencePack:
    """Run retrieval + CRAG gate and compile one canonical `EvidencePack`."""
    asked_words = list(frame.subject_tokens)  # retrieval adds dictionary names to the frame
    mark_language(turn, frame, db_path=db_path)
    candidates = retrieve_for_frame(turn, frame, db_path=db_path, limit=limit)
    if any(_is_the_name(turn.clean_text, c) for c in candidates):
        # "Tell Leilan" says nothing about the language
        frame.in_other_language = frame.has_english_words = False
        frame.answer_in_english = frame.answer_in_english and says_only_what_and_where(turn.clean_text)
    has_food_allergy = bool(frame.hard_constraints.get("food_allergy"))
    if has_food_allergy:
        # The word "pistachio" finds the pistachio sweets, for a traveler who must not eat them
        candidates = [c for c in candidates if c.source_table not in _FOOD_TABLES]
    decision: CRAGDecision = evaluate_evidence(frame, candidates, turn.clean_text)
    if frame.in_other_language and not _names_what_it_shows(frame):
        # Records that share a few letters with "Wir haben uns verlaufen und es ist dunkel" say nothing about it
        decision = CRAGDecision(verdict="UNKNOWN_NAMED_ENTITY", reason="other_language")
    # Under "Ist Aleppo sicher?" a list of sights would read like a yes
    if asked_words and _KINDS_OF_PLACES.issuperset(asked_words):
        decision.accepted_candidates = _open_ones_first(decision.accepted_candidates)
    top_places = [] if frame.in_other_language else _top_places_instead(turn, frame, decision, db_path)
    decision.accepted_candidates = decision.accepted_candidates or top_places
    local_dishes: List[RetrievedCandidate] = []
    if decision.verdict == "CATEGORY_DISTRICT_FALLBACK" and frame.hard_constraints.get("asks_what_to_eat") and not frame.near:
        local_dishes = retrieve_local_dishes(frame.governorate_ids, db_path=db_path, limit=max(2, len(frame.governorate_ids)))
        already_there = {dish.slug for dish in local_dishes}
        decision.accepted_candidates = [c for c in decision.accepted_candidates if c.slug not in already_there]
    for rec in [*local_dishes, *decision.accepted_candidates]:
        rec.summary_ar = traveler_text(rec.summary_ar)
        rec.summary_en = traveler_text(rec.summary_en)

    district_ar = ""
    district_en = ""
    if (
        decision.verdict == "CATEGORY_DISTRICT_FALLBACK"
        and frame.primary_intent in ("dining_discovery", "specialty_coffee", "evening_culture")
        and not frame.near  # "مطعم بتدمر" is not about the streets of Homs
    ):
        district_ar = get_curated_dining_district_note(frame.governorate_ids, is_en=False)
        district_en = get_curated_dining_district_note(frame.governorate_ids, is_en=True)

    distinct_govs = list(dict.fromkeys(c.governorate_id for c in decision.accepted_candidates[:3] if c.governorate_id and c.governorate_id not in ("nationwide", "national")))
    directives = list(decision.policy_directives)
    if not frame.governorate_ids and len(distinct_govs) >= 2:
        directives.append(
            f"HOMONYM NOTICE: Matching landmarks exist in multiple governorates ({', '.join(distinct_govs)}). Briefly clarify both."
        )

    # Late-2026 Zone 1-4 access & UXO warnings: for the governorates asked about and every record shown
    shown, asked = decision.accepted_candidates, frame.governorate_ids
    if frame.same_name_governorates and len(asked) > 1:
        # One name in several governorates: those the answer only mentions as "also in" bring no warning with them
        shown, asked = shown[:MAX_SHOWN_RECORDS], []
    if frame.primary_intent == "money_and_payment":
        # Which money is valid does not depend on the place that the conversation was about before
        said = frame.hard_constraints.get("governorate_ids") or []
        asked = [g for g in asked if g != frame.context_governorate or g in said]
    if frame.hard_constraints.get("whole_country"):
        asked = []
    if len(turn.clean_text.split()) > len(frame.hard_constraints.get("region_words", ())) and any(_is_the_name(turn.clean_text, c) for c in shown):
        frame.hard_constraints.pop("regions", None)  # "كشك الساحل" is a dish
    if regions := frame.hard_constraints.get("regions"):
        asked = list(dict.fromkeys([*asked, *governorates_of(regions)]))
    advisories: List[AreaAdvisory] = []
    if frame.entity_resolution_type != "ACTION_OR_SAFETY":
        of_the_answer = [*asked, *(g for c in shown for g in (c.governorate_id, *c.passes_through))] if decision.verdict != "CLARIFICATION_NEEDED" else []
        advisories = advisories_for([*of_the_answer, *frame.hard_constraints.get("areas", ())])

    if frame.primary_intent == "visiting_rules" and "photos" in frame.hard_constraints["visit_topics"]:
        places = frame.hard_constraints["places_to_visit"]
        is_general = not places and not frame.hard_constraints.get("governorate_ids") and all(c.category in (VISITING_RULES, "traveler_fact") for c in shown)
        if is_general or not PHOTO_FORBIDDEN.isdisjoint(places):
            advisories = [a for a in advisories if a != no_bridge_photos()] + [no_bridge_photos()]
    if frame.primary_intent == "is_it_safe" and "war_remnants" in frame.hard_constraints["safety_topics"]:
        advisories = [a for a in advisories if a.id != "unexploded_ordnance"]  # the answer says the same, and more
    if frame.hard_constraints.get("asks_if_safe") and shown and not frame.road and frame.entity_resolution_type != "ACTION_OR_SAFETY":
        advisories.insert(0, NOT_KNOWN_IF_SAFE)
    if frame.hard_constraints.get("asks_for_cards") and shown:
        advisories.insert(0, NOT_KNOWN_IF_CARDS)
    if frame.hard_constraints.get("asks_for_unknown_rules") and frame.primary_intent != "visiting_rules" and shown:
        advisories.insert(0, NOT_KNOWN_RULES)
    not_on_record = frame.hard_constraints.get("asks_what_is_not_on_record", [])
    if frame.road and _asks_if_the_road_is_open(turn):
        not_on_record = [what for what in not_on_record if what != "opening_hours"]  # the answer begins with what is not known of it
    if not_on_record and _SAYS_IT_IS_NOT_KNOWN.isdisjoint(frame.hard_constraints) and not tells_what_happened(turn.clean_text):
        says_it_is_free = any(_says_there_is_no_fee(r) for r in shown if r is shown[0] or r.named_in_question)
        notes = {"opening_hours": NOT_KNOWN_HOURS, "prices": NOT_KNOWN_PRICES}
        advisories[:0] = [notes[what] for what in not_on_record if not (what == "prices" and says_it_is_free)]
    if frame.hard_constraints.get("asks_about_entry") and frame.entity_resolution_type != "ACTION_OR_SAFETY":
        advisories.insert(0, NOT_KNOWN_ENTRY)
    if has_food_allergy:
        advisories.insert(0, FOOD_ALLERGY)
    if "tells_where_somebody_is" not in frame.hard_constraints and _lacks_what_was_asked(turn, frame, asked_words, candidates, decision):
        advisories.insert(0, CLOSEST_RESULTS)

    # An emergency in words the rules do not know ends up here, so the numbers go with the answer
    is_word_meaning = decision.reason == "dictionary_meaning"
    wants_history = asks_about_history(turn.normalized_ar)
    tells_history = wants_history and any(c.history for c in shown[:MAX_SHOWN_RECORDS])
    nothing_understood = not frame.topic_recognised and not decision.accepted_candidates and not frame.named_entity_candidate
    about_a_visit = frame.hard_constraints.get("visit_topics", [])
    is_foreign_word = not (frame.has_english_words or turn.latin_text or frame.hard_constraints.get("governorate_ids")) and not (
        _ARABIC_LETTER_RE.search(turn.clean_text)
    )
    if frame.in_other_language:
        advisories.insert(0, OTHER_LANGUAGE)
    elif tells_what_happened(turn.clean_text) and frame.entity_resolution_type != "ACTION_OR_SAFETY":
        advisories.insert(0, EMERGENCY_NUMBERS_FIRST)
    elif (where := frame.hard_constraints.get("tells_where_somebody_is")) and (
        where == "inside" or not _is_a_dish(turn, decision.accepted_candidates)
    ):  # "where are my children in the caves?"
        advisories.insert(0, EMERGENCY_NUMBERS_FIRST)
    elif not frame.topic_recognised and calls_for_help(turn.clean_text) or nothing_understood and is_foreign_word and "service_not_on_record" not in frame.hard_constraints:  # not for "wifi?"
        advisories.insert(0, EMERGENCY_NUMBERS_FIRST)  # "ساعدوني السيارة عطلانة", "Hilfe!"
    elif frame.primary_intent == "is_it_safe" and not (
        asks_something(turn.clean_text)
        or frame.hard_constraints.get("governorate_ids") and "regions" not in frame.hard_constraints
        or frame.hard_constraints["whole_country"]
    ):
        advisories.insert(0, EMERGENCY_NUMBERS_FIRST)  # "خطر!" can come from somebody who is in danger
    elif frame.primary_intent == "visiting_rules" and (
        "lost_papers" in about_a_visit
        or ("entry" in about_a_visit or any(c.source_table == "traveler_facts" for c in shown)) and leaves_words_unread(asked_words)
    ):
        advisories.append(EMERGENCY_NUMBERS)
    elif frame.hard_constraints.get("crossings", {}).get("leaves_syria") or "offices" in frame.hard_constraints and not frame.topic_recognised:  # somebody may have to
        advisories.append(EMERGENCY_NUMBERS)
    elif (
        not frame.topic_recognised
        and not is_word_meaning
        and not tells_history
        and (frame.hard_constraints.get("says_more_than_a_name") or _says_more_than_a_name(turn, frame, decision.accepted_candidates) or not _only_names_a_place(asked_words, frame, decision.accepted_candidates))
    ):
        if frame.hard_constraints.get("warned_by_a_name") and not shown:
            advisories.insert(0, EMERGENCY_NUMBERS_FIRST)  # "تهت بأم باطنة": somebody who is lost there reads them before the warning
        else:
            advisories.append(EMERGENCY_NUMBERS)
    if frame.primary_intent == "medical_wellness" and frame.hard_constraints.get("warned_by_a_name") and EMERGENCY_NUMBERS_FIRST not in advisories:
        advisories.insert(0, EMERGENCY_NUMBERS_FIRST)  # "وين أقرب مشفى بحضر؟"

    first_plan = frame.hard_constraints.get("trip", {}).get("days_of")
    days_of_plan = retrieve_days_of_plan(first_plan, frame, db_path=db_path) if first_plan else []
    return EvidencePack(
        turn=turn,
        query_frame=frame,
        crag_verdict=decision.verdict,
        verified_records=decision.accepted_candidates,
        filtered_ui_sources=[_to_ui_source(c) for c in [*local_dishes, *decision.accepted_candidates]],
        policy_directives=directives,
        disclosures=list(decision.disclosures),
        area_advisories=advisories,
        live_handoff_links=decision.live_handoff_links,
        district_note_ar=district_ar,
        district_note_en=district_en,
        reason=decision.reason,
        top_places_instead=bool(top_places),
        local_dishes=local_dishes,
        days_of_plan=days_of_plan,
        asks_about_history=wants_history,
        fixed_text_only=(
            is_word_meaning
            or frame.in_other_language
            or has_food_allergy
            or bool(frame.road)
            or frame.primary_intent in ("money_and_payment", "is_it_safe", "visiting_rules")
            or tells_history
            or bool(days_of_plan)
            or any(a.reference_only for a in advisories)
        ),
    )


def render_sources_prompt(pack: EvidencePack) -> str:
    """Render concise, highest-score-first `<sources>` block for LLM narration (KV-safe)."""
    lines: List[str] = []
    if pack.policy_directives:
        lines.append("RULES: " + " | ".join(pack.policy_directives))
    if pack.district_note_ar:
        lines.append(f"[مناطق الطعام الموثقة] {pack.district_note_ar}")
    for dish in pack.local_dishes:
        lines.append(f"[أكلة محلية] {dish.name_ar}: {dish.summary_ar}")
    for idx, rec in enumerate(pack.verified_records[:MAX_SHOWN_RECORDS], start=1):
        badge = ""
        if rec.unesco_status == "inscribed":
            badge = f" [UNESCO Inscribed {rec.unesco_year or ''}]"
        elif rec.unesco_status == "tentative":
            badge = " [UNESCO Tentative List]"
        note = _before_you_go(rec)
        lines.append(
            f"[{idx}] ({rec.source_table}) {rec.name_ar} — {rec.governorate_label_ar}{badge}: "
            f"{f'{note} ' if note else ''}{rec.summary_ar}"
        )
    for link in pack.live_handoff_links:
        lines.append(f"[LIVE_LINK] {link['label']}: {link['url']}")
    if not lines:
        return ""
    return "<sources>\n" + "\n".join(lines) + "\n</sources>"


def _before_you_go(rec: RetrievedCandidate, *, is_en: bool = False, events_follow: bool = False) -> str:
    """Closed, damaged, restricted or reopened, and the dangers of the site or walk. Empty when nothing is recorded."""
    dated = rec.history.last_about_access if rec.history else None
    access = dated.line(is_en).rstrip(".") if dated else visit_note(rec.access_status)[1 if is_en else 0]
    if dated and events_follow:
        access = ""  # the newest event stands right below
    danger = safety_note(rec.safety_advisory, is_en=is_en) or site_danger_note(rec.site_advisory, is_en=is_en)
    return " ".join(x for x in (f"**{access}.**" if access else "", f"⚠️ {danger.rstrip('.')}." if danger else "") if x)


def visit_note_lines(pack: EvidencePack, *, is_en: bool = False) -> str:
    """What to know before going to the places of an answer, one per line, for text that a model wrote."""
    noted = ((rec, _before_you_go(rec, is_en=is_en)) for rec in pack.verified_records[:MAX_SHOWN_RECORDS])
    return "\n".join(f"• {(rec.name_en or rec.name_ar) if is_en else rec.name_ar}: {note}" for rec, note in noted if note)


def render_deterministic_answer(pack: EvidencePack, dialect: Optional[str] = None) -> str:
    """Render a high-quality, honest zero-LLM response strictly from `EvidencePack`, with its area warnings."""
    d = dialect or pack.turn.dialect
    beside_places = _advisories_beside_places(pack).values()
    around = [a for a in pack.area_advisories if a not in beside_places]
    if not PHOTO_FORBIDDEN.isdisjoint(pack.query_frame.hard_constraints.get("places_to_visit", ())):
        around = [a for a in around if a != no_bridge_photos()]  # it is the answer, see `_render_visiting_rules`
    body = _render_answer_body(pack, d)
    around = [a for a in around if a != EMERGENCY_NUMBERS or not {a.ar, a.en} & set(body.splitlines())]  # above the best-known places or the note on bus lines
    if pack.query_frame.hard_constraints.get("at_the_airport"):
        parts = ["I have no records of what there is at the airport. This is what I have about the rest of your question:" if d == "en" else "لا أملك سجلاً لما يوجد في المطار. هذا ما عندي عن باقي سؤالك:"]
    elif place := pack.query_frame.hard_constraints.get("no_road_to"):
        parts = [f"I have no record of a road to {place['en']}. This is what I have about the place:" if d == "en" else f"لا أملك سجلاً لطريق إلى {place['ar']}. هذا ما عندي عن المكان:"]
    else:
        parts = []
    if where := pack.query_frame.hard_constraints.get("where_it_is"):
        parts.append(where[d == "en"])
        if not pack.verified_records:
            body = "I have no places to visit on record there." if d == "en" else "لا أملك سجلاً لأماكن تزورها هناك."
    parts += [*_region_lines(pack, is_en=d == "en"), body, also_in_line(pack, is_en=d == "en")]
    return add_advisories("\n".join(filter(None, parts)), around, is_en=d == "en")


def _region_lines(pack: EvidencePack, *, is_en: bool) -> List[str]:
    """Which governorates "the coast" means here. An answer about safety names them itself."""
    frame = pack.query_frame
    names = frame.hard_constraints.get("regions", [])
    if not pack.verified_records or frame.primary_intent in ("is_it_safe", "money_and_payment", "visiting_rules"):
        return []
    if not set() < {r.governorate_id for r in pack.verified_records if r.governorate_id in GOVERNORATE_NAMES} <= set(governorates_of(names)):
        return []  # "تل ابيض بشمال سوريا" is one place, and people draw these borders in different ways
    lines = []
    for region in (REGIONS[name] for name in names):
        *first, last = (governorate_name(g, is_en=is_en) for g in region.governorates)
        where = f"{', '.join(first)} and {last}" if is_en else " و".join([*first, last])
        lines.append(f"**{region.name_en[0].upper()}{region.name_en[1:]}:** {where}." if is_en else f"**{region.name_ar}:** {where}.")
    return lines


def _advisories_beside_places(pack: EvidencePack) -> Dict[str, AreaAdvisory]:
    """Warnings, by governorate, that belong to one of several places with the same name.

    Above the answer, the warning about Shahba in As-Suwayda would read as if it were about Aleppo too.
    """
    if not pack.query_frame.same_name_governorates or len(pack.shown_governorates) < 2:
        return {}
    return {g: a for a in pack.area_advisories if a.reference_only for g in a.governorates if g in pack.shown_governorates}


def also_in_line(pack: EvidencePack, *, is_en: bool = False, written_by_model: str = "") -> str:
    """Says where else the name exists, so that the answer never picks one place silently.

    A model may leave out places that it was given, so its text is searched for their governorates.
    """
    others = [g for g in pack.same_name_choices if g not in pack.shown_governorates]
    if written_by_model:
        others = [g for g in pack.same_name_choices if governorate_name(g, is_en=is_en) not in written_by_model]
    if not others:
        return ""
    for_reference = " (for reference only, not for travel)" if is_en else " (للمعرفة فقط وليس للزيارة)"
    names = [governorate_name(g, is_en=is_en) + (for_reference if is_reference_only(g) else "") for g in others]
    if is_en:
        return f"ℹ️ The same or a similar name also exists in: {', '.join(names)}."
    return f"ℹ️ يوجد الاسم نفسه أو اسم مشابه أيضاً في: {'، '.join(names)}."


def _render_emergency(pack: EvidencePack, is_en: bool) -> str:
    """Fixed emergency text. A message in Latin letters gets English first and Arabic below it."""
    service = str(pack.query_frame.hard_constraints.get("emergency_service") or "ambulance")
    if is_en:
        return emergency_reply(service, is_en=True)
    if not _ARABIC_LETTER_RE.search(pack.turn.latin_text or pack.turn.clean_text):
        return f"{emergency_reply(service, is_en=True)}\n\n{emergency_reply(service)}"
    return emergency_reply(service)


def _render_answer_body(pack: EvidencePack, d: str) -> str:
    is_en = d == "en"
    shown = pack.verified_records[:MAX_SHOWN_RECORDS]
    has_stays = any(rec.source_table in _STAY_TABLES for rec in shown)
    has_lines = any(r.source_table == "city_transit_routes" for r in shown)
    intro = _DIALECT_GREETINGS.get(d, _DIALECT_GREETINGS["msa"])[1 if has_stays or has_lines else 0]
    if town := pack.query_frame.hard_constraints.get("no_places_in"):
        intro = f"I have no places to visit on record in {town[1]}. These are some of the nearest ones I know:" if is_en else f"لا أملك سجلاً لأماكن تزورها في {town[0]}. هذه بعض أقرب الأماكن التي أعرفها:"
    verdict = pack.crag_verdict
    intent = pack.query_frame.primary_intent

    if verdict == "OUT_OF_SCOPE":
        if is_en:
            return "I specialize in **Syria tourism only** (14 governorates) and cannot plan trips outside Syria."
        return "تخصصي هو **السياحة والتراث في سوريا فقط** (14 محافظة)، لذلك لا أستطيع تخطيط رحلات خارج سوريا."

    if verdict == "SAFETY_OVERRIDE":
        return _render_emergency(pack, is_en)

    if verdict == "CLARIFICATION_NEEDED":
        if intent == "city_commute":
            return (
                "Which city and starting/ending neighborhood do you need a *servis* / bus route for?"
                if is_en
                else "بأي مدينة ومن وين لوين بدك خط السرفيس أو المواصلات؟ (مثلاً: دمشق، من البرامكة للمزة)"
            )
        return (
            "Which Syrian city or governorate are you asking about?"
            if is_en
            else "بأي محافظة أو مدينة بسوريا عم تسأل؟"
        )

    if pack.query_frame.road:
        return _render_road(pack, is_en)

    if intent == "complaints_audit":
        if is_en:
            return (
                "For official tourism or restaurant bill complaints in Syria, contact **Labbaik** "
                "on **011137**, WhatsApp **+963934137137**, or email **137@mots.gov.sy**. "
                "Keep a photo of your receipt. You can draft and queue the complaint offline in the **Labbaik & Audit** tab "
                "(nothing is submitted automatically without your confirmation)."
            )
        return (
            f"{intro} لتقديم شكوى رسمية بخصوص مطعم أو فاتورة أو خدمة سياحية، الرقم الرسمي المعتمد "
            "لمركز **لبيك** هو **011137**، وواتساب **+963934137137**، والبريد **137@mots.gov.sy**. "
            "احتفظ بصورة الفاتورة، ويمكنك تجهيز مسودة الشكوى وحفظها دون إنترنت في تبويب **لبيك وتدقيق الفواتير** "
            "(لا يتم الإرسال التلقائي بدون تأكيدك)."
        )

    if intent == "medical_wellness":
        if is_en:
            return (
                "**Disclaimer:** This guide provides logistical travel information only and does NOT provide medical advice, diagnosis, or unverified clinic recommendations.\n"
                "For medical/wellness trips in Syria, verify Ministry of Health / Medical Syndicate licensing directly, plan extra recovery days, keep original medical reports, and save emergency **Ambulance 110**."
            )
        return (
            "**إخلاء مسؤولية:** هذا الدليل يقدّم معلومات لوجستية للسفر فقط، ولا يقدّم تشخيصاً أو استشارة طبية، كما لا يعرض عيادات غير متحقّق من ترخيصها رسمياً.\n"
            "• خطّط لأيام إقامة إضافية للمتابعة بعد الإجراء، واحتفظ بالتقارير الطبية الأصلية، وتحقّق من الترخيص عبر وزارة الصحة/النقابة المختصة.\n"
            "• للطوارئ الطبية داخل سوريا: **الإسعاف 110**."
        )

    if verdict == "CATEGORY_DISTRICT_FALLBACK" and pack.query_frame.near and shown:
        lines = [_places_to_eat_near(pack, is_en), *_record_lines(pack, is_en)]
        lines += [*_straight_line(shown, is_en), _FOOD_NOT_CHECKED[1 if is_en else 0]]
        return "\n".join(lines)

    if verdict == "CATEGORY_DISTRICT_FALLBACK":
        parts: List[str] = _local_dish_lines(pack, is_en)
        if is_en:
            if pack.district_note_en:
                parts.append(pack.district_note_en)
            parts.append(
                "No live commercial Top-5 restaurant ranking is bundled offline (avoiding unverified listings). "
                "For live listings, check **syrian.zone/mishwar**."
            )
            for rec in pack.verified_records[:3]:
                parts.append(f"• {rec.name_en or rec.name_ar}{_which_city(pack, rec, is_en)}{_how_far_outside(rec, is_en)} — {rec.summary_en or rec.summary_ar}")
            return "\n".join([*parts, *_straight_line(pack.verified_records[:3], is_en)])

        if pack.district_note_ar:
            parts.append(pack.district_note_ar)
        has_ranked = any(r.source_table == "evidence_rankings" for r in pack.verified_records)
        if has_ranked:
            parts.append("أبرز الخيارات الموثّقة حسب الأدلة العامة (تقييمات مرجعية غير حيّة — تحقّق من الساعات والأسعار محلياً):")
            for rec in pack.verified_records[:4]:
                parts.append(f"• {rec.name_ar}{_which_city(pack, rec, is_en)}{rec.summary_ar.removeprefix(rec.name_ar)}" if rec.source_table == "evidence_rankings" else f"• {rec.name_ar}{_how_far_outside(rec, is_en)}: {rec.summary_ar}")
            parts.append("وللمزيد من القوائم الحيّة: **مشوار — المساحة السورية (syrian.zone/mishwar)**.")
        else:
            parts.append(
                "لا تتوفر حالياً في القاعدة المحلية دون إنترنت قائمة تجارية حيّة ومحدّثة لأفضل 5 مطاعم أو الأسعار "
                "(لتجنب اقتراح معلومات غير متحقّق منها). يمكنك استعراض الدليل الحي عبر **مشوار — المساحة السورية (syrian.zone/mishwar)**."
            )
            if pack.verified_records:
                parts.append("ومن أبرز المأكولات أو المحطات الموثّقة:")
                for rec in pack.verified_records[:3]:
                    parts.append(f"• {rec.name_ar}{_how_far_outside(rec, is_en)}: {rec.summary_ar}")
        return "\n".join([*parts, *_straight_line(pack.verified_records[: 4 if has_ranked else 3], is_en)])

    if verdict == "UNKNOWN_NAMED_ENTITY":
        if pack.top_places_instead:
            return _render_top_places_instead(pack, is_en)
        if service := pack.query_frame.hard_constraints.get("service_not_on_record"):
            return _render_no_such_service(service, is_en)
        if pack.query_frame.unknown_kind:
            return _no_sight_of_this_kind(pack, is_en)
        if pack.query_frame.in_other_language:
            return ""  # `OTHER_LANGUAGE` above says it all
        entity = pack.query_frame.named_entity_candidate
        if is_en:
            if entity:
                return f"I do not have verified information about a place named «{entity}» in the offline Syria registry. Could you share a map link or the nearest town?"
            return "I could not find a verified record for that query in the offline Syria registry. Try searching by governorate or landmark name."
        if entity:
            return f"لا أملك معلومات موثّقة عن مكان باسم «{entity}» في السجل المحلي دون إنترنت. هل لديك رابط للموقع على الخريطة أو اسم أقرب منطقة؟"
        return "لم أجد سجلاً موثّقاً مطابقاً في القاعدة المحلية دون إنترنت. جرّب البحث باسم محافظة أو معلم معروف."

    if intent == "money_and_payment":
        return _render_facts(pack, is_en)
    if intent == "is_it_safe":
        return _render_safety(pack, is_en)
    if intent == "visiting_rules":
        return _render_visiting_rules(pack, is_en)

    if "trip" in pack.query_frame.hard_constraints:
        return _render_trip(pack, is_en)
    if "sights_of_syria" in pack.query_frame.hard_constraints:
        return _render_sights_of_syria(pack, is_en)

    # CORRECT verdict: render verified records cleanly
    markets = _markets_for_these_goods(pack, is_en)
    lines = [_no_sight_of_this_kind(pack, is_en) or "\n".join(filter(None, [_without_the_unwanted(pack, is_en), markets])) or intro, *_record_lines(pack, is_en)]
    if asks_what_happened(pack.turn.normalized_ar) and shown[0].source_table in SIGHT_TABLES and not any(r.history for r in shown):
        lines.append(
            "ℹ️ I have no dated record yet of what happened at this place."
            if is_en
            else "ℹ️ لا أملك بعد سجلاً مؤرّخاً لما جرى في هذا المكان."
        )
    lines += _straight_line(shown, is_en)
    if has_lines:
        lines[0] = _which_bus_lines(pack, is_en) or lines[0]
        if EMERGENCY_NUMBERS in pack.area_advisories:
            lines.append(EMERGENCY_NUMBERS.en if is_en else EMERGENCY_NUMBERS.ar)  # before the note, see `render_deterministic_answer`
        lines.append(_LINES_NOT_CHECKED[is_en])
    if has_stays:
        notes = [note for note in (_no_hotel_there(pack, is_en), _what_the_hotels_have(pack, is_en)) if note]
        lines[0] = f"{'. '.join(notes)}:" if notes else intro
        lines.append(_STAYS_NOT_CHECKED[1 if is_en else 0])
    return "\n".join(lines)


def _which_bus_lines(pack: EvidencePack, is_en: bool) -> str:
    """Says whether a line goes all the way, above the lines that stop where the question says."""
    found = pack.query_frame.hard_constraints.get("bus_lines")
    if not found:
        return ""
    fare = ("لا أعرف الأجرة الحالية. ", "I do not know the current fare. ")[is_en] if found["asks_the_fare"] else ""
    times = ("لا أعرف المواعيد. ", "I do not know when the buses run. ")[is_en] if found["asks_the_times"] else ""
    cities = [GOVERNORATE_NAMES[g][is_en] for g in found["governorates"]]
    names = (" and " if is_en else " و").join(found["en" if is_en else "ar"])
    place = (" and " if is_en else " و").join(cities)
    if not names and found["names_another_place"]:
        said = (f"لا أعرف خطاً يمر هناك. هذه خطوط أخرى مسجّلة في {place}:", f"I know no line that stops there. Other lines on record in {place}:")
    elif not names:
        said = (
            f"خطوط الباص والسرفيس المسجّلة في {place}: {found['on_record']}. اكتب إلى أين تريد الذهاب لأبحث عن الخطوط التي تمر هناك، أو اكتب المدينتين إن كنت مسافراً إلى مدينة أخرى. بعضها:",
            f"Bus and microbus lines on record in {place}: {found['on_record']}. Tell me where you want to go, and I look for the lines that stop there, or name both cities for a trip to another city. Some of them:",
        )
    elif found["names_another_place"]:
        said = (f"لا أعرف خطاً يصل إلى كل مكان ذكرته. هذه الخطوط تمر عند {names}:", f"I know no line that goes all the way. These stop at {names}:")
    elif len(found["ar"]) > 1 and not found["is_direct"]:
        said = (f"لا أعرف خطاً يمر عند {names} معاً. هذه الخطوط تمر عند واحد منهما:", f"I know no line that stops at both {names}. These stop at one of them:")
    elif len(cities) > 1 and set(found["governorates"]) != {"damascus", "rif_dimashq"}:
        said = (f"في أي مدينة أنت؟ هناك خطوط تمر عند {names} في {'، '.join(cities)}:", f"Which city are you in? Lines on record stop at {names} in {', '.join(cities)}:")
    else:
        said = (f"خطوط مسجّلة في {place} تمر عند {names}:", f"Lines on record in {place} that stop at {names}:")
    return fare + times + said[is_en]


def _places_to_eat_near(pack: EvidencePack, is_en: bool) -> str:
    """Says whether the places below are there, or only the nearest ones that the guide knows."""
    near = {BRACKETS_RE.sub("", p.name_en if is_en else p.name_ar).strip(): p.nearest_km for p in pack.query_frame.near}
    arabic, english = _NO_PLACE_FOR[pack.query_frame.primary_intent]
    if unknown := _distance_not_known(near, is_en):
        return f"{unknown}:"
    if without := [name for name, km in near.items() if km > IN_THE_PLACE_KM]:
        if is_en:
            return f"I know no {english} in or near {' or '.join(without)}. These are the nearest places I know:"
        return f"لا أعرف {arabic} في {' ولا في '.join(without)} أو بالقرب. هذه أقرب الأماكن التي أعرفها:"
    names = (" and " if is_en else " و").join(near)
    return f"In or near {names} I know:" if is_en else f"في {names} أو بالقرب أعرف:"


def _distance_not_known(near: Mapping[str, Optional[float]], is_en: bool) -> str:
    unknown = next((name for name, km in near.items() if km is None), None)
    if unknown is None:
        return ""
    return f"I do not know how far these are from {unknown}" if is_en else f"لا أعرف كم تبعد هذه الأماكن عن {unknown}"


def _no_hotel_there(pack: EvidencePack, is_en: bool) -> str:
    """Says so when the question names no place, one that no record knows, or one without a hotel, above the hotels elsewhere."""
    if pack.query_frame.hard_constraints.get("where_not_understood"):
        if is_en:
            return "I could not tell where you want to stay, so these are in Damascus. Name the town or quarter, and I will list the nearest ones"
        return "لم أعرف من سؤالك أين تريد الإقامة، لذلك هذه أماكن في دمشق. اكتب اسم المدينة أو الحي لأعطيك الأقرب إليه"
    near = {(p.name_en if is_en else p.name_ar): p.nearest_km for p in pack.query_frame.near}
    if unknown := _distance_not_known(near, is_en):
        return unknown
    without = [name for name, km in near.items() if km > IN_THE_PLACE_KM]
    if not without:
        return ""
    names = (" or " if is_en else " ولا قرب ").join(BRACKETS_RE.sub("", name).strip() for name in without)
    if is_en:
        return f"I know no place to stay near {names}. These are the nearest ones I know"
    return f"لا أعرف مكان إقامة قرب {names}. هذه أقرب الأماكن التي أعرفها"


def _what_the_hotels_have(pack: EvidencePack, is_en: bool) -> str:
    """Says which wishes no record speaks about, "فندق فيه مسبح", and that a price class is no price."""
    frame = pack.query_frame
    names = [wish.name_en if is_en else wish.name_ar for wish in map(wish_called, frame.unknown_wishes) if wish not in _PRICE_WISHES]
    is_one = len(pack.verified_records) == 1
    if names and is_en:
        return f"My records do not say {'whether it has' if is_one else 'which of these have'} {' or '.join(names)}. Ask before you book"
    if names:
        return f"لا تذكر سجلاتي {'إن كان فيه' if is_one else 'أي هذه الأماكن فيه'} {' أو '.join(names)}. اسأل قبل الحجز"
    if missing := [w for w in PRICE_CLASSES if w in frame.unknown_wishes]:  # The records know the class of nearly every hotel
        arabic, english = {"cheap": ("الاقتصادية", "budget"), "luxury": ("الفاخرة", "luxury")}[missing[0]]
        return f"None of these is in the {english} price class in my records" if is_en else f"ليس بين هذه الأماكن ما هو من الفئة {arabic} في سجلاتي"
    if any(w in PRICE_CLASSES for w in frame.stay_wishes):
        return "I do not know the prices of today, only the price class in my records" if is_en else "لا أعرف أسعار اليوم، بل فئة السعر في سجلاتي فقط"
    return ""



_TRAIN_RE = re.compile(r"قطار|سكة|(?<!\w)trains?(?!\w)|railway")
_ROAD_NOT_CHECKED = (
    "ℹ️ المسافة والوقت تقديريان، ولا أعرف حالة الطريق الآن. اسأل السائق أو الكراج قبل أن تنطلق.",
    "ℹ️ Distance and time are estimates, and I do not know the state of the road now. Ask the driver or the bus station before you leave.",
)


def _asks_if_the_road_is_open(turn: NormalizedTurn) -> bool:
    return bool(_ROAD_STATE_RE.search(turn.normalized_ar.replace("ة", "ه")))


_BORDER_NOT_CHECKED = (
    "ℹ️ لا أعرف أي معبر مفتوح اليوم، وقد توجد معابر أخرى، ولا أملك شروط الدخول. تحقّق من ذلك قبل السفر، واسأل سفارة البلد الذي تتوجّه إليه.",
    "ℹ️ I do not know which crossing is open today, there may be others, and I do not have the rules for entering. Check before you travel, and ask the embassy of the country that you are going to.",
)
_ROAD_STATE_UNKNOWN = (
    "ℹ️ لا أعرف حالة الطريق الآن. اسأل السائق أو الكراج قبل أن تنطلق. المسافة والوقت هنا تقديريان.",
    "ℹ️ I do not know the state of the road now. Ask the driver or the bus station before you leave. Distance and time are estimates.",
)
# "Is it open?", "is it safe?": the answer starts with what the guide does not know
_ROAD_STATE_RE = re.compile(
    r"(?<!\w)(?:ال|و)?(?:مفتوح|مفتوحه|سالك|سالكه|مقطوع|مقطوعه|مسكر|مسكره|مغلق|مغلقه|امن|امنه|امان|خطر|خطير|خطيره|وضع|حاله|"
    r"open|closed|blocked|safe|dangerous|condition)(?!\w)"
)


_BY_BOAT_RE = re.compile(r"(?<!\w)(?:by|only) (?:boat|ferry)")


def _render_road(pack: EvidencePack, is_en: bool) -> str:
    """The way between two places, the ways to one place, or the crossings to another country."""
    destination = [r for r in pack.verified_records if r.source_table in SIGHT_TABLES and r.category != BORDER_CROSSING]
    limit = len(pack.verified_records) if pack.query_frame.road == "abroad" else MAX_SHOWN_RECORDS
    records = [r for r in pack.verified_records if r not in destination][:limit]
    named = [((r.name_en if is_en else r.name_ar), (r.summary_en if is_en else r.summary_ar)) for r in records]
    asks_state = _asks_if_the_road_is_open(pack.turn)
    state = (_ROAD_STATE_UNKNOWN if asks_state else _ROAD_NOT_CHECKED)[is_en]
    before = [f"• {(r.name_en or r.name_ar) if is_en else r.name_ar}: {note}" for r in destination if (note := _before_you_go(r, is_en=is_en))][:1]  # the best record with a note
    if pack.query_frame.road == "abroad":
        first = (
            "I only have roads inside Syria. These are the border crossings on that side:"
            if is_en
            else "لا أملك إلا طرقاً داخل سوريا. هذه المعابر الحدودية من تلك الجهة:"
        )
        asked = pack.query_frame.hard_constraints["crossings"]
        if asked["called"] == 1:
            first = "This is what I have about the crossing:" if is_en else "هذا ما عندي عن المعبر:"
        elif asked["called"] or not asked["country"]:
            first = "These are the border crossings in my records:" if is_en else "هذه المعابر الحدودية في سجلاتي:"
        if asked["is_unknown"]:
            first = f"{'I have no record of that crossing.' if is_en else 'لا أملك سجلاً لهذا المعبر.'} {first}"
        if asked["may_come_by_air"]:
            first = f"{'I have no records of flights.' if is_en else 'لا أملك سجلاً للرحلات الجوية.'} {first}"
        crossings = [first, *(f"• {name}: {text}" for name, text in named)]
        return "\n".join([_BORDER_NOT_CHECKED[is_en], *before, *crossings] if asks_state else [*crossings, *before, _BORDER_NOT_CHECKED[is_en]])
    if pack.query_frame.road in ("to", "from", "towns", "region", "unrecorded"):
        if pack.query_frame.road == "to":
            first = "Where do you start from? These are the roads I have:" if is_en else "من أين تنطلق؟ هذه الطرق المسجّلة عندي:"
            if beside := pack.query_frame.hard_constraints.get("beside_the_road"):
                first = _near_the_end_of_these_roads(beside, is_en)
        elif pack.query_frame.road == "from":
            first = "Where do you want to go? These are some of the roads I have from there:" if is_en else "إلى أين تريد الذهاب؟ هذه بعض الطرق المسجّلة عندي من هناك:"
        elif pack.query_frame.road == "towns":
            first = "These are the nearest cities and towns in my records:" if is_en else "هذه أقرب المدن والبلدات في سجلاتي:"
        elif pack.query_frame.road == "region":
            first = "These are the roads I have:" if is_en else "هذه الطرق المسجّلة عندي:"
        else:
            first = (
                "I have no record of that road. These are the roads I have to the same place:"
                if is_en
                else "لا أملك سجلاً لهذا الطريق. هذه الطرق المسجّلة عندي إلى المكان نفسه:"
            )
            if km := pack.query_frame.hard_constraints.get("straight_km"):
                no_road, others = first.split(". ", 1)
                first = f"{no_road}. {f'It is about {km} km in a straight line' if is_en else f'المسافة نحو {km} كم بخط مستقيم'}. {others}"
        roads = [first, *(f"• {name}: {text}" for name, text in named)]
        roads += _lines_that_stop_there(pack.query_frame.hard_constraints.get("beside_the_road", {}), is_en)
        roads += [f"• {r.name_en}: {r.summary_en}" if is_en else f"• {r.name_ar}: {r.summary_ar}" for r in destination[:1] if _BY_BOAT_RE.search(r.summary_en)]  # Arwad has no bridge
        return "\n".join([state, *before, *roads] if asks_state else [*roads, *before, state])
    (way, text), *stations = named
    lines = [*_beside_the_road(pack, is_en), f"**{way}:** {text}"]
    if stations:
        lines.append(f"{'🚌 Coaches and buses' if is_en else '🚌 البولمان والباصات'} {records[0].extra['first_leg_en' if is_en else 'first_leg_ar']}: {' / '.join(name for name, _ in stations)}.")
    if _TRAIN_RE.search(pack.turn.normalized_ar):
        lines.append("I have no information about trains." if is_en else "لا أملك معلومات عن القطارات.")
    if SERVICES[FLIGHT].asked.search(pack.turn.normalized_ar.replace("ة", "ه")):
        lines.append("I have no information about airports and flights." if is_en else "لا أملك معلومات عن المطارات والرحلات الجوية.")
    return "\n".join([state, *before, *lines] if asks_state else [*lines, *before, state])


def _near_the_end_of_these_roads(found: Dict[str, Any], is_en: bool) -> str:
    """ "How do I get to Bloudan?": the roads to the nearest town that has one."""
    if is_en:
        where = f"{found['name_en']} is in {found['town_en']}. I have no directions inside the city." if found["is_in_town"] else f"I have no record of a road to {found['name_en']}. It lies about {found['km']} km from {found['town_en']} in a straight line."
        return f"{where} Where do you start from? These are the roads I have to {found['town_en']}:"
    where = f"{found['name_ar']} في {found['town_ar']}. لا أملك وصفاً للطريق داخل المدينة." if found["is_in_town"] else f"لا أملك سجلاً لطريق إلى {found['name_ar']}. يبعد المكان نحو {found['km']} كم بخط مستقيم عن {found['town_ar']}."
    return f"{where} من أين تنطلق؟ هذه الطرق المسجّلة عندي إلى {found['town_ar']}:"


def _lines_that_stop_there(found: Dict[str, Any], is_en: bool) -> List[str]:
    if not (lines := found.get("lines")):
        return []
    if is_en:
        return [f"🚐 Bus lines on record that stop at {found['stop_en']}: {'; '.join(en for _, en in lines)}. They come from public lists, so ask the driver before you get in."]
    return [f"🚐 خطوط مسجّلة تمر عند {found['stop_ar']}: {'؛ '.join(ar for ar, _ in lines)}. مصدرها قوائم عامة، فاسأل السائق قبل أن تركب."]


def _beside_the_road(pack: EvidencePack, is_en: bool) -> List[str]:
    """Why the answer to "from Homs to Jaramana" is the road to Damascus."""
    found = pack.query_frame.hard_constraints.get("beside_the_road")
    if not found:
        return []
    from_or_to = ("from", "من") if found["is_start"] else ("to", "إلى")
    if is_en:
        where = f"It is in {found['town_en']}" if found["is_in_town"] else f"It lies about {found['km']} km from {found['town_en']} in a straight line"
        return [f"I have no record of a road {from_or_to[0]} {found['name_en']}. {where}, and this is the road {'from there' if found['is_start'] else 'there'}:"]
    where = f"المكان في {found['town_ar']}" if found["is_in_town"] else f"يبعد المكان نحو {found['km']} كم بخط مستقيم عن {found['town_ar']}"
    return [f"لا أملك سجلاً لطريق {from_or_to[1]} {found['name_ar']}. {where}، وهذا الطريق {from_or_to[1]} هناك:"]


def _render_facts(pack: EvidencePack, is_en: bool) -> str:
    """Facts for the whole country, each with the day of its last check."""
    lines: List[str] = []
    for rec in pack.verified_records:
        fact = f"**{rec.name_en}:** {rec.summary_en}" if is_en else f"**{rec.name_ar}:** {rec.summary_ar}"
        lines += [fact, _last_checked([rec], is_en)]
    return "\n".join(lines)


_SECURITY_UNKNOWN = (
    "ℹ️ لا أعرف الوضع الأمني اليوم{where}، فلا أستطيع أن أقول لك إن ذلك آمن. هذا ما عندي:",
    "ℹ️ I do not know the security situation{where} today, so I cannot tell you that it is safe. This is what I have:",
)
_WHETHER_TO_GO_UNKNOWN = (
    "ℹ️ لا أعرف الوضع الأمني اليوم{where}، فلا أستطيع أن أقول لك هل تذهب أم لا. هذا ما عندي:",
    "ℹ️ I do not know the security situation{where} today, so I cannot tell you whether to go. This is what I have:",
)
_NEWS_UNKNOWN = (
    "ℹ️ لا أتابع أخبار اليوم، فلا أعرف ما يحدث الآن{where}. هذا ما عندي، بتاريخه:",
    "ℹ️ I do not follow today's news, so I do not know what is happening{where} now. This is what I have, with dates:",
)


def _render_safety(pack: EvidencePack, is_en: bool) -> str:
    """First what the guide does not know, then dated facts and where to check. Never a list of sights: it would read as a yes."""
    facts = [r for r in pack.verified_records if r.source_table == "traveler_facts"]
    places = [r for r in pack.verified_records if r not in facts]
    asked = places or [r for r in facts if r.extra["topic"] == "area_situation"]
    names = [(r.name_en or r.name_ar) if is_en else r.name_ar for r in asked]
    if not places and (town := pack.query_frame.hard_constraints.get("town_that_may_be_unsafe")):
        names = [town[1] if is_en else town[0]]
    if not names and pack.query_frame.hard_constraints["whole_country"]:
        names = ["Syria" if is_en else "سوريا"]
    where = f" {'in' if is_en else 'في'} {(' or ' if is_en else ' أو ').join(names)}" if names else ""
    asks = pack.query_frame.hard_constraints
    # Above the answer about As-Suwayda and Quneitra stands that travel there is not advised
    may_go = asks["asks_whether_to_go"] and not any(is_reference_only(r.governorate_id) for r in asked)
    opening = _NEWS_UNKNOWN if asks["asks_for_news"] else _WHETHER_TO_GO_UNKNOWN if may_go else _SECURITY_UNKNOWN
    lines = [opening[is_en].format(where=where)]
    lines += [f"• {(r.name_en or r.name_ar) if is_en else r.name_ar}: {note}" for r in places if (note := _before_you_go(r, is_en=is_en))]
    lines += [f"• **{r.name_en if is_en else r.name_ar}:** {r.summary_en if is_en else r.summary_ar}" for r in facts]
    lines += [_last_checked(facts, is_en)] if facts else []
    if may_go and not places and len(asked) == 1:
        # The sights stay one question away, so that they do not read as a yes
        lines.append(f"To see what there is to visit, ask me: “What can I see in {names[0]}?”" if is_en else f"لتعرف ما يُزار هناك، اسألني: «شو في ب{names[0]}؟»")
    return "\n".join(lines)


_ABOUT_A_VISIT = {
    "clothes": ("اللباس", "clothes"), "shoes": ("خلع الحذاء", "taking off shoes"), "photos": ("التصوير", "photos"), "behaviour": ("آداب السلوك", "manners"),
    "who_may_enter": ("الدخول", "who may go in"), "packing": ("ما تأخذه معك", "what to take with you"), "swimwear": ("لباس السباحة", "swimwear"), "ramadan": ("رمضان", "Ramadan"), "papers": ("الأوراق التي تحملها معك", "the papers to carry"),
}


def _render_visiting_rules(pack: EvidencePack, is_en: bool) -> str:
    """What to wear and how to behave: what holds in the whole country, then the records of mosques, churches, synagogues, shrines and bathhouses."""
    rules = [r for r in pack.verified_records if r.category == VISITING_RULES]
    facts = [r for r in pack.verified_records if r.source_table == "traveler_facts"]
    places = [r for r in pack.verified_records if r not in rules and r not in facts]
    asks = pack.query_frame.hard_constraints
    topics = asks["visit_topics"]
    if not facts and ABOUT_TRAVEL_PAPERS.issuperset(topics):
        texts = [NOT_KNOWN_ENTRY if topic == "entry" else LOST_PAPERS for topic in topics]
        return "\n".join(t.en if is_en else t.ar for t in texts)
    lines: List[str] = []
    if not PHOTO_FORBIDDEN.isdisjoint(asks["places_to_visit"]):
        warning = no_bridge_photos()
        lines += [warning.en if is_en else warning.ar]
    if "bridge" in asks["places_to_visit"]:
        lines.append(
            "For bridges in the rest of Syria I have no verified rule, so ask before you take a picture." if is_en
            else "لا أملك قاعدة موثّقة عن تصوير الجسور في باقي سوريا، فاسأل قبل أن تصوّر."
        )
    if {"clothes", "packing"} & set(topics) and mentions_the_weather(pack.turn.normalized_ar):
        lines.append("I have no weather records. Look at a forecast before you pack." if is_en else "لا أملك سجلات عن الطقس. راجع نشرة الطقس قبل أن تحضّر ثيابك.")
    if "packing" in topics:
        lines.append("I have no packing list. These facts matter for what you take with you:" if is_en else "لا أملك قائمة بما تأخذه معك. هذه معلومات تفيدك وأنت تحضّر أغراضك:")
    if "who_may_enter" in topics:
        lines.append("ℹ️ I have no verified information about who may go in and when. Ask at the entrance." if is_en else "ℹ️ لا أملك معلومات موثّقة عمّن يُسمح له بالدخول ومتى. اسأل عند المدخل.")
    lines += [f"**{r.name_en if is_en else r.name_ar}:** {r.summary_en if is_en else r.summary_ar}" for r in facts]
    if unknown := asks.get("unknown_rules"):
        about = (" and " if is_en else " و").join(dict.fromkeys(_ABOUT_A_VISIT[t][is_en] for t in unknown))
        if len(places) == 1:
            about += f" at {places[0].name_en or places[0].name_ar}" if is_en else f" في {places[0].name_ar}"
        lines.append(
            f"ℹ️ I have no verified information about {about}. This is what I have for places of worship:" if is_en
            else f"ℹ️ لا أملك معلومات موثّقة عن {about}. هذا ما عندي عن أماكن العبادة:"
        )
    for rule in rules:
        name = places[0] if len(places) == len(rules) == 1 else rule
        lines.append(f"**{(name.name_en or name.name_ar) if is_en else name.name_ar}**")
        said = rule.extra["lines_en" if is_en else "lines_ar"]
        lines += [f"• {line}" for line in (said if {"clothes", "behaviour", "who_may_enter"} & set(topics) else said[-1:])]  # the last one is on shoes and photos
    lines += [f"• {(p.name_en or p.name_ar) if is_en else p.name_ar}: {note}" for p in places if (note := _before_you_go(p, is_en=is_en))]
    if rules:
        lines.append("The rules can differ from place to place, so ask at the entrance." if is_en else "قد تختلف القواعد من مكان إلى آخر، فاسأل عند المدخل.")
    if facts:
        lines.append(_last_checked(facts, is_en))
    return "\n".join(lines)


def _last_checked(facts: List[RetrievedCandidate], is_en: bool) -> str:
    """The oldest day of a check, and that the facts can be out of date once one of them has ended."""
    checked = date_text(min(r.extra["checked_at"] for r in facts), is_en=is_en)
    is_out_of_date = any(r.extra["is_out_of_date"] for r in facts)
    if is_en:
        return f"Last checked: {checked}.{' This can have changed since, so ask locally.' if is_out_of_date else ''}"
    return f"آخر تحقّق: {checked}.{' قد تكون المعلومات تغيّرت منذ ذلك اليوم، فاسأل محلياً.' if is_out_of_date else ''}"


def _render_top_places_instead(pack: EvidencePack, is_en: bool) -> str:
    """Says first that nothing matches. An emergency in unknown words gets its numbers before any place to visit."""
    lines = [_no_sight_of_this_kind(pack, is_en) or ("I found no record that matches your question." if is_en else "لم أجد سجلاً يطابق سؤالك.")]
    if EMERGENCY_NUMBERS in pack.area_advisories:
        lines.append(EMERGENCY_NUMBERS.en if is_en else EMERGENCY_NUMBERS.ar)
    where = governorate_name(pack.verified_records[0].governorate_id, is_en=is_en)
    lines.append(f"These are the best-known places in {where}:" if is_en else f"وهذه أشهر الأماكن في {where}:")
    return "\n".join([*lines, *_record_lines(pack, is_en), *_straight_line(pack.verified_records[:MAX_SHOWN_RECORDS], is_en)])


def _no_sight_of_this_kind(pack: EvidencePack, is_en: bool) -> str:
    """ "I know no monasteries in Latakia", and what is shown instead."""
    frame = pack.query_frame
    if not frame.unknown_kind:
        return ""
    unknown, where = KINDS[frame.unknown_kind], [governorate_name(g, is_en=is_en) for g in frame.unknown_kind_in]
    said = f"I know no {unknown.unknown_en} in {' or '.join(where)}." if is_en else f"لا أعرف {unknown.unknown_ar} في {' أو '.join(where)}."
    if frame.shown_kind == frame.unknown_kind:
        return f"{said} These are the nearest that I know:" if is_en else f"{said} هذه أقرب ما أعرفه:"
    if frame.shown_kind:
        shown = KINDS[frame.shown_kind]
        return f"{said} I know these {shown.unknown_en} there:" if is_en else f"{said} لكني أعرف هناك {shown.unknown_ar}:"
    if pack.verified_records and not pack.top_places_instead:  # in the other governorate, or of the other kind that was asked about
        return f"{said} This is what I do know:" if is_en else f"{said} وهذا ما أعرفه:"
    return said


def _straight_line(shown: List[RetrievedCandidate], is_en: bool) -> List[str]:
    return [_STRAIGHT_LINE[1 if is_en else 0]] if any(r.extra.get("says_how_far") for r in shown) else []


def _markets_for_these_goods(pack: EvidencePack, is_en: bool) -> str:
    """Says that the records know the markets, not the shops or what is on sale today."""
    asked = pack.query_frame.hard_constraints
    if not asked.get("lists_markets"):
        return ""
    names = [GOODS[g].name_en if is_en else GOODS[g].name_ar for g in asked["goods"]]
    if asked.get("no_market_for_these_goods"):
        goods = " and ".join(names) if is_en else " و".join(names)
        return f"I have no recorded market for {goods} here. These are the markets that I have:" if is_en else f"لا أملك هنا سوقاً مسجّلاً يُعرف ب{goods}. هذه الأسواق المسجّلة عندي:"
    if is_en:
        return f"Markets that my records know for {' and '.join(names)}. I have no verified shops or prices:" if names else "The markets in my records. I have no verified shops or prices:"
    return f"أسواق تُعرف في سجلاتي ب{' و'.join(names)}. لا أملك محلات أو أسعاراً موثّقة:" if names else "هذه الأسواق المسجّلة عندي. لا أملك محلات أو أسعاراً موثّقة:"


def _without_the_unwanted(pack: EvidencePack, is_en: bool) -> str:
    """Says what the list leaves out, so that a phrase that was read wrongly does not go unseen."""
    left_out = pack.query_frame.hard_constraints.get("left_out")
    if not left_out:
        return ""
    return f"Here is what I have, without {' or '.join(f'“{p}”' for p in left_out)}:" if is_en else f"هذا ما عندي، من دون {' و'.join(f'«{p}»' for p in left_out)}:"


def _local_dish_lines(pack: EvidencePack, is_en: bool) -> List[str]:
    several = len(pack.query_frame.governorate_ids) > 1
    lines = []
    for dish in pack.local_dishes:
        where = f" — {governorate_name(dish.governorate_id, is_en=is_en)}" if several else ""
        lines.append(f"• {dish.name_en or dish.name_ar}{where}: {dish.summary_en or dish.summary_ar}" if is_en else f"• {dish.name_ar}{where}: {dish.summary_ar}")
    return [("**Local dishes:**" if is_en else "**أكلات محلية:**"), *lines] if lines else []


def _which_city(pack: EvidencePack, rec: RetrievedCandidate, is_en: bool) -> str:
    """For "مطاعم حمص وحماة", in which of the two a place to eat is."""
    if len(pack.query_frame.governorate_ids) < 2 or rec.source_table != "evidence_rankings":
        return ""
    return f"{', ' if is_en else '، '}{governorate_name(rec.governorate_id, is_en=is_en)}"


def _how_far_outside(rec: RetrievedCandidate, is_en: bool) -> str:
    return rec.extra.get("outside_en" if is_en else "outside_ar", "")


def _render_no_such_service(service: str, is_en: bool) -> str:
    asked = SERVICES[service]
    if service == FLIGHT:
        return (
            "I have no records of airports and flights, so I do not know which flights there are or whether an airport is open today. Ask the airline before you travel." if is_en
            else "لا أملك سجلاً للمطارات والرحلات الجوية، فلا أعرف الرحلات المتوفرة ولا إن كان المطار مفتوحاً اليوم. اسأل شركة الطيران قبل السفر."
        )
    if service == EMBASSY:
        return (
            "I have no records of embassies and consulates. The address and the phone number are on the official website of that country's foreign ministry. If your country has no embassy in Syria, its foreign ministry says who can help you." if is_en
            else "لا أملك سجلاً للسفارات والقنصليات. تجد العنوان ورقم الهاتف على الموقع الرسمي لوزارة خارجية ذلك البلد. وإن لم تكن لبلدك سفارة في سوريا، فوزارة خارجيته تدلّك على من يساعدك."
        )
    if is_en:
        rest = "Try asking at the nearest restaurant, hotel or mosque. If you mean a historic bathhouse, write the name of the city, such as “hammams in Aleppo”." if service == "toilet" else "Ask at your hotel, or somebody nearby."
        return f"I have no records of {asked.name_en}. {rest}"
    rest = "جرّب أن تسأل في أقرب مطعم أو فندق أو جامع. وإن كنت تقصد حمّاماً تاريخياً، فاكتب اسم المدينة، مثل: «حمامات حلب»." if service == "toilet" else "اسأل في فندقك أو أحد المارّة."
    return f"لا أملك سجلاً {asked.name_ar}. {rest}"


def _render_trip(pack: EvidencePack, is_en: bool) -> str:
    """The travel plans on record with the best-known places, or the months that the plans are for."""
    trip = pack.query_frame.hard_constraints["trip"]
    if "town" in trip:
        return _render_plans_through_a_town(pack, is_en)
    either = trip["of_a_region"] or not trip["goes_to_all"]
    where = ((" or " if is_en else " أو ") if either else (" and " if is_en else " و")).join(governorate_name(g, is_en=is_en) for g in trip["where"])
    plans = [r for r in pack.verified_records if r.source_table == "multi_day_itineraries"]
    lines = [f"• {r.name_en if is_en else r.name_ar}: {r.summary_en if is_en else r.summary_ar}" for r in plans]
    months = months_text(trip["recorded_months"], is_en=is_en)
    if trip["kind"] != PLAN:
        if is_en:
            said = f"Most travel plans in my records{f' with {where}' if where else ''} are for {months}."
            unknown = f"I have no weather records{f' for {where}' if where else ''}. Look at a forecast before you travel."
        else:
            said = f"أغلب خطط الرحلات في سجلاتي{f' التي تمرّ في {where}' if where else ''} هي لأشهر {months}."
            unknown = f"لا أملك سجلات عن الطقس{f' في {where}' if where else ''}. راجع نشرة الطقس قبل السفر."
        if trip["kind"] == WEATHER:
            return f"{unknown}\n{said}"
        return "\n".join([" ".join([said, *_whether_in_these_months(trip, is_en)]), *lines, unknown])
    each_day, places = _days_of_plan(pack, is_en), [place for day in pack.days_of_plan for part in day.parts.values() for place in part]
    known = [r for r in pack.verified_records[len(plans):] if not any(r.described_by[1] == p.slug or r.history and r.history == p.history for p in places)]
    days, sights = trip["days"], _record_lines(pack.model_copy(update={"verified_records": known}), is_en, limit=len(known))
    exact = [r for r in plans if days and f"({days} " in (r.name_en)]
    length = (f" for {days} days" if days > 1 else " for one day") if days and is_en else {1: " ليوم واحد", 2: " ليومين"}.get(days, f" لمدة {days} {'أيام' if days < 11 else 'يوماً'}") if days else ""
    if not trip["goes_to_all"]:
        days, length = None, ""
    if is_en:
        there, known_for = f" in {where}" if where else "", f"{'Other well-known' if len(known) < len(pack.verified_records) - len(plans) else 'The best-known'} places in {where}:"
        head = f"I have no plan{length}{there}. These come nearest:" if days and not exact else f"The travel plans in my records{f' with {where}' if where else ''}:"
        end = "These are outlines, without prices, bookings or opening hours. " + ("For the days of another plan, write its name." if each_day and len(plans) > 1 else "Ask me about each stop, such as “What is there in Homs?”" if each_day or not plans else f"For the places of each day, write “{plans[0].name_en}”.")
    else:
        there, known_for = f" في {where}" if where else "", f"{'أماكن أخرى معروفة' if len(known) < len(pack.verified_records) - len(plans) else 'أشهر الأماكن'} في {where}:"
        head = f"ليس عندي خطة{length}{there}. هذه أقربها:" if days and not exact else f"خطط الرحلات في سجلاتي{f' التي تمرّ في {where}' if where else ''}:"
        end = "هذه خطوط عامة بلا أسعار ولا حجوزات ولا أوقات دوام. " + ("ولأيام خطة أخرى اكتب اسمها." if each_day and len(plans) > 1 else "اسألني عن كل محطة، مثل: «شو في بحمص؟»" if each_day or not plans else f"ولأماكن كل يوم اكتب: «{plans[0].name_ar}».")
    if not trip["goes_to_all"]:
        every = (" and " if is_en else " و").join(governorate_name(g, is_en=is_en) for g in trip["where"])
        head = f"I have no plan that goes to {every} together. These go to one of them:" if is_en else f"ليس عندي خطة تجمع {every}. هذه تمرّ في واحدة منها:"
    if not plans:
        return "\n".join([f"{head.split('. ')[0]}. {known_for}", *sights, *_straight_line(pack.verified_records, is_en)])
    return "\n".join([head, *lines, *each_day, *([known_for, *sights] if sights else []), end, *_straight_line([*pack.verified_records, *places], is_en)])


def _render_plans_through_a_town(pack: EvidencePack, is_en: bool) -> str:
    """ "I have no plan for Palmyra alone", the days on which the recorded plans stop there, and the places in the town."""
    trip = pack.query_frame.hard_constraints["trip"]
    town = trip["town"][is_en]
    plans = [r for r in pack.verified_records if r.source_table == "multi_day_itineraries"]
    sights = _record_lines(pack.model_copy(update={"verified_records": pack.verified_records[len(plans):]}), is_en, limit=len(pack.verified_records))
    lines = [f"• {p.name_en if is_en else p.name_ar}: {_days_there(trip['days_there'][p.slug], town, is_en)}. {p.summary_en if is_en else p.summary_ar}" for p in plans]
    if is_en:
        head = f"I have no plan for {town} alone. " + ("These plans in my records stop there:" if plans else "I know no plan that stops there.")
        known, end = "Places there:", "These are outlines, without prices, bookings or opening hours. For the places of each day of a plan, write its name."
    else:
        head = f"ليس عندي خطة في {town} وحدها. " + ("هذه خطط في سجلاتي تتوقّف فيها:" if plans else "ولا أعرف خطة تتوقّف فيها.")
        known, end = "أماكن هناك:", "هذه خطوط عامة بلا أسعار ولا حجوزات ولا أوقات دوام. ولأماكن كل يوم في خطة اكتب اسمها."
    return "\n".join([head, *lines, *([known, *sights] if sights else []), *([end] if plans else [])])


def _days_there(days: Tuple[int, ...], town: str, is_en: bool) -> str:
    """ "Palmyra on day 3", "Bosra on days 1 and 2"."""
    *first, last = map(str, days)
    if is_en:
        return f"{town} on day{'s' if first else ''} " + (f"{', '.join(first)} and {last}" if first else last)
    return f"{town} في " + (f"الأيام {'، '.join(first)} و{last}" if first else f"اليوم {last}")


_PARTS_OF_A_DAY = {"morning": ("صباحاً", "Morning"), "afternoon": ("بعد الظهر", "Afternoon"), "evening": ("مساءً", "Evening"), "food": ("للطعام", "Food")}


def _days_of_plan(pack: EvidencePack, is_en: bool) -> List[str]:
    """A line for each day of the first plan, and below it what to know before going to its places."""
    if not pack.days_of_plan:
        return []
    name = pack.verified_records[0].name_en if is_en else pack.verified_records[0].name_ar
    lines, noted = [f"The days of “{name}”:" if is_en else f"أيام «{name}»:"], set()
    for day in pack.days_of_plan:
        city = governorate_name(day.governorate_id, is_en=is_en)
        parts = [f"{_PARTS_OF_A_DAY[part][is_en]}: {('; ' if is_en else '؛ ').join(_name_and_way(place, is_en) for place in places)}." for part, places in day.parts.items()]
        if day.back_in_daylight:
            parts.append("Travel back in daylight." if is_en else "ارجع في ضوء النهار.")
        lines.append(" ".join([f"• **Day {day.number}, {city}.**" if is_en else f"• **اليوم {day.number}، {city}.**", *parts]))
        for place in (place for places in day.parts.values() for place in places):
            note = _before_you_go(place, is_en=is_en)
            if note and place.slug not in noted:
                noted.add(place.slug)
                lines.append(f"  - {place.name_en if is_en else place.name_ar}: {note}")
    return lines


def _name_and_way(place: RetrievedCandidate, is_en: bool) -> str:
    far = _how_far_outside(place, is_en).lstrip("،, ")
    return f"{place.name_en if is_en else place.name_ar}{f' ({far})' if far else ''}"


def _whether_in_these_months(trip: Dict[str, Any], is_en: bool) -> List[str]:
    """ "Syria in December"."""
    asked = trip["months"]
    if not asked:
        return []
    known, names = [m for m in asked if m in trip["recorded_months"]], months_text(asked, is_en=is_en)
    if len(known) == len(asked):
        return [f"That includes {names}." if is_en else f"ومنها {names}."]
    if not known:
        return [f"They do not include {names}." if is_en else f"وليس منها {names}."]
    return [f"Of the months you ask about, that is {months_text(known, is_en=True)}." if is_en else f"ومن الأشهر التي تسأل عنها: {months_text(known, is_en=False)}."]


def _render_sights_of_syria(pack: EvidencePack, is_en: bool) -> str:
    """The world heritage sites, which are not a ranking of ours, and how to ask for more."""
    asks_for_the_list = pack.query_frame.hard_constraints["sights_of_syria"] == "world_heritage"
    if left_out := _without_the_unwanted(pack, is_en):
        head = left_out
    elif is_en:
        head = "Syria has six UNESCO World Heritage sites. Crac des Chevaliers and Qal'at Salah El-Din count as one:"
        head = head if asks_for_the_list else f"I do not rank the sights of the whole country. A place to start: {head}"
    else:
        head = "في سوريا ستة مواقع على قائمة التراث العالمي لليونسكو، وقلعة الحصن وقلعة صلاح الدين تُحسبان موقعاً واحداً:"
        head = head if asks_for_the_list else f"لا أرتّب معالم سوريا كلها، وهذه بداية مناسبة. {head}"
    if asks_for_the_list:
        end = (
            "In 2013 UNESCO put all of them on its List of World Heritage in Danger. Twelve more entries are on the Tentative List and are not inscribed, among them Ugarit, Apamea, Maaloula, Arwad and the norias of Hama." if is_en
            else "وضعتها اليونسكو كلها عام 2013 على قائمة التراث العالمي المعرّض للخطر. وعلى القائمة المؤقتة 12 ملفاً آخر غير مسجّل، منها أوغاريت وأفاميا ومعلولا وأرواد ونواعير حماة."
        )
    else:
        end = "Ask me about a governorate for more, such as “What is there in Tartus?”" if is_en else "اسألني عن أي محافظة لأعرض لك معالمها، مثل: «شو في بطرطوس؟»"
    return "\n".join([head, *_record_lines(pack, is_en, limit=len(pack.verified_records)), end])


def _record_lines(pack: EvidencePack, is_en: bool, *, limit: int = MAX_SHOWN_RECORDS) -> List[str]:
    """One line for each record shown: name, governorate, UNESCO status, what to know before going, description."""
    lines: List[str] = []
    beside_places = _advisories_beside_places(pack)
    for rec in pack.verified_records[:limit]:
        name = (rec.name_en or rec.name_ar) if is_en else rec.name_ar
        gov = rec.governorate_label if is_en else rec.governorate_label_ar
        summary = (rec.summary_en or rec.summary_ar) if is_en else rec.summary_ar
        badge = ""
        if rec.unesco_status == "inscribed":
            year = f" {rec.unesco_year}" if rec.unesco_year else ""
            badge = f" (UNESCO Inscribed{year})" if is_en else f" (يونسكو: مسجل رسمياً{year})"
        elif rec.unesco_status == "tentative":
            badge = " (UNESCO Tentative List)" if is_en else " (يونسكو: قائمة مؤقتة غير مسجّل نهائياً)"
        place = "" if rec.category == "word_meaning" else f" — {gov}{_how_far_outside(rec, is_en)}"
        shows_events = pack.asks_about_history and rec.history is not None
        note = _before_you_go(rec, is_en=is_en, events_follow=shows_events)
        lines.append(f"• {name}{place}{badge}: {f'{note} ' if note else ''}{summary}")
        if shows_events:
            lines += [f"  - {event.line(is_en)}" for event in reversed(rec.history.events)]
            checked = date_text(rec.history.checked_at, is_en=is_en)
            lines.append(
                f"  Last checked: {checked}. Ask on site before you go." if is_en else f"  آخر تحقّق: {checked}. اسأل في المكان قبل الزيارة."
            )
        if advisory := beside_places.pop(rec.governorate_id, None):
            lines.append(advisory.en if is_en else advisory.ar)
    return lines
