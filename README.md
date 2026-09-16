# Sage

Sage is a Vue 3 + FastAPI AI assistant organized as a modular monolith. Each account owns one personal, user-isolated knowledge collection alongside chat, memory, Agent, and MCP capabilities.

## Repository

- `backend/src/sage`: backend application package and business modules
- `frontend/src/app`: frontend bootstrap, routing, and layouts
- `frontend/src/features`: business feature modules
- `frontend/src/shared`: shared UI and infrastructure
- `deploy/systemd`: production service units
- `docs`: architecture, operations, ADRs, and archived plans
- `performance`: performance scripts and reproducible configuration examples

## Development

```bash
uv run --project backend uvicorn sage.main:app --reload
cd frontend && npm run dev
```

Copy `backend/.env.example` to `backend/.env` for local backend configuration and `frontend/.env.example` to `frontend/.env` when frontend overrides are needed.

## Production

Production remains systemd-first. Install `deploy/systemd/sage-api.service` and `sage-worker.service`, then place secrets in `/etc/sage/sage.env`. External MCP servers are optional integrations configured through Sage rather than service dependencies.

The personal-knowledge release requires a fresh database. To retain existing
accounts and content, follow [the separate-database deployment runbook](docs/deployment-preserving-data.md).
The [reset deployment runbook](docs/deployment-reset.md) is for intentionally
discarding old data. Do not transform an existing production database in place.
