"""Validator for the Syria Tourism A2A Protocol Agent Card (`/.well-known/agent.json`).

Verifies:
1. Structural compliance with A2A Agent Card schema.
2. Required language coverage (`ar`, `ar-SY`, `en`, `fr`, `tr`) + all 6 Syrian dialect clusters.
3. Offline-first + online-hybrid + store-and-forward capabilities.
4. Strict non-hallucination contact, price, UNESCO-vs-Tentative, and fake-landmark policies.
5. Exact 1-to-1 parity across all 7 MCP skill schemas against `agents.mcp_server.server.mcp`.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_AGENT_CARD_PATH = Path(__file__).resolve().parent / "agent_card.json"

REQUIRED_LANGUAGES: frozenset[str] = frozenset({"ar", "ar-SY", "en", "fr", "tr"})
REQUIRED_DIALECT_CLUSTERS: frozenset[str] = frozenset(
    {"damascene", "aleppine", "coastal", "central", "southern", "eastern"}
)
EXPECTED_MCP_SKILLS: tuple[str, ...] = (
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
)


class DialectClusterModel(BaseModel):
    id: str
    name_ar: str
    name_en: str
    governorates: list[str] = Field(..., min_length=1)
    sample_markers: list[str] = Field(..., min_length=2)


class AgentCapabilitiesModel(BaseModel):
    streaming: bool
    pushNotifications: bool
    stateTransitionHistory: bool
    offlineFirst: bool
    onlineHybrid: bool
    storeAndForwardOutbox: bool
    deltaSyncPacks: bool = True
    mcpServer: dict[str, Any]
    runtimeTiers: list[str] = Field(..., min_length=3)


class GroundingPoliciesModel(BaseModel):
    neverInventPhoneNumbers: bool
    neverInventPricesOrAvailability: bool
    strictUnescoVsTentativeSeparation: bool
    fakeLandmarkAbstention: bool
    antiAbuseComplaintEvidenceVerification: bool
    prohibitSoloOffTrailWildernessGuidance: bool
    preserveArabicPlaceNamesInForeignResponses: bool = True
    verifiedOfficialHotlines: dict[str, str]


class AgentSkillModel(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(..., min_length=1)
    examples: list[str] = Field(..., min_length=1)
    inputModes: list[str] = Field(..., min_length=1)
    outputModes: list[str] = Field(..., min_length=1)
    inputSchema: dict[str, Any]


class AgentCardModel(BaseModel):
    id: str
    name: str
    description: str
    version: str
    protocolVersion: str
    wellKnownPath: str
    url: str
    provider: dict[str, str]
    authentication: dict[str, Any]
    defaultInputModes: list[str] = Field(..., min_length=1)
    defaultOutputModes: list[str] = Field(..., min_length=1)
    supportedLanguages: list[str]
    syrianDialectClusters: list[DialectClusterModel]
    capabilities: AgentCapabilitiesModel
    groundingAndSafetyPolicies: GroundingPoliciesModel
    skills: list[AgentSkillModel]


class AgentCardValidationResult(BaseModel):
    valid: bool
    agent_id: str
    version: str
    skill_count: int
    dialect_cluster_count: int
    errors: list[str] = Field(default_factory=list)


def load_agent_card(card_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(card_path) if card_path is not None else DEFAULT_AGENT_CARD_PATH
    return json.loads(path.read_text(encoding="utf-8"))


async def _fetch_live_mcp_tool_schemas() -> dict[str, dict[str, Any]]:
    from agents.mcp_server.server import mcp

    raw_tools = (
        await mcp.list_tools()
        if inspect.iscoroutinefunction(mcp.list_tools)
        else mcp.list_tools()
    )
    mapping: dict[str, dict[str, Any]] = {}
    for t in raw_tools:
        schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", {})
        mapping[t.name] = dict(schema)
    return mapping


def validate_agent_card(
    card_data_or_path: dict[str, Any] | str | Path | None = None,
    verify_mcp_parity: bool = True,
) -> AgentCardValidationResult:
    """Validate A2A Agent Card structure, policies, dialect coverage, and live MCP tool parity."""
    errors: list[str] = []
    if isinstance(card_data_or_path, dict):
        raw = card_data_or_path
    else:
        raw = load_agent_card(card_data_or_path)

    try:
        card = AgentCardModel.model_validate(raw)
    except Exception as exc:
        return AgentCardValidationResult(
            valid=False,
            agent_id=str(raw.get("id", "unknown")),
            version=str(raw.get("version", "unknown")),
            skill_count=len(raw.get("skills", [])),
            dialect_cluster_count=len(raw.get("syrianDialectClusters", [])),
            errors=[f"Pydantic schema validation error: {exc}"],
        )

    if card.wellKnownPath != "/.well-known/agent.json":
        errors.append(f"Expected wellKnownPath='/.well-known/agent.json', got {card.wellKnownPath!r}")

    missing_langs = sorted(REQUIRED_LANGUAGES - set(card.supportedLanguages))
    if missing_langs:
        errors.append(f"Missing required supportedLanguages: {missing_langs}")

    dialect_ids = {d.id for d in card.syrianDialectClusters}
    missing_dialects = sorted(REQUIRED_DIALECT_CLUSTERS - dialect_ids)
    if missing_dialects:
        errors.append(f"Missing required Syrian dialect clusters: {missing_dialects}")

    covered_govs = {g for d in card.syrianDialectClusters for g in d.governorates}
    if len(covered_govs) != 14:
        errors.append(f"Expected all 14 Syrian governorates across dialect clusters, got {len(covered_govs)}")

    if not (
        card.capabilities.offlineFirst
        and card.capabilities.onlineHybrid
        and card.capabilities.storeAndForwardOutbox
    ):
        errors.append("Capabilities must enable offlineFirst, onlineHybrid, and storeAndForwardOutbox.")

    pol = card.groundingAndSafetyPolicies
    if not (
        pol.neverInventPhoneNumbers
        and pol.neverInventPricesOrAvailability
        and pol.strictUnescoVsTentativeSeparation
        and pol.fakeLandmarkAbstention
        and pol.antiAbuseComplaintEvidenceVerification
        and pol.prohibitSoloOffTrailWildernessGuidance
    ):
        errors.append("All non-hallucination and outdoor safety policies must be strictly enabled (true).")

    hotlines = pol.verifiedOfficialHotlines
    if hotlines.get("labbaik_tourism_complaints") != "011137":
        errors.append("Verified Labbaik short code must be '011137'.")
    if hotlines.get("labbaik_whatsapp") != "+963 934 137 137":
        errors.append("Verified Labbaik WhatsApp must be '+963 934 137 137'.")
    if hotlines.get("labbaik_email") != "137@mots.gov.sy":
        errors.append("Verified Labbaik email must be '137@mots.gov.sy'.")
    if hotlines.get("consumer_protection") != "119":
        errors.append("Verified Consumer Protection hotline must be '119'.")

    card_skills = {s.id: s for s in card.skills}
    missing_skills = [s for s in EXPECTED_MCP_SKILLS if s not in card_skills]
    if missing_skills:
        errors.append(f"Missing required MCP skills in Agent Card: {missing_skills}")

    for sid, skill in card_skills.items():
        if skill.inputSchema.get("type") != "object" or "properties" not in skill.inputSchema:
            errors.append(f"Skill {sid!r} inputSchema must be a JSON Schema object with 'properties'.")

    if verify_mcp_parity and not missing_skills:
        live_schemas = asyncio.run(_fetch_live_mcp_tool_schemas())
        for sid in EXPECTED_MCP_SKILLS:
            if sid not in live_schemas:
                errors.append(f"Skill {sid!r} is missing from live MCP server registration.")
                continue
            card_props = set(card_skills[sid].inputSchema.get("properties", {}).keys())
            live_props = set(live_schemas[sid].get("properties", {}).keys())
            if card_props != live_props:
                errors.append(
                    f"Parameter mismatch for {sid!r}: card={sorted(card_props)} vs mcp={sorted(live_props)}"
                )
            card_req = set(card_skills[sid].inputSchema.get("required", []))
            live_req = set(live_schemas[sid].get("required", []))
            if card_req != live_req:
                errors.append(
                    f"Required fields mismatch for {sid!r}: card={sorted(card_req)} vs mcp={sorted(live_req)}"
                )

    return AgentCardValidationResult(
        valid=len(errors) == 0,
        agent_id=card.id,
        version=card.version,
        skill_count=len(card.skills),
        dialect_cluster_count=len(card.syrianDialectClusters),
        errors=errors,
    )


def main() -> int:
    path_arg = sys.argv[1] if len(sys.argv) > 1 else None
    result = validate_agent_card(path_arg, verify_mcp_parity=True)
    print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
    return 0 if result.valid else 1


if __name__ == "__main__":
    sys.exit(main())
