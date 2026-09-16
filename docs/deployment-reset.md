# Personal knowledge deployment reset

This release intentionally starts from an empty database. It does not migrate old accounts, conversations, documents, memories, or Agent data.

## Preflight

- Back up anything that must be retained outside this release process.
- Confirm `COS_BUCKET_NAME` and `COS_RAG_PREFIX` point at the intended deployment.
- Provision a new, empty PostgreSQL database with permission to create the `pgcrypto`, `vector`, and `pg_trgm` extensions.

## Deployment order

1. Stop the Sage API and Worker services.
2. Preview only the Sage-owned COS objects:

   ```bash
   cd backend
   uv run python scripts/reset_storage.py --dry-run
   ```

3. Review the exact bucket, the configured RAG prefix, `uploads/`, and the object count. To delete only those objects, rerun with the explicit token:

   ```bash
   uv run python scripts/reset_storage.py --confirm RESET-SAGE
   ```

4. Point Sage at the new empty database and initialize it:

   ```bash
   cd backend
   uv run alembic upgrade head
   ```

5. Start the API, then the Worker.
6. Run the read-only smoke checks, followed by the acceptance flow if external model and embedding services are configured:

   ```bash
   scripts/smoke/run.sh
   scripts/smoke/run.sh acceptance
   ```

The reset script never deletes an entire bucket. Dry-run is the default, and destructive execution accepts only the exact confirmation token shown above.
