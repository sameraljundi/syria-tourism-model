"""Unit tests for Phase B (`core.persona` Traveler GUM + Taxonomy v2)."""

from __future__ import annotations

import json
from pathlib import Path

from core.nlu import analyze_message
from core.persona import (
    create_default_profile,
    evaluate_gumbo_nudge,
    export_privacy_summary,
    observe_and_revise,
    score_item_alignment,
    wipe_sensitive_traits,
)


def test_gum_observe_and_revise_merges_confidence() -> None:
    profile = create_default_profile(dialect="aleppine")
    _, f1 = analyze_message("قعدة مسائية عائلية بدون أرجيلة بحلب")
    applied_1 = observe_and_revise(profile, f1)
    assert "party:family_kids" in applied_1
    assert "party:smoke_free_required" in applied_1

    conf_after_1 = next(p.confidence for p in profile.propositions if p.prop_id == "party:family_kids")

    _, f2 = analyze_message("مطعم عائلي في حلب")
    observe_and_revise(profile, f2)
    prop_after_2 = next(p for p in profile.propositions if p.prop_id == "party:family_kids")
    assert prop_after_2.evidence_count == 2
    assert prop_after_2.confidence > conf_after_1


def test_privacylens_sensitive_traits_require_opt_in_and_wipe() -> None:
    profile = create_default_profile()
    _, f_faith = analyze_message("التراث اليهودي وكنيس جوبر بدمشق")
    # Default: faith_opt_in=False -> must NOT persist sensitive proposition!
    applied_blocked = observe_and_revise(profile, f_faith)
    assert "faith:jewish" not in applied_blocked
    assert profile.faith_weights == {}
    assert export_privacy_summary(profile)["sensitive_proposition_count"] == 0

    # Explicit opt-in -> persists locally and can be wiped cleanly in 1 call
    applied_optin = observe_and_revise(profile, f_faith, allow_sensitive_persist=True)
    assert "faith:jewish" in applied_optin
    assert export_privacy_summary(profile)["sensitive_proposition_count"] == 1

    wipe_sensitive_traits(profile)
    assert profile.faith_opt_in is False
    assert profile.faith_weights == {}
    assert export_privacy_summary(profile)["sensitive_proposition_count"] == 0


def test_hard_constraints_prune_and_soft_weights_rank() -> None:
    profile = create_default_profile()
    profile.family_kids = True
    profile.smoke_free_required = True
    profile.budget_tier = "budget"
    profile.culinary_weights["specialty_coffee_roasteries"] = 0.95

    shisha_only = {"smoke_free_options": False, "family_friendly": False}
    score_bad, reasons_bad = score_item_alignment(profile, shisha_only)
    assert score_bad == -1.0
    assert reasons_bad[0].startswith("violates:")

    coffee_family = {
        "smoke_free_options": True,
        "family_friendly": True,
        "budget_tiers": ["budget", "mid_range"],
        "culinary_tags": ["specialty_coffee_roasteries"],
    }
    score_good, reasons_good = score_item_alignment(profile, coffee_family)
    assert score_good > 0.70
    assert "culinary:specialty_coffee_roasteries" in reasons_good


def test_gumbo_utility_gate_suppresses_low_confidence_nudges() -> None:
    low = evaluate_gumbo_nudge(probability_useful=0.20, benefit=1.0, cost_false_positive=0.6, cost_false_negative=0.2)
    assert low.should_interrupt is False

    high = evaluate_gumbo_nudge(probability_useful=0.85, benefit=1.0, cost_false_positive=0.6, cost_false_negative=0.2)
    assert high.should_interrupt is True
    assert high.margin > 0.0


def test_taxonomy_v2_covers_pluralistic_faith_and_aleppine() -> None:
    path = Path(__file__).resolve().parents[1] / "data" / "registry" / "interest_modes_taxonomy_v2.json"
    raw = path.read_text(encoding="utf-8")
    assert "aleppian" not in raw.lower()
    data = json.loads(raw)
    mode_ids = {m["mode_id"] for m in data["modes"]}
    assert data["counts"]["total_modes"] >= 18
    assert {"islamic_heritage_mosques", "christian_pilgrimage_heritage", "jewish_heritage", "other_pluralistic_heritage"}.issubset(mode_ids)
    assert len(data["persona_dimensions_v2"]["faith_traditions_opt_in_local_only"]) == 4
