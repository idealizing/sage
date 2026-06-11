"""Test fixtures and configuration"""
import pytest
import asyncio
from typing import AsyncGenerator

# Test configuration
TEST_DATABASE_URL = "postgresql+asyncpg://test:test@localhost:5432/sage_test"


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for each test case."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def test_pool():
    """Create a test database pool"""
    from sage.core.database import pool
    await pool.open()
    yield pool
    await pool.close()


@pytest.fixture
def test_user():
    """Test user data"""
    return {
        "id": "00000000-0000-0000-0000-000000000001",
        "username": "testuser",
        "display_name": "Test User"
    }


@pytest.fixture
def test_workspace():
    """Test workspace data"""
    return {
        "id": "00000000-0000-0000-0000-000000000010",
        "name": "Test Workspace",
        "slug": "test-workspace"
    }


@pytest.fixture
def test_knowledge_base():
    """Test knowledge base data"""
    return {
        "id": "00000000-0000-0000-0000-000000000020",
        "name": "Test KB",
        "workspace_id": "00000000-0000-0000-0000-000000000010"
    }