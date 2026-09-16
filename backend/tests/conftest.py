"""Shared high-value test fixtures."""

import os

# Unit/integration fixtures must never export test traces to an external service.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

import pytest


@pytest.fixture
def test_user() -> dict[str, str]:
    return {
        "id": "00000000-0000-0000-0000-000000000001",
        "username": "testuser",
        "display_name": "Test User",
    }
