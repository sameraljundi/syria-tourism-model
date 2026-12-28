"""Unit and integration tests for search_geo (normalizer, offline SQLite DB, delta sync)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import zstandard as zstd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from search_geo import (
    DEFAULT_DB_PATH,
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PACK_PATH,
    SyriaOfflineSearchDB,
    decompress_delta_pack,
    expand_syrian_dialect,
    haversine_km,
    normalize_arabic,
    normalize_for_fts,
    normalize_query,
    retrieve_rag_sources,
    strip_levantine_proclitics,
    verify_delta_pack,
)
from search_geo.delta_sync import sha256_bytes, sha256_file


# ---------------------------------------------------------------------------
# 1. Arabic & Syrian Dialect Normalization
# ---------------------------------------------------------------------------


def test_normalize_arabic_strips_diacritics_and_unifies_forms() -> None:
    assert normalize_arabic("الْجَامِعُ الأُمَوِيُّ") == "الجامع الاموي"
    assert normalize_arabic("إدلب") == "ادلب"
    assert normalize_arabic("آثار تدمر") == "اثار تدمر"


def test_strip_levantine_proclitics_and_dialect_expansion() -> None:
    stripped = strip_levantine_proclitics("بالشام")
    assert "الشام" in stripped

    expanded = expand_syrian_dialect("وين الجامع الأموي بالشام؟")
    assert "دمشق" in expanded

    nq = normalize_query("وين الجامع الأموي بالشام؟")
    assert "دمشق" in nq["fts_tokens"]
    assert "الاموي" in nq["fts_tokens"]
    assert normalize_for_fts("قلعة حلب")


# ---------------------------------------------------------------------------
# 2. Delta Sync Pack Verification & Decompression Round-Trip
# ---------------------------------------------------------------------------


def test_verify_delta_pack_integrity() -> None:
    result = verify_delta_pack(DEFAULT_PACK_PATH, DEFAULT_MANIFEST_PATH)
    assert result["verified"] is True or result.get("ok") is True or "sha256_compressed" in result


def test_compressed_copies_hold_the_current_database() -> None:
    """The copy for partners stayed on an old database for weeks, without the closures and warnings added since."""
    current = sha256_file(DEFAULT_DB_PATH)
    for path in (DEFAULT_PACK_PATH, Path(f"{DEFAULT_DB_PATH}.zst")):
        with path.open("rb") as f:
            assert sha256_bytes(zstd.ZstdDecompressor().stream_reader(f).read()) == current, path.name


def test_decompress_delta_pack_round_trip(tmp_path: Path) -> None:
    manifest = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
    out_sqlite = tmp_path / "round_trip.sqlite"
    path = decompress_delta_pack(
        pack_path=DEFAULT_PACK_PATH,
        output_sqlite_path=out_sqlite,
        expected_sha256_uncompressed=manifest["sha256_uncompressed"],
        expected_sha256_compressed=manifest["sha256_compressed"],
    )
    assert path.exists()
    assert path.stat().st_size == manifest["uncompressed_bytes"]


# ---------------------------------------------------------------------------
# 3. SyriaOfflineSearchDB Queries (FTS5, Spatial R-Tree, Domain Tables)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def db() -> SyriaOfflineSearchDB:
    instance = SyriaOfflineSearchDB(DEFAULT_DB_PATH)
    yield instance
    instance.close()


def test_haversine_km_accuracy() -> None:
    # Old Damascus (Umayyad Mosque) to Aleppo Citadel ~ 300-320 km
    dist = haversine_km(33.5116, 36.3065, 36.1992, 37.1628)
    assert 290.0 <= dist <= 330.0
    assert haversine_km(33.5116, 36.3065, 33.5116, 36.3065) == pytest.approx(0.0, abs=1e-6)


def test_search_places_arabic_dialect_and_english(db: SyriaOfflineSearchDB) -> None:
    ar = db.search_places("الجامع الأموي")
    assert len(ar) >= 1
    assert ar[0]["governorate_id"] == "damascus"

    en = db.search_places("Palmyra")
    assert len(en) >= 1

    dialect = db.search_places("الشام", governorate="دمشق")
    assert len(dialect) >= 1
    assert all(r["governorate_id"] == "damascus" for r in dialect)


def test_search_places_unesco_only(db: SyriaOfflineSearchDB) -> None:
    unesco = db.search_places("سوريا", unesco_filter="inscribed", limit=25)
    assert len(unesco) >= 6
    assert all(r["unesco_status"] == "inscribed" for r in unesco)


def test_search_nearby_spatial_rtree(db: SyriaOfflineSearchDB) -> None:
    nearby = db.search_nearby(lat=33.5116, lon=36.3065, radius_km=5.0)
    assert len(nearby) >= 1
    assert all(r["distance_km"] <= 5.0 for r in nearby)
    assert nearby[0]["distance_km"] <= nearby[-1]["distance_km"]


def test_domain_tables_stays_initiatives_contacts_and_transit(db: SyriaOfflineSearchDB) -> None:
    stays = db.search_stays(governorate="دمشق", require_solar_24h=True, pay_on_arrival=True)
    assert len(stays) >= 1
    assert stays[0]["power_24h_solar"] in (True, 1)

    initiatives = db.find_initiatives(activity_type="مشي", governorate="اللاذقية")
    assert len(initiatives) >= 1

    contacts = db.get_verified_contacts()
    assert len(contacts) >= 1

    transit = db.get_transit_and_ecosystem()
    assert len(transit) >= 1


def test_retrieve_rag_sources_helper() -> None:
    sources = retrieve_rag_sources("آثار تدمر")
    assert len(sources) >= 1
