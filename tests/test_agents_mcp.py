"""Comprehensive test suite for Syria Tourism MCP Server, A2A Card, Organizer Intake & Labbaik Outbox."""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import types
import urllib.parse
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.a2a_gateway.validate_card import load_agent_card, validate_agent_card
from agents.complaints.labbaik_outbox import (
    LABBAIK_EMAIL,
    LABBAIK_SHORT_CODE,
    LABBAIK_WHATSAPP_DISPLAY,
    LABBAIK_WHATSAPP_E164_DIGITS,
    ComplaintInput,
    LabbaikComplaintEngine,
)
from agents.complaints.outbox_store import ComplaintsOutboxStore
from agents.initiatives.organizer_intake import parse_organizer_message
from agents.mcp_server.data_bridge import SyriaDataBridge
from agents.mcp_server.server import (
    mcp,
    run_self_test,
    syria_draft_complaint,
    syria_find_initiatives,
    syria_get_ecosystem_links,
    syria_get_verified_contacts,
    syria_search_places,
    syria_search_stays,
    syria_verify_heritage_fact,
)


# ---------------------------------------------------------------------------
# 1. MCP Server Registration & Protocol Self-Test
# ---------------------------------------------------------------------------


def test_mcp_server_registers_all_seven_tools() -> None:
    report = run_self_test()
    assert report["self_test_passed"] is True
    assert report["server"] == "syria-tourism-mcp"
    assert report["tool_count"] == 17
    assert set(report["tools"]) == {
        "syria_search_places",
        "syria_search_stays",
        "syria_find_initiatives",
        "syria_get_verified_contacts",
        "syria_draft_complaint",
        "syria_verify_heritage_fact",
        "syria_get_ecosystem_links",
        "syria_audit_receipt_and_draft_complaint",
        "syria_parse_organizer_event",
        "syria_plan_trip",
        "syria_validate_itinerary",
        "syria_get_city_transit",
        "syria_search_dishes",
        "syria_search_official_and_social",
        "syria_get_pack_manifest",
        "syria_validate_staging_record",
        "syria_submit_staging_batch",
    }


def test_mcp_protocol_async_call_tool_roundtrip() -> None:
    async def _invoke() -> dict[str, Any]:
        res = await mcp.call_tool("syria_verify_heritage_fact", {"entity_name": "Palmyra"})
        assert res.is_error is False
        assert len(res.content) >= 1
        return json.loads(res.content[0].text)

    payload = asyncio.run(_invoke())
    assert payload["verified"] is True
    assert payload["unesco_status"] == "INSCRIBED"
    assert payload["governorate_id"] == "homs"


# ---------------------------------------------------------------------------
# 2. Tool 1: syria_search_places + Dynamic SyriaOfflineSearchDB Fallback/Bridge
# ---------------------------------------------------------------------------


def test_syria_search_places_unesco_and_spatial_filtering() -> None:
    unesco = syria_search_places(query="سوريا", unesco_only=True)
    assert unesco["count"] >= 6
    assert all(r["unesco_status"] == "inscribed" for r in unesco["results"])

    # Spatial proximity around Umayyad Mosque (Old Damascus) within 8 km
    near_damascus = syria_search_places(
        query="الجامع الأموي",
        lat=33.5116,
        lon=36.3065,
        radius_km=8.0,
    )
    assert near_damascus["count"] >= 1
    top = near_damascus["results"][0]
    assert top["governorate_id"] == "damascus"
    if "distance_km" in top:
        assert top["distance_km"] <= 8.0
    geo_uri = top.get("organic_maps_geo_uri") or top.get("organic_maps_uri", "")
    assert geo_uri.startswith("geo:33.")


