"""Standardized Syria Tourism MCP Server (`syria-tourism-mcp`).

Exposes 7 strongly typed MCP tools for local and external AI assistants:
1. `syria_search_places`
2. `syria_search_stays`
3. `syria_find_initiatives`
4. `syria_get_verified_contacts`
5. `syria_draft_complaint`
6. `syria_verify_heritage_fact`
7. `syria_get_ecosystem_links`

Compatible with `mcp>=2.0` (`mcp.server.mcpserver.MCPServer`, where `FastMCP` was renamed to `MCPServer`)
as well as `mcp<2.0` (`mcp.server.fastmcp.FastMCP`).
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
from pathlib import Path
import sys
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # pragma: no cover - backwards compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

from agents.mcp_server.data_bridge import SyriaDataBridge

SERVER_NAME = "syria-tourism-mcp"
SERVER_VERSION = "1.0.0"

mcp = FastMCP(
    SERVER_NAME,
    version=SERVER_VERSION,
    instructions=(
        "Sovereign Arabic-first & multilingual Syria Tourism MCP Server. "
        "Provides grounded Syrian heritage verification (6 UNESCO inscribed vs 11 Tentative sites), "
        "offline/online POI & stay search, grassroots eco-initiatives, verified Labbaik (011137) / 119 / "
        "110-115 official hotlines (never fabricating private phone numbers or prices), bilingual complaint "
        "packets with offline SQLite store-and-forward, and open Syrian ecosystem links."
    ),
)


def _bridge() -> SyriaDataBridge:
    return SyriaDataBridge()


@mcp.tool()
def syria_search_places(
    query: str,
    governorate: str = "",
    unesco_only: bool = False,
    lat: float | None = None,
    lon: float | None = None,
    radius_km: float = 25.0,
) -> dict[str, Any]:
    """Search verified Syrian places, UNESCO heritage sites, landmarks, and governorates with optional GPS radius."""
    return _bridge().search_places(
        query=query,
        governorate=governorate,
        unesco_only=unesco_only,
        lat=lat,
        lon=lon,
        radius_km=radius_km,
    )


@mcp.tool()
def syria_search_stays(
    governorate: str = "",
    stay_type: str = "",
    require_solar_24h: bool = False,
    pay_on_arrival: bool = True,
) -> dict[str, Any]:
    """Search Syrian courtyard houses (Beit Arabi), hotels, chalets, and furnished stays with 24/7 solar & Pay-on-Arrival filters."""
    return _bridge().search_stays(
        governorate=governorate,
        stay_type=stay_type,
        require_solar_24h=require_solar_24h,
        pay_on_arrival=pay_on_arrival,
    )


@mcp.tool()
def syria_find_initiatives(
    activity_type: str = "",
    governorate: str = "",
    difficulty: str = "",
) -> dict[str, Any]:
    """Discover vetted Syrian grassroots hiking, camping, horseback riding, eco-tourism, and heritage craft initiatives."""
    return _bridge().find_initiatives(
        activity_type=activity_type,
        governorate=governorate,
        difficulty=difficulty,
    )


@mcp.tool()
def syria_get_verified_contacts(category: str = "all") -> dict[str, Any]:
    """Return verified official Syrian contacts (Labbaik 011137, +963 934 137 137, 137@mots.gov.sy, 119, 110/112/113/115) without ever inventing private phone numbers."""
    return _bridge().get_verified_contacts(category=category)


@mcp.tool()
def syria_draft_complaint(
    venue_name: str,
    city: str,
    issue_description: str,
    unrequested_items_charged: bool = False,
    receipt_summary: str = "",
    queue_offline: bool = True,
) -> dict[str, Any]:
    """Draft a bilingual (Arabic + English) official Labbaik (011137) tourism complaint packet with WhatsApp/mailto links and optional offline SQLite queueing."""
    return _bridge().draft_complaint(
        venue_name=venue_name,
        city=city,
        issue_description=issue_description,
        unrequested_items_charged=unrequested_items_charged,
        receipt_summary=receipt_summary,
        queue_offline=queue_offline,
    )


@mcp.tool()
def syria_verify_heritage_fact(entity_name: str) -> dict[str, Any]:
    """Verify canonical Syrian heritage facts, separating Syria's 6 UNESCO inscribed sites from the 11 Tentative List sites, disambiguating Bosra/Basra, Palmyra/Petra, Saladin Latakia/Cairo, and flagging unknown/fake landmarks."""
    return _bridge().verify_heritage_fact(entity_name=entity_name)


