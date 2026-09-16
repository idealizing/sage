# Deploy personal knowledge while retaining existing data

Use this procedure when an existing installation must retain its accounts and
content. The destructive reset procedure in `deployment-reset.md` is a separate
option for installations that intentionally discard their previous data.

Never run `0001_initial` over an old production database. Never reset COS for
this procedure: imported documents continue to use their existing object keys.

1. Save a PostgreSQL custom-format dump, the current environment file, MCP
   configuration, frontend `dist`, and source snapshot to a private backup
   directory. Keep the original database intact.
2. Create a separate database owned by the application role. A PostgreSQL
   administrator must install `vector`; initialize the empty database with
   `alembic upgrade head` using its name in `POSTGRES_DB`. Alembic explicitly
   uses the installed psycopg 3 driver.
3. Initialize the memory tables in the target with `init_store()` / `close_store()`.
   Use the same embedding dimensions as the source.
4. With `SAGE_ENV_FILE` still pointing to the **source** configuration, rehearse:

   ```bash
   cd backend
   SAGE_ENV_FILE=/etc/sage/sage.env .venv/bin/python scripts/import_personal_database.py \
     --target-db YOUR_NEW_DATABASE --report /PRIVATE_BACKUP/import-dry-run.json
   ```

   Dry-run executes the import and field verification in a transaction and rolls
   it back. The importer rejects a populated target. Inspect the counts and any
   Agent name changes, then repeat with `--apply` and a separate report path.
5. Start a temporary API on a loopback-only port with the target database and a
   separate `SAGE_DATA_DIR`. Verify authentication, historical documents,
   sessions/citations, memories, Agent keys, MCP and real model streaming. A
   temporary Worker and synthetic document verify COS/parse/embed/retrieval.
6. Before switching, stop the old API and Worker, then verify that the source
   did not change during rehearsal:

   ```bash
   SAGE_ENV_FILE=/etc/sage/sage.env .venv/bin/python scripts/import_personal_database.py \
     --target-db YOUR_NEW_DATABASE --report /PRIVATE_BACKUP/import.json --check-source
   ```

   If it changed, create and verify another fresh target. Do not overwrite the
   source or silently continue with an out-of-date copy.
7. Update only the database selection in `/etc/sage/sage.env` (and the local
   development configuration if it pointed at the same old database). Stop the
   temporary services, start `sage-api` and `sage-worker`, validate and reload
   Nginx, then verify public HTTPS paths and authenticated browser navigation.
8. Remove only the synthetic verification account and its test objects. Retain
   the original database and backup for recovery and historical investigation.

Nginx serves `/data/sage/frontend/dist`. It must rewrite `/sage/api/` to `/api/`
and `/sage/mcp` to `/mcp` before proxying to port 8888. The API health smoke
check verifies the current document route and chat contract; `systemctl active`
alone does not establish frontend/backend compatibility.

## Import mapping

- Account IDs, password hashes, refresh tokens, Agent IDs and API-key hashes stay
  unchanged. Case-insensitive duplicate Agent names get a deterministic suffix;
  the report records the old/new name and unchanged ID.
- Documents belong to their original creator. Each document's COS key, revision,
  current chunks, timestamps and content are retained. Duplicate legacy section
  indexes are resequenced while saving `legacy_section_index` in metadata.
- Chat message IDs, text, tool calls and citation IDs remain intact. Citation
  details are reconstructed from the same owner-bound chunks. Unknown or
  cross-owner references stop the import.
- Memories and their vectors retain their existing per-user namespace and keys.
- Audit events retain old scope identifiers in `details.legacy_context`.
- Retired workspace, collection and checkpoint tables remain available in the
  untouched source database and full backup. They are not part of the new runtime.
- Failed legacy revisions with intermediate statuses become `failed`; no failed
  document is silently declared ready. No embedding calls occur during import.
