"""Safely remove Sage-owned COS objects before a clean deployment.

Dry-run is the default.  Destructive execution requires the exact confirmation
token and only ever touches the configured RAG prefix plus ``uploads/``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator

from qcloud_cos import CosConfig, CosS3Client

from sage.core.settings import settings

CONFIRMATION = "RESET-SAGE"


def _safe_prefixes() -> tuple[str, str]:
    rag = settings.cos_rag_prefix.strip().strip("/")
    prefixes = (f"{rag}/", "uploads/")
    if not rag or rag in {".", ".."}:
        raise RuntimeError("COS_RAG_PREFIX must be a non-empty, scoped prefix")
    if any(prefix in {"/", ""} or not prefix.endswith("/") for prefix in prefixes):
        raise RuntimeError("refusing to operate on an unsafe COS prefix")
    return prefixes


def _client() -> CosS3Client:
    required = {
        "COS_SECRET_ID": settings.cos_secret_id,
        "COS_SECRET_KEY": settings.cos_secret_key,
        "COS_REGION": settings.cos_region,
        "COS_BUCKET_NAME": settings.cos_bucket,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"missing COS configuration: {', '.join(missing)}")
    return CosS3Client(
        CosConfig(
            Region=settings.cos_region,
            SecretId=settings.cos_secret_id,
            SecretKey=settings.cos_secret_key,
        )
    )


def _iter_keys(client: CosS3Client, prefix: str) -> Iterator[str]:
    marker = ""
    while True:
        response = client.list_objects(
            Bucket=settings.cos_bucket,
            Prefix=prefix,
            Marker=marker,
            MaxKeys=1000,
        )
        for item in response.get("Contents", []):
            key = item.get("Key")
            if key and key.startswith(prefix):
                yield key
        if response.get("IsTruncated") not in {True, "true", "True", 1, "1"}:
            break
        marker = response.get("NextMarker", "")
        if not marker:
            raise RuntimeError("COS pagination was truncated without NextMarker")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="list the exact prefixes and object count without deleting (default)",
    )
    mode.add_argument(
        "--confirm",
        help=f"execute deletion only when set to {CONFIRMATION!r}; omit for dry-run",
    )
    args = parser.parse_args()

    client = _client()
    prefixes = _safe_prefixes()
    keys = [key for prefix in prefixes for key in _iter_keys(client, prefix)]

    print(f"bucket: {settings.cos_bucket}")
    print(f"prefixes: {', '.join(prefixes)}")
    print(f"objects: {len(keys)}")

    if args.confirm is None:
        print("dry-run only; no objects were deleted")
        return 0
    if args.confirm != CONFIRMATION:
        print("invalid confirmation token; nothing was deleted", file=sys.stderr)
        return 2

    for start in range(0, len(keys), 1000):
        batch = keys[start:start + 1000]
        response = client.delete_objects(
            Bucket=settings.cos_bucket,
            Delete={"Object": [{"Key": key} for key in batch], "Quiet": "true"},
        )
        errors = response.get("Error", [])
        if errors:
            raise RuntimeError(f"COS rejected {len(errors)} object deletions")
    print(f"deleted {len(keys)} Sage-owned COS objects")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
