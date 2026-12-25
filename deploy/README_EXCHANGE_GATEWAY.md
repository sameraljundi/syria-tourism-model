# Syria Tourism MCP & A2A Data Exchange Gateway

Live, dual-token **MCP (17 tools)** and **A2A JSON-RPC 2.0** exchange server so external travel agents and parallel curation agents can query verified tourism data and submit validated batches into a quarantined staging inbox—without ever touching production packs.

## Endpoints

| Endpoint | Protocol | Auth | Purpose |
|---|---|---|---|
| `GET /mcp/health` | HTTP | Public | Health check & tool count (`17`) |
| `GET /.well-known/agent.json` | A2A Discovery | Public | A2A Agent Card (`17` skills, `6` dialects) |
| `POST /mcp` | MCP Streamable-HTTP (JSON-RPC 2.0) | Read or Write Bearer | `initialize`, `ping`, `tools/list`, `tools/call` |
| `GET /mcp/tools` | REST | Read or Write Bearer | List all 17 tool schemas |
| `POST /mcp/call` | REST | Read or Write Bearer | Invoke any tool (`syria_submit_staging_batch` requires write key) |
| `GET /mcp/sse` | SSE | Read or Write Bearer | Server-Sent Events ready stream |
| `POST /a2a` | A2A JSON-RPC 2.0 | Read or Write Bearer | `message/send`, `tasks/get`, `tasks/cancel` |

## Dual-Token Security (`Curate -> Validate -> Accept -> Use`)

- **`MCP_API_KEY` (read token):** Grants access to all **15 read/exchange tools** plus **`syria_validate_staging_record`** (dry-run validation). Attempting to call `syria_submit_staging_batch` with only the read token returns **HTTP `403`**.
- **`MCP_CURATION_WRITE_KEY` (scoped write token):** Required to call **`syria_submit_staging_batch`**, which writes **only** to `data/content/staging/inbox/<batch_id>.json` with forced `verification_status: "needs_field_check"`.
- In `docker-compose.yml`, `./data/offline_pack`, `./data/registry`, and `./data/content` are mounted **`:ro` (read-only)**; only `./data/content/staging/inbox` is `:rw`.

## 1. Run Locally

```zsh
export MCP_API_KEY="read-dev-token"
export MCP_CURATION_WRITE_KEY="write-curation-token"
.venv/bin/python -m uvicorn agents.mcp_server.http_transport:app --host 127.0.0.1 --port 8770
```

## 2. Run via Docker Compose

```zsh
MCP_API_KEY="$(openssl rand -hex 24)" \
MCP_CURATION_WRITE_KEY="$(openssl rand -hex 24)" \
docker compose up -d exchange-gateway
```

## 3. Public HTTPS Options

- **Instant dev tunnel (Cloudflare Tunnel):**
  ```zsh
  cloudflared tunnel --url http://127.0.0.1:8770
  ```
- **Fly.io (uses repo `fly.toml`):**
  ```zsh
  fly secrets set MCP_API_KEY="$(openssl rand -hex 24)" MCP_CURATION_WRITE_KEY="$(openssl rand -hex 24)"
  fly deploy
  ```

## Example Requests

**MCP Streamable-HTTP (`POST /mcp`):**
```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"syria_get_pack_manifest","arguments":{}}}
```

**A2A JSON-RPC (`POST /a2a`):**
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "message/send",
  "params": {
    "message": {
      "role": "user",
      "parts": [{"kind": "data", "data": {"skill": "syria_validate_staging_record", "arguments": {"batch_type": "social", "payload": {"platform": "instagram", "handle": "@example", "verdict": "link_or_reference_only", "governorate": "coastal"}}}}]
    }
  }
}
```