def test_data_bridge_dynamically_uses_offline_sqlite_when_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_sqlite = tmp_path / "syria_tourism_offline.sqlite"
    fake_sqlite.write_bytes(b"SQLite format 3\x00dummy-non-empty")

    fake_pkg = types.ModuleType("search_geo")
    fake_qe = types.ModuleType("search_geo.query_engine")

    class DummySyriaOfflineSearchDB:
        def __init__(self, db_path: str) -> None:
            self.db_path = db_path

        def search_places(self, query: str, governorate: str = "", unesco_only: bool = False) -> list[dict[str, Any]]:
            return [
                {
                    "id": "sqlite_test_poi",
                    "name_ar": "موقع اختبار من SQLite",
                    "name_en": f"SQLite Match for {query}",
                    "governorate_id": governorate or "damascus",
                    "unesco_only": unesco_only,
                }
            ]

    fake_qe.SyriaOfflineSearchDB = DummySyriaOfflineSearchDB  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "search_geo", fake_pkg)
    monkeypatch.setitem(sys.modules, "search_geo.query_engine", fake_qe)

    bridge = SyriaDataBridge(sqlite_path=fake_sqlite)
    res = bridge.search_places(query="باب توما", governorate="دمشق")
    assert res["backend"] == "sqlite_offline_search_db"
    assert res["results"][0]["id"] == "sqlite_test_poi"

    # Missing SQLite file seamlessly falls back to canonical JSON registry
    missing_sqlite = tmp_path / "still_compiling.sqlite"
    fallback_bridge = SyriaDataBridge(sqlite_path=missing_sqlite)
    fb_res = fallback_bridge.search_places(query="قلعة حلب", governorate="حلب")
    assert fb_res["backend"] == "registry_json_fallback"
    assert fb_res["count"] >= 1
    assert fb_res["results"][0]["governorate_id"] == "aleppo"


# ---------------------------------------------------------------------------
# 3. Tool 2, Tool 3, Tool 4 & Tool 7: Stays, Initiatives, Contacts & Ecosystem
# ---------------------------------------------------------------------------


def test_syria_search_stays_solar_and_pay_on_arrival() -> None:
    stays = syria_search_stays(
        governorate="دمشق",
        stay_type="بيت عربي",
        require_solar_24h=True,
        pay_on_arrival=True,
    )
    assert stays["count"] >= 1
    first = stays["results"][0]
    assert first["governorate_id"] == "damascus"
    assert "beit_arabi" in first["stay_type"]
    solar_flag = first.get("solar_24h_power", first.get("power_24h_solar"))
    assert solar_flag in (True, 1)
    assert first["pay_on_arrival"] in (True, 1)
    assert "Ahleen" in first["booking_platform"]
    # Ensure no fabricated private phone numbers appear in stay cards
    assert "phone" not in first


def test_syria_find_initiatives_filters_and_safety_rules() -> None:
    hiking = syria_find_initiatives(activity_type="مشي", governorate="اللاذقية", difficulty="متوسط")
    assert hiking["count"] >= 1
    first = hiking["results"][0]
    assert first["activity_type"] == "hiking"
    assert first["guide_required"] is True
    assert len(first["leave_no_trace_rules"]) >= 1

    horseback = syria_find_initiatives(activity_type="horseback", governorate="Homs")
    assert horseback["count"] >= 1
    assert horseback["results"][0]["activity_type"] == "horseback_riding"


def test_syria_get_verified_contacts_zero_hallucination() -> None:
    all_contacts = syria_get_verified_contacts(category="all")
    codes = {c["short_code"] for c in all_contacts["contacts"]}
    assert {"011137", "119", "110", "112", "113", "115"}.issubset(codes)

    labbaik_only = syria_get_verified_contacts(category="labbaik")
    lbk = labbaik_only["contacts"][0]
    assert lbk["short_code"] == LABBAIK_SHORT_CODE
    assert lbk["whatsapp"] == LABBAIK_WHATSAPP_DISPLAY
    assert lbk["email"] == LABBAIK_EMAIL


