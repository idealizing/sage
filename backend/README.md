# Sage Backend

The backend is a FastAPI modular monolith installed from `src/sage`.

```bash
uv run --project backend uvicorn sage.main:app --reload
uv run --project backend python -m sage.modules.knowledge.worker
```

Configuration is loaded exclusively by `sage.core.settings`. Production uses `/etc/sage/sage.env`.

The initial migration targets an empty database. See `../docs/deployment-reset.md` before deploying over an older Sage installation.
