# Sage deployment repair — 2026-09-12

The public frontend already served the personal-knowledge build from
`/data/sage/frontend/dist`, but the API and Worker had remained running since
August 30 with the earlier code and database schema. The new document endpoint
returned 404. Restarting against that database alone would not have repaired it.

## Deployed state

- Public URL: `https://lizhiqi.site/sage/`.
- Source: `/data/sage`; frontend assets remain in `frontend/dist`.
- API/Worker: `sage-api.service` and `sage-worker.service`, restarted on September
  12 at 13:16 CST; the API listens on port 8888.
- Active PostgreSQL database: `sage_personal_20260912`, baseline `0001_initial`.
- `/etc/sage/sage.env` and `backend/.env` both select the new database. The updated
  embedding credential supplied in `backend/.env` was synchronized to production.
- Nginx in `blog-nginx` strips `/sage` from MCP requests, so the public endpoint
  reaches `/mcp`. Configuration source is `/data/personal-blog/nginx/nginx.conf`.

## Data preservation

The source database `chat_agent_db` is unchanged. Its full dump, environment
snapshot, MCP configuration, frontend build and source snapshot are retained in
`/data/backups/sage-repair-20260912` (private directory).

The import used a read-only source snapshot and a separate target transaction.
It verified every imported field and checked that the source had not changed
before switching. After removing the synthetic verification data, the new
database contains:

| Data | Retained records |
| --- | ---: |
| Accounts | 47 |
| Documents | 14 |
| Chat messages | 75 |
| Agents | 23 |
| Agent API keys | 23 |
| Memories | 19 |

Document sections, current chunks, vectors, refresh tokens and audit/search logs
were also copied and checked. Existing COS object keys remain unchanged. The two
pre-existing failed document jobs remain failed; they were not newly introduced
by deployment. Retired workspace/collection/checkpoint data remains in the old
database and backup.

The newer Agent named `claude` conflicted with `Claude` under the new
case-insensitive uniqueness constraint. Its display name is now
`claude (imported 0990acb7)`; its ID and API keys are unchanged. Duplicate section
indexes were resequenced with original indexes retained in section metadata.
The private `import.json` report records counts, source hashes and name mapping.

## Fixes and verification

- Alembic selects psycopg 3, matching the installed dependencies.
- Embedding requests explicitly request 1024 dimensions; the provider previously
  defaulted to 2048, which did not match the database.
- Health smoke checks now assert the personal-document route and chat contract.
- Backend: 243 tests passed. Frontend: typecheck, ESLint and three Playwright
  critical-flow tests passed.
- Public browser: real login, knowledge, memory and Agent navigation, and live
  model chat passed without browser page errors.
- Public document flow: COS upload, Worker parsing/chunking/embedding, ready state,
  retrieval, model answer with SSE citations, and Worker deletion all passed.
- Public authenticated MCP: initialization, tool discovery and owner-scoped
  knowledge search passed.
- The temporary account, document, COS object, conversations, Agent and key were
  removed. Temporary API/Worker units are stopped.

The scheduled PostgreSQL backup now includes the active Sage database in
`sage-current.dump` alongside the blog and original Sage database. The installed
backup service sets `SAGE_POSTGRES_DB=sage_personal_20260912`. A backup verification
run is retained under `verified-backup` in the private repair directory.

For future deployments, use `../deployment-preserving-data.md`. Recovery must
pair a database with compatible backend code; pointing the personal-knowledge
backend at the old database is not a valid rollback. Preserve newer production
writes before any recovery, and review only the Sage Nginx routes when applying
an older configuration snapshot because the proxy also serves other applications.