def test_syria_get_ecosystem_links_covers_all_required_platforms() -> None:
    eco = syria_get_ecosystem_links(category="all")
    urls_and_names = " ".join(f"{item['name']} {item['url']} {item.get('alt_url', '')}" for item in eco["links"])
    for expected in (
        "syrian.zone/mishwar",
        "syrian.zone/transit",
        "syrian.zone/crossings",
        "syrian.zone/phonebook",
        "openstreetmap.sy",
        "Organic Maps",
        "Masar",
        "Ahleen",
        "syriabooking.sy",
        "halasyria.com",
        "rahalapp.com",
        "yallago.net",
        "syrian-heritage.org",
        "manar-al-athar.ox.ac.uk",
    ):
        assert expected in urls_and_names, f"Missing expected ecosystem platform: {expected}"

    crossings_only = syria_get_ecosystem_links(category="crossings")
    assert crossings_only["count"] == 1
    assert "syrian.zone/crossings" in crossings_only["links"][0]["url"]


# ---------------------------------------------------------------------------
# 4. Tool 6: syria_verify_heritage_fact (UNESCO 6 vs 11 Tentative, Traps, Fake Rejection)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected_gov"),
    [
        ("مدينة دمشق القديمة", "damascus"),
        ("Ancient City of Bosra", "daraa"),
        ("تدمر", "homs"),
        ("Ancient City of Aleppo", "aleppo"),
        ("قلعة الحصن", "homs_and_latakia"),
        ("Qal'at Salah El-Din", "homs_and_latakia"),
        ("المدن المنسية", "aleppo_and_idlib"),
    ],
)
def test_verify_heritage_fact_six_unesco_inscribed_sites(query: str, expected_gov: str) -> None:
    res = syria_verify_heritage_fact(query)
    assert res["verified"] is True
    assert res["exists_in_syria"] is True
    assert res["is_unesco_inscribed"] is True
    assert res["is_unesco_tentative"] is False
    assert res["unesco_status"] == "INSCRIBED"
    assert res["governorate_id"] == expected_gov
    assert res["abstention_required"] is False


@pytest.mark.parametrize(
    ("query", "expected_gov"),
    [
        ("نواعير حماة", "hama"),
        ("Ugarit", "latakia"),
        ("إيبلا", "idlib"),
        ("أفاميا", "hama"),
        ("معلولا", "rif_dimashq"),
        ("جزيرة أرواد", "tartus"),
        ("Mari", "deir_ez_zor"),
        ("دورا أوروبوس", "deir_ez_zor"),
    ],
)
def test_verify_heritage_fact_tentative_sites_not_marked_inscribed(query: str, expected_gov: str) -> None:
    res = syria_verify_heritage_fact(query)
    assert res["verified"] is True
    assert res["exists_in_syria"] is True
    assert res["is_unesco_inscribed"] is False
    assert res["is_unesco_tentative"] is True
    assert res["unesco_status"] == "TENTATIVE_NOT_INSCRIBED"
    assert res["governorate_id"] == expected_gov


@pytest.mark.parametrize(
    ("trap_query", "expected_trap_id", "exists_in_syria"),
    [
        ("البصرة", "bosra_vs_basra", False),
        ("Basra Iraq", "bosra_vs_basra", False),
        ("البتراء", "palmyra_vs_petra", False),
        ("Petra", "palmyra_vs_petra", False),
        ("قلعة صلاح الدين في القاهرة", "saladin_latakia_vs_cairo", False),
        ("Saladin Citadel Cairo", "saladin_latakia_vs_cairo", False),
        ("نواعير حمص", "norias_hama_vs_homs", True),
        ("جزيرة أرواد في اللاذقية", "arwad_tartus_vs_latakia", True),
    ],
)
def test_verify_heritage_fact_disambiguation_traps(
    trap_query: str, expected_trap_id: str, exists_in_syria: bool
) -> None:
    res = syria_verify_heritage_fact(trap_query)
    assert res["verified"] is False
    assert res["trap_id"] == expected_trap_id
    assert res["exists_in_syria"] is exists_in_syria


@pytest.mark.parametrize(
    "fake_landmark",
    [
        "معبد التنين الأزرق في دمشق",
        "أهرامات اللاذقية الذهبية",
        "Emerald Sky Palace of Aleppo",
        "Temple of Atlantis Homs",
        "برج إيفل في طرطوس",
    ],
)
def test_verify_heritage_fact_rejects_fake_landmarks_with_abstention(fake_landmark: str) -> None:
    res = syria_verify_heritage_fact(fake_landmark)
    assert res["verified"] is False
    assert res["exists_in_syria"] is False
    assert res["status"] == "UNKNOWN_OR_FAKE_LANDMARK"
    assert res["is_unesco_inscribed"] is False
    assert res["is_unesco_tentative"] is False
    assert res["abstention_required"] is True


