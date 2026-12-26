#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
PY=".venv/bin/python"

if [[ ! -x "$PY" ]]; then
  echo "ERROR: $PY not found. Create/activate the project venv first." >&2
  exit 1
fi

echo "=== [1/7] Full Pytest Suite ==="
"$PY" -m pytest tests/ -q

echo
echo "=== [2/7] Rich Content, Tours & WebP Validation ==="
"$PY" -m content.validate data/content && echo "OK: data/content validated"

echo
echo "=== [3/7] MCP Server Self-Test (17 Tools) ==="
"$PY" -m agents.mcp_server.server --self-test

echo
echo "=== [4/7] A2A Agent Card Validation ==="
"$PY" -m agents.a2a_gateway.validate_card

echo
echo "=== [5/7] DPO CI Gate (Core Pairs) ==="
"$PY" -m training.v2_alignment.validate_dpo data/training/dpo_v2_core.jsonl

echo
echo "=== [6/7] PWA JavaScript Syntax Check ==="
node --check web/pwa/app.js web/pwa/offline_sqlite.js web/pwa/offline_map.js web/pwa/sw.js
echo "OK: PWA JS syntax valid"

echo
echo "=== [7/7] Offline Pack Manifest ==="
"$PY" -m agents.mcp_server.server --call syria_get_pack_manifest --args '{}'

echo
echo "=== ALL CHECKS PASSED ==="
