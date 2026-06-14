"""Session-id derivation utilities.

Bug C fix: the legacy ``f"{user_id}:{raw_session_id}"`` composite breaks any
UUID-typed session_id column (e.g. ``rag_search_logs.session_id``) and yields
inconsistent values between the save and load paths.

This module exposes a deterministic UUID5 derivation that
- is a syntactically valid UUID (so it fits in UUID columns);
- is one-to-one per (user_id, raw_session_id) pair (same input → same UUID);
- does not embed user_id in plaintext (user isolation is enforced by the
  hash input, not by inspection of the hash output).
"""
import uuid

# Fixed namespace — never change this, otherwise every existing session becomes
# unreachable. NAMESPACE_DNS is the standard "site/app identifier" namespace.
_SESSION_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")


def derive_session_id(user_id: str, raw_session_id: str) -> str:
    """Return the deterministic UUID5 hash for a (user, session) pair.

    Both writers and readers must call this with the same arguments so the
    hash matches and history round-trips work.
    """
    return str(uuid.uuid5(_SESSION_NS, f"{user_id}:{raw_session_id}"))