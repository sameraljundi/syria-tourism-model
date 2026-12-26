"""Tests for Phase E: persona-aware `JourneyPlanner` + GEPA stratified splits & scorer."""

from __future__ import annotations

from core.context_compiler import compile_evidence_pack
from core.nlu import analyze_message
from core.persona import create_default_profile
from eval.syria_bench.compile_gepa_seed import build_stratified_splits, score_narration_output
from planner.engine import JourneyPlanner
from planner.schemas import TripRequest


def test_journey_planner_accepts_traveler_profile_and_respects_pace() -> None:
    profile = create_default_profile(dialect="aleppine")
    profile.pace = "relaxed"
    profile.require_solar_24h = True
    profile.culture_weights["archaeology_unesco"] = 0.95

    planner = JourneyPlanner()
    plan = planner.build_plan(
        TripRequest(governorates=["Damascus", "Aleppo"], days=2, pace="balanced"),
        profile=profile,
    )
    assert len(plan.days) == 2
    assert all(len(d.stops) <= 3 for d in plan.days)


def test_gepa_stratified_splits_and_metric_feedback(tmp_path) -> None:
    counts = build_stratified_splits(out_dir=tmp_path)
    assert counts["train"] == 60
    assert counts["dev"] == 20
    assert counts["test"] == 20

    turn, frame = analyze_message("سن مطاعم شاورما في حلب")
    pack = compile_evidence_pack(turn, frame)
    score_bad, fb_bad = score_narration_output(
        pack,
        "<sources>لا أملك</sources> ملعب الحمدانية",
        {"must_not_contain": ["ملعب الحمدانية"], "must_contain_any": ["العزيزية", "شاورما"]},
    )
    assert score_bad < 0.5
    assert "Forbidden substring" in fb_bad or "Leaked" in fb_bad

    score_good, fb_good = score_narration_output(
        pack,
        "أبرز مناطق الشاورما بحلب: العزيزية والموكامبو والجميلية.",
        {"must_not_contain": ["ملعب الحمدانية"], "must_contain_any": ["العزيزية", "شاورما"]},
    )
    assert score_good == 1.0
    assert fb_good == "PASS"
