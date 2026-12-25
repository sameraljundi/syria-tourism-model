"""A2A Protocol (`/.well-known/agent.json`) gateway and Agent Card schema validator."""

from __future__ import annotations

from typing import Any

__all__ = [
    "AgentCardModel",
    "AgentCardValidationResult",
    "DEFAULT_AGENT_CARD_PATH",
    "load_agent_card",
    "validate_agent_card",
]


def __getattr__(name: str) -> Any:
    if name in set(__all__):
        from agents.a2a_gateway import validate_card

        return getattr(validate_card, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