@mcp.tool()
def syria_get_ecosystem_links(category: str = "all") -> dict[str, Any]:
    """Return verified Syrian digital tourism ecosystem links (syrian.zone /mishwar /transit /crossings /phonebook, openstreetmap.sy, Organic Maps, Masar, Ahleen, Syria Booking, HalaSyria, Rahal, YallaGo, SHAP, Manar al-Athar)."""
    return _bridge().get_ecosystem_links(category=category)


@mcp.tool()
def syria_audit_receipt_and_draft_complaint(
    receipt_input: str,
    city: str,
    venue_name: str = "",
    posted_menu_json: str = "",
    queue_offline: bool = True,
) -> dict[str, Any]:
    """Audit a Syrian restaurant bill image or raw Arabic receipt text for arithmetic padding, prohibited unrequested hospitality charges, and menu price mismatches, then draft/queue a bilingual Labbaik (011137) complaint packet."""
    from audio.receipt_ocr import audit_receipt

    menu_prices = json.loads(posted_menu_json) if posted_menu_json.strip() else None
    report = audit_receipt(receipt_input, posted_menu_prices=menu_prices)
    unrequested = any(
        ("PROHIBITED" in f or "UNREQUESTED" in f or "HOSPITALITY" in f)
        for f in report.violation_flags
    )
    resolved_venue = venue_name.strip() or report.venue_name or "غير محدد / Unspecified Venue"
    complaint = _bridge().draft_complaint(
        venue_name=resolved_venue,
        city=city,
        issue_description=report.evidence_summary_ar,
        unrequested_items_charged=unrequested,
        receipt_summary=report.evidence_summary_en,
        queue_offline=queue_offline,
    )
    return {
        "receipt_audit": report.to_dict(),
        "complaint": complaint,
    }


@mcp.tool()
def syria_parse_organizer_event(raw_message: str) -> dict[str, Any]:
    """Parse a natural Arabic or Syrian Levantine WhatsApp/Telegram message from a local hiking, camping, horseback, or artisan organizer into a validated InitiativeEventDraft with mandatory safety and Leave-No-Trace checks."""
    from agents.initiatives.organizer_intake import parse_organizer_message

    draft = parse_organizer_message(raw_message)
    return draft.model_dump() if hasattr(draft, "model_dump") else dict(draft)


@mcp.tool()
def syria_plan_trip(
    governorate: str = "Damascus",
    days: int = 2,
    pace: str = "balanced",
    interests: str = "",
    require_solar_24h: bool = False,
    start_date_iso: str = "",
) -> dict[str, Any]:
    """Build a deterministic, geo-feasible multi-day Syrian tourism itinerary with travel times, stays, and Organic Maps / GPX / ICS export summaries."""
    from datetime import date
    from planner import JourneyPlanner, TripRequest, export_organic_maps_links

    gov_list = [g.strip() for g in governorate.split(",") if g.strip()] or ["Damascus"]
    interest_list = [i.strip() for i in interests.split(",") if i.strip()]
    req = TripRequest(
        governorates=gov_list,
        days=days,
        pace=pace if pace in ("relaxed", "balanced", "packed") else "balanced",
        interests=interest_list,
        require_solar_24h=require_solar_24h,
        start_date=date.fromisoformat(start_date_iso) if start_date_iso.strip() else None,
    )
    plan = JourneyPlanner().build_plan(req)
    payload = plan.model_dump()
    payload["organic_maps_links"] = export_organic_maps_links(plan)
    return payload


