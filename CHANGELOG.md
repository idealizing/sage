# Changelog

## 1.0.0-rc.1

- Reorganized the backend as a `src/sage` modular monolith.
- Reorganized the frontend around `app`, `shared`, and business features.
- Removed legacy local RAG routes and duplicated RAG implementations.
- Separated runtime data, deployment assets, tests, and documentation from source code.
- Made external MCP services optional integrations.

### Known limitations (-> 1.0.0-rc.2)

- 8 of 41 OpenAPI paths exercised by tiered smoke tests; full integration coverage lands in rc.2 (see `scripts/smoke/COVERAGE.md`).
- `sage-api` listens on `0.0.0.0:8888`; only reverse-proxied traffic is supported today. The Docker `blog-nginx` container lives on a different Docker network (`172.23.0.0/16`) than the host bridge (`172.17.0.0/16`), so binding to `127.0.0.1` would 502 the production. See `docs/operations/firewall.md` for the short-term mitigation and the long-term containerisation plan.
- Frontend vendor chunk split is partial (`vue-vendor` + `ui-vendor`); revisit once feature inventory is stable.
- No CI lint enforcement (Ruff, Pyright, ESLint) yet; config files are absent from the repository.
- No Pydantic-settings startup validation: missing `DATABASE_URL` and friends fail at first query, not at boot.
- No `WatchdogSec=` on `sage-worker.service`; its only failure signal is the absence of progress in PostgreSQL.
- No documented backup/restore runbook for PostgreSQL or COS.
