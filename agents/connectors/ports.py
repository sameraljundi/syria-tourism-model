"""Hexagonal Port interfaces and offline-safe adapters for optional external Syrian partners.

Partners (Ahleen, SyriaBooking, syrian.zone/transit, WhatsApp Labbaik relay) plug in
behind these interfaces without coupling domain or planner logic to external APIs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Protocol


@dataclass(frozen=True)
class RelayReceipt:
    queued: bool
    dispatched: bool
    channel: str
    packet_id: str
    note: str


class StayAvailabilityPort(Protocol):
    """Port for checking live stay availability & pricing (e.g., Ahleen, SyriaBooking)."""

    def check_availability(self, governorate: str, nights: int = 1) -> List[Dict[str, Any]]: ...


class TransitSchedulePort(Protocol):
    """Port for checking intercity Pullman & crossing schedules (e.g., syrian.zone/transit)."""

    def get_routes(self, origin_gov: str, dest_gov: str) -> List[Dict[str, Any]]: ...


class LabbaikRelayPort(Protocol):
    """Port for submitting user-confirmed Labbaik complaint packets."""

    def submit(self, packet_id: str, payload: Dict[str, Any], user_confirmed: bool) -> RelayReceipt: ...


class OfflineStayAdapter:
    """Offline-safe adapter returning an explicit live-sync-unavailable marker."""

    def check_availability(self, governorate: str, nights: int = 1) -> List[Dict[str, Any]]:
        return []


class OfflineTransitAdapter:
    """Offline-safe adapter deferring to the calibrated local road matrix."""

    def get_routes(self, origin_gov: str, dest_gov: str) -> List[Dict[str, Any]]:
        return []


class StoreAndForwardRelayAdapter:
    """HITL-enforcing relay adapter: never dispatches without explicit user confirmation."""

    def submit(self, packet_id: str, payload: Dict[str, Any], user_confirmed: bool) -> RelayReceipt:
        if not user_confirmed:
            return RelayReceipt(
                queued=True,
                dispatched=False,
                channel="offline_outbox",
                packet_id=packet_id,
                note="Awaiting explicit user confirmation before dispatch to Labbaik 011137.",
            )
        return RelayReceipt(
            queued=True,
            dispatched=False,
            channel="whatsapp_relay_pending",
            packet_id=packet_id,
            note="Confirmed by user; queued in store-and-forward outbox until live relay is configured.",
        )
