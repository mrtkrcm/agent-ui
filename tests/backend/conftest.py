"""
Pytest configuration and fixtures for backend tests
"""
import pytest
import sys
import os
from pathlib import Path

# Add backend directory to path for imports
backend_dir = Path(__file__).parent.parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """Create a test client for the FastAPI app"""
    from main import app
    return TestClient(app)


@pytest.fixture
def sample_settings():
    """Sample settings for testing"""
    return {
        "endpoint": "https://api.openai.com/v1",
        "token": "test-token",
        "model": "gpt-4",
        "e2bKey": "test-e2b-key",
        "serperKey": "test-serper-key",
        "models": {
            "agent": "gpt-4",
            "code": "gpt-4",
            "research": "gpt-4",
            "chat": "gpt-4"
        }
    }


@pytest.fixture
def sample_workspace():
    """Sample workspace data for testing"""
    return {
        "version": 1,
        "tabCounter": 3,
        "activeTabId": 0,
        "notebookCounters": {
            "agent": 1,
            "code": 1,
            "research": 0,
            "chat": 0
        },
        "tabs": [
            {
                "id": 0,
                "type": "command-center",
                "title": "COMMAND",
                "messages": []
            },
            {
                "id": 1,
                "type": "agent",
                "title": "AGENT 1",
                "messages": [
                    {"role": "user", "content": "Test message"},
                    {"role": "assistant", "type": "text", "content": "Test response"}
                ]
            }
        ]
    }


@pytest.fixture
def sample_chat_messages():
    """Sample chat messages for testing"""
    return [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there!"}
    ]