@mcp.tool()
def syria_validate_itinerary(plan_json: str) -> dict[str, Any]:
    """Validate a TripPlan JSON string for driving limits, closed-day violations, stop timing, and licensed-guide advisories."""
    from content.validate import load_content_dir
    from planner import TripPlan, validate_itinerary
    from planner.engine import DEFAULT_CONTENT_DIR

    plan = TripPlan.model_validate_json(plan_json)
    rich_map = {}
    if DEFAULT_CONTENT_DIR.exists():
        places, _, _ = load_content_dir(DEFAULT_CONTENT_DIR)
        rich_map = {p.id: p for p in places}
    return validate_itinerary(plan, rich_map).model_dump()


async def _list_registered_tools_async() -> list[dict[str, Any]]:
    raw_tools = (
        await mcp.list_tools()
        if inspect.iscoroutinefunction(mcp.list_tools)
        else mcp.list_tools()
    )
    out: list[dict[str, Any]] = []
    for t in raw_tools:
        schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", {})
        out.append(
            {
                "name": t.name,
                "description": t.description,
                "input_schema": schema,
            }
        )
    return out


async def _call_tool_async(name: str, arguments: dict[str, Any]) -> Any:
    res = (
        await mcp.call_tool(name, arguments)
        if inspect.iscoroutinefunction(mcp.call_tool)
        else mcp.call_tool(name, arguments)
    )
    if hasattr(res, "content") and res.content:
        first = res.content[0]
        text = getattr(first, "text", None)
        if isinstance(text, str):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return res


def run_self_test() -> dict[str, Any]:
    """Inspect all 7 registered MCP tools and execute non-mutating sample calls."""

    async def _runner() -> dict[str, Any]:
        tools = await _list_registered_tools_async()
        tool_names = [t["name"] for t in tools]
        expected = [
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
        ]
        missing = [name for name in expected if name not in tool_names]
        if missing:
            raise AssertionError(f"Missing expected MCP tools: {missing}")

        sample_heritage = await _call_tool_async(
            "syria_verify_heritage_fact",
            {"entity_name": "بصرى الشام"},
        )
        sample_contacts = await _call_tool_async(
            "syria_get_verified_contacts",
            {"category": "labbaik"},
        )
        return {
            "server": SERVER_NAME,
            "version": SERVER_VERSION,
            "tool_count": len(tools),
            "tools": tool_names,
            "sample_verify_bosra": {
                "status": sample_heritage.get("status"),
                "unesco_status": sample_heritage.get("unesco_status"),
                "governorate_en": sample_heritage.get("governorate_en"),
            },
            "sample_labbaik_short_code": sample_contacts["contacts"][0]["short_code"],
            "self_test_passed": True,
        }

    return asyncio.run(_runner())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Syria Tourism MCP Server (syria-tourism-mcp)")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Verify all 7 registered MCP tools and execute sample protocol calls, then exit.",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="Print registered MCP tool names and JSON input schemas, then exit.",
    )
    parser.add_argument(
        "--call",
        type=str,
        default="",
        help="Invoke a specific MCP tool by name and print its JSON output.",
    )
    parser.add_argument(
        "--args",
        type=str,
        default="{}",
        help="JSON object string of tool arguments when using --call.",
    )
    parsed = parser.parse_args(argv)

    if parsed.self_test:
        report = run_self_test()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if parsed.list_tools:
        tools = asyncio.run(_list_registered_tools_async())
        print(json.dumps({"server": SERVER_NAME, "tools": tools}, ensure_ascii=False, indent=2))
        return 0

    if parsed.call:
        tool_args = json.loads(parsed.args)
        output = asyncio.run(_call_tool_async(parsed.call, tool_args))
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0

    mcp.run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
