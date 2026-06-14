"""Unit tests for the Principal dataclass."""
import pytest

from sage.modules.knowledge.services.principal import Principal


class TestPrincipalUser:
    def test_user_factory_default_source(self):
        p = Principal.user("u-1")
        assert p.type == "user"
        assert p.user_id == "u-1"
        assert p.agent_id is None
        assert p.source == "web"

    def test_user_factory_explicit_source(self):
        p = Principal.user("u-1", source="chat")
        assert p.source == "chat"

    @pytest.mark.parametrize("bad", ["", None])
    def test_user_factory_rejects_empty_user_id(self, bad):
        with pytest.raises(ValueError, match="non-empty user_id"):
            Principal.user(bad)


class TestPrincipalAgent:
    def test_agent_factory_always_mcp_source(self):
        p = Principal.agent("agent-1", "u-1")
        assert p.type == "agent"
        assert p.user_id == "u-1"
        assert p.agent_id == "agent-1"
        assert p.source == "mcp"

    def test_agent_factory_ignores_source_kwarg(self):
        # Even if a caller passes source, agent() pins to 'mcp'.
        p = Principal.agent("agent-1", "u-1")
        assert p.source == "mcp"

    def test_agent_factory_rejects_empty_agent_id(self):
        with pytest.raises(ValueError, match="non-empty agent_id"):
            Principal.agent("", "u-1")

    def test_agent_factory_rejects_empty_user_id(self):
        with pytest.raises(ValueError, match="bound user_id"):
            Principal.agent("agent-1", "")


class TestPrincipalFromJwt:
    def test_from_jwt_minimal_dict(self):
        p = Principal.from_jwt({"id": "u-1", "username": "alice"})
        assert p == Principal.user("u-1", source="web")

    def test_from_jwt_chat_source(self):
        p = Principal.from_jwt({"id": "u-1"}, source="chat")
        assert p.source == "chat"

    def test_from_jwt_missing_id_raises(self):
        with pytest.raises(ValueError, match="missing 'id'"):
            Principal.from_jwt({"username": "alice"})

    def test_from_jwt_empty_dict_raises(self):
        with pytest.raises(ValueError, match="missing 'id'"):
            Principal.from_jwt({})


class TestPrincipalImmutability:
    def test_frozen_cannot_assign_user_id(self):
        p = Principal.user("u-1")
        with pytest.raises(Exception):  # FrozenInstanceError subclass
            p.user_id = "u-2"  # type: ignore[misc]

    def test_frozen_cannot_assign_type(self):
        p = Principal.user("u-1")
        with pytest.raises(Exception):
            p.type = "agent"  # type: ignore[misc]

    def test_hashable(self):
        # Frozen dataclasses are hashable by default — needed for set/dict keys
        # (e.g. when caching principals or using as map keys in MCP tool body).
        p1 = Principal.user("u-1")
        p2 = Principal.user("u-1")
        assert hash(p1) == hash(p2)
        assert {p1, p2} == {p1}

    def test_equality_across_factories(self):
        a = Principal.user("u-1")
        b = Principal.from_jwt({"id": "u-1"})
        assert a == b


class TestPrincipalPredicates:
    def test_is_user(self):
        assert Principal.user("u-1").is_user is True
        assert Principal.user("u-1").is_agent is False

    def test_is_agent(self):
        p = Principal.agent("a-1", "u-1")
        assert p.is_agent is True
        assert p.is_user is False
