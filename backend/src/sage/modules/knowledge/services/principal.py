"""``Principal`` — the unified caller identity passed across capability services.

Every capability service method (``KnowledgeService.search``, ``MemoryService.save``,
MCP tool bodies, etc.) takes a ``Principal`` instead of a raw user/agent id. The
principal is the only identity type that crosses service boundaries, which makes
the authn/authz contract uniform: chat, web, and MCP call paths look identical
from the service's point of view.

``source`` discriminates the call path for audit logging:
  - ``"web"``  — HTTP API (frontend, scripts, REST tools)
  - ``"chat"`` — Sage Chat's own agent loop
  - ``"mcp"``  — external agent via the Sage MCP Server

``Principal`` is frozen + slotted: services can safely stash it in closures and
pass it across concurrent requests without mutation risk.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Optional

PrincipalType = Literal["user", "agent"]
PrincipalSource = Literal["web", "chat", "mcp"]


@dataclass(frozen=True, slots=True)
class Principal:
    type: PrincipalType
    user_id: str
    agent_id: Optional[str] = None
    source: PrincipalSource = "web"

    # ----- factories -----

    @classmethod
    def user(cls, user_id: str, source: PrincipalSource = "web") -> "Principal":
        """A human user. Default source is 'web' (frontend / scripts)."""
        if not user_id:
            raise ValueError("Principal.user requires a non-empty user_id")
        return cls(type="user", user_id=user_id, agent_id=None, source=source)

    @classmethod
    def agent(cls, agent_id: str, user_id: str) -> "Principal":
        """An external agent, bound to a specific user. Source is always 'mcp'."""
        if not agent_id:
            raise ValueError("Principal.agent requires a non-empty agent_id")
        if not user_id:
            raise ValueError("Principal.agent requires a bound user_id")
        return cls(type="agent", user_id=user_id, agent_id=agent_id, source="mcp")

    @classmethod
    def from_jwt(cls, current_user: dict[str, Any], source: PrincipalSource = "web") -> "Principal":
        """Build a Principal from the ``get_current_user`` dependency dict.

        The dict shape is ``{"id": uuid, "username": str, "display_name": str, "status": str}``
        (see ``sage.modules.auth.dependencies.get_current_user``).
        """
        try:
            user_id = current_user["id"]
        except (KeyError, TypeError) as e:
            raise ValueError(f"current_user dict missing 'id': {e}") from e
        return cls.user(user_id, source=source)

    # ----- predicates -----

    @property
    def is_agent(self) -> bool:
        return self.type == "agent"

    @property
    def is_user(self) -> bool:
        return self.type == "user"