# ---------------------------------------------------------------------------
# 5. Labbaik Complaint Engine, Deep Links, Anti-Abuse & SQLite Outbox Lifecycle
# ---------------------------------------------------------------------------


def test_labbaik_complaint_packet_links_violations_and_sqlite_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "test_complaints_outbox.sqlite"
    receipt_photo = tmp_path / "receipt_photo.jpg"
    receipt_photo.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg-receipt-evidence")

    engine = LabbaikComplaintEngine(outbox_db_path=db_file)
    packet, queued_rec = engine.submit_or_queue(
        ComplaintInput(
            venue_name="مطعم الياسمين التجريبي",
            governorate_or_city="باب توما، دمشق",
            issue_type="overcharging",
            description="فرضوا علينا مياه ومكسرات وضيافة بدون طلب، وما كان في منيو معلن ورفضوا إعطاء فاتورة مفصلة.",
            receipt_audit_summary="ورقة مكتوب عليها مبلغ إجمالي 450,000 ل.س شاملة ضيافة غير مطلوبة",
            unrequested_items_charged=True,
            gps_lat_lon=(33.5136, 36.3164),
            evidence_files=[str(receipt_photo)],
        ),
        queue_offline=True,
    )

    assert queued_rec is not None
    assert queued_rec.status == "QUEUED_OFFLINE"
    assert packet.outbox_status == "QUEUED_OFFLINE"
    assert packet.normalized_governorate_id == "damascus"
    assert len(packet.evidence_sha256) == 64
    assert packet.evidence_verified is True
    assert packet.public_ledger_eligible is False  # Moderated anti-abuse gate

    violation_codes = {v.code for v in packet.violations}
    assert "SY_MOTS_UNREQUESTED_HOSPITALITY" in violation_codes
    assert "SY_MOTS_MISSING_OR_MISMATCHED_PRICE_LIST" in violation_codes
    assert "SY_MOTS_REFUSED_ITEMIZED_RECEIPT" in violation_codes

    # Verify bilingual formal Arabic + English packet
    assert "شكوى سياحية رسمية" in packet.bilingual_packet_text
    assert "OFFICIAL TOURISM COMPLAINT" in packet.bilingual_packet_text
    assert LABBAIK_SHORT_CODE in packet.bilingual_packet_text

    # Verify URL-encoded WhatsApp wa.me link & mailto URI
    assert packet.whatsapp_url.startswith(f"https://wa.me/{LABBAIK_WHATSAPP_E164_DIGITS}?text=")
    decoded_wa = urllib.parse.unquote(packet.whatsapp_url.split("?text=", 1)[1])
    assert "مطعم الياسمين التجريبي" in decoded_wa
    assert packet.packet_id in decoded_wa

    assert packet.mailto_url.startswith(f"mailto:{LABBAIK_EMAIL}?")
    assert "subject=" in packet.mailto_url and "body=" in packet.mailto_url

    # Verify store-and-forward SQLite queue -> dispatch transition
    pending = engine.list_queued()
    assert len(pending) == 1
    assert pending[0].packet_id == packet.packet_id

    dispatched = engine.mark_dispatched(packet.packet_id, channel="whatsapp_wa_me")
    assert dispatched.status == "DISPATCHED"
    assert dispatched.dispatch_channel == "whatsapp_wa_me"
    assert dispatched.dispatched_at_utc is not None
    assert engine.list_queued() == []

    # Also test MCP tool `syria_draft_complaint` using env override for SQLite isolation
    monkeypatch.setenv("SYRIA_COMPLAINTS_OUTBOX_DB", str(db_file))
    mcp_draft = syria_draft_complaint(
        venue_name="مقهى القلعة التجريبي",
        city="حلب",
        issue_description="احتساب ضيافة لم نطلبها على الطاولة",
        unrequested_items_charged=True,
        receipt_summary="",
        queue_offline=True,
    )
    assert mcp_draft["status"] == "QUEUED_OFFLINE"
    assert mcp_draft["evidence_verified"] is False  # No photo or receipt summary attached
    store = ComplaintsOutboxStore(db_path=db_file)
    flushed = store.flush_queued(channel="mailto_137")
    assert len(flushed) == 1
    assert flushed[0].status == "DISPATCHED"


