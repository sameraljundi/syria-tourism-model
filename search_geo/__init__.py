"""Offline Geo-Spatial & Hybrid Arabic/Dialect Search Engine for Syria Tourism AI."""

from search_geo.arabic_normalizer import (
    expand_syrian_dialect,
    normalize_arabic,
    normalize_for_fts,
    normalize_query,
    strip_levantine_proclitics,
    strip_proclitic_token,
)
from search_geo.delta_sync import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PACK_PATH,
    build_delta_pack,
    decompress_delta_pack,
    verify_delta_pack,
)
from search_geo.query_engine import (
    SyriaOfflineSearchDB,
    haversine_km,
    retrieve_rag_sources,
)
from search_geo.sqlite_builder import (
    DEFAULT_DB_PATH,
    build_offline_sqlite_db,
)

__all__ = [
    "DEFAULT_DB_PATH",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_PACK_PATH",
    "SyriaOfflineSearchDB",
    "build_delta_pack",
    "build_offline_sqlite_db",
    "decompress_delta_pack",
    "expand_syrian_dialect",
    "haversine_km",
    "normalize_arabic",
    "normalize_for_fts",
    "normalize_query",
    "retrieve_rag_sources",
    "strip_levantine_proclitics",
    "strip_proclitic_token",
    "verify_delta_pack",
]