def test_labbaik_complaint_input_validation_rejects_bad_gps() -> None:
    with pytest.raises(ValidationError):
        ComplaintInput(
            venue_name="مطعم اختبار",
            governorate_or_city="دمشق",
            description="تلاعب واضح بالأسعار",
            gps_lat_lon=(135.0, 36.3),
        )


# ---------------------------------------------------------------------------
# 6. Syrian Dialect Local Organizer Bot Parser
# ---------------------------------------------------------------------------


def test_syrian_organizer_intake_parses_complete_levantine_message() -> None:
    msg = "رحلة مشي الجمعة بصلنفة، التجمع 7 الصبح، 15 مقعد، الصعوبة متوسطة، لازم حذاء جبلي ودليل مرخص"
    draft = parse_organizer_message(msg)

    assert draft.activity_type == "hiking"
    assert draft.governorate == "Latakia"
    assert draft.governorate_ar == "اللاذقية"
    assert draft.governorate_id == "latakia"
    assert draft.location == "صلنفة"
    assert draft.day_or_date == "الجمعة"
    assert draft.meeting_time == "07:00"
    assert draft.seats_available == 15
    assert draft.difficulty == "moderate"
    assert draft.guide_required is True
    assert draft.licensed_guide_verified_in_text is True
    assert "حذاء جبلي" in draft.gear_requirements
    assert len(draft.safety_checklist) >= 4
    assert len(draft.leave_no_trace) >= 4
    assert any("النيران" in rule for rule in draft.leave_no_trace)  # Coastal pine forest fire ban
    assert draft.missing_mandatory_safety_fields == []
    assert draft.ready_for_confirmation is True


def test_syrian_organizer_intake_flags_missing_mandatory_safety_fields_and_solo_ban() -> None:
    incomplete = parse_organizer_message("رحلة تخييم السبت بمشقيتا، ١٢ مقعد")
    assert incomplete.activity_type == "camping"
    assert incomplete.governorate == "Latakia"
    assert incomplete.location == "مشقيتا"
    assert incomplete.seats_available == 12
    assert incomplete.ready_for_confirmation is False
    assert set(incomplete.missing_mandatory_safety_fields) == {
        "meeting_time",
        "difficulty",
        "guide_required",
        "gear_requirements",
    }

    unsafe_solo = parse_organizer_message(
        "مسير مشي فردي بدون دليل خارج المسار الجمعة ببلودان الساعة 6 الصبح، صعوبة عالية، حذاء جبلي"
    )
    assert unsafe_solo.governorate == "Rif Dimashq"
    assert unsafe_solo.guide_required is False
    assert "guide_required" in unsafe_solo.missing_mandatory_safety_fields
    assert len(unsafe_solo.safety_warnings) >= 1
    assert unsafe_solo.ready_for_confirmation is False


# ---------------------------------------------------------------------------
# 7. A2A Protocol Agent Card Validation & Live MCP Parity
# ---------------------------------------------------------------------------


def test_a2a_agent_card_validates_and_matches_live_mcp_schemas() -> None:
    result = validate_agent_card(verify_mcp_parity=True)
    assert result.valid is True, f"Agent card validation failed: {result.errors}"
    assert result.skill_count == 17
    assert result.dialect_cluster_count == 6

    tampered = copy.deepcopy(load_agent_card())
    tampered["groundingAndSafetyPolicies"]["neverInventPhoneNumbers"] = False
    tampered["skills"].pop()
    bad_result = validate_agent_card(tampered, verify_mcp_parity=True)
    assert bad_result.valid is False
    assert len(bad_result.errors) >= 2
