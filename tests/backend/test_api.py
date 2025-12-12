"""
Tests for the main API endpoints
"""
import pytest
import json


class TestHealthEndpoints:
    """Test health and info endpoints"""

    def test_health_check(self, client):
        """Test the health endpoint returns OK"""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    def test_api_info(self, client):
        """Test the API info endpoint returns expected structure"""
        response = client.get("/api/info")
        assert response.status_code == 200
        data = response.json()
        # Check for expected fields in the API info
        assert "message" in data
        assert "version" in data
        assert "endpoints" in data


class TestSettingsEndpoints:
    """Test settings save/load endpoints"""

    def test_get_settings_default(self, client):
        """Test getting settings returns defaults or saved settings"""
        response = client.get("/api/settings")
        assert response.status_code == 200
        # Response should be a dict (possibly empty or with settings)
        assert isinstance(response.json(), dict)

    def test_save_and_load_settings(self, client, sample_settings, tmp_path):
        """Test saving and loading settings"""
        import main
        # Use a temp file for settings
        settings_file = tmp_path / "settings.json"
        original_settings_file = main.SETTINGS_FILE
        main.set_settings_file(str(settings_file))

        try:
            # Save settings
            response = client.post("/api/settings", json=sample_settings)
            assert response.status_code == 200

            # Load settings back
            response = client.get("/api/settings")
            assert response.status_code == 200
        finally:
            # Restore original settings file path
            main.set_settings_file(original_settings_file)


class TestWorkspaceEndpoints:
    """Test workspace persistence endpoints"""

    def test_get_workspace_default(self, client):
        """Test getting workspace returns default structure"""
        response = client.get("/api/workspace")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "tabs" in data
        assert "tabCounter" in data

    def test_save_workspace(self, client, sample_workspace, tmp_path):
        """Test saving workspace"""
        import main
        workspace_file = tmp_path / "workspace.json"
        original_workspace_file = main.WORKSPACE_FILE
        main.set_workspace_file(str(workspace_file))

        try:
            response = client.post("/api/workspace", json=sample_workspace)
            assert response.status_code == 200
            # API returns {"success": true}
            assert response.json().get("success") == True
        finally:
            main.set_workspace_file(original_workspace_file)

    def test_clear_workspace(self, client, tmp_path):
        """Test clearing workspace"""
        import main
        workspace_file = tmp_path / "workspace.json"
        original_workspace_file = main.WORKSPACE_FILE
        main.set_workspace_file(str(workspace_file))

        try:
            response = client.post("/api/workspace/clear")
            assert response.status_code == 200
            # API returns {"success": true, "workspace": {...}}
            data = response.json()
            assert data.get("success") == True
            assert "workspace" in data
        finally:
            main.set_workspace_file(original_workspace_file)

    def test_workspace_structure_validation(self, client, sample_workspace, tmp_path):
        """Test that saved workspace maintains structure"""
        import main
        workspace_file = tmp_path / "workspace.json"
        original_workspace_file = main.WORKSPACE_FILE
        main.set_workspace_file(str(workspace_file))

        try:
            # Save
            client.post("/api/workspace", json=sample_workspace)

            # Load
            response = client.get("/api/workspace")
            data = response.json()

            # Verify structure preserved
            assert data["version"] == sample_workspace["version"]
            assert data["tabCounter"] == sample_workspace["tabCounter"]
            assert len(data["tabs"]) == len(sample_workspace["tabs"])
        finally:
            main.set_workspace_file(original_workspace_file)


class TestChatEndpoints:
    """Test chat/streaming endpoints"""

    def test_chat_stream_missing_endpoint(self, client):
        """Test that chat fails without endpoint"""
        response = client.post("/api/chat/stream", json={
            "messages": [{"role": "user", "content": "Hello"}],
            "notebook_type": "chat",
            "endpoint": "",
            "token": "",
            "model": "gpt-4",
            "notebook_id": "1"
        })
        # Should return 400 for missing endpoint
        assert response.status_code == 400

    def test_chat_stream_requires_messages(self, client):
        """Test that chat requires messages"""
        response = client.post("/api/chat/stream", json={
            "messages": [],
            "notebook_type": "chat",
            "endpoint": "https://api.openai.com/v1",
            "token": "test",
            "model": "gpt-4",
            "notebook_id": "1"
        })
        # Empty messages should return 400
        assert response.status_code == 400


class TestDebugEndpoints:
    """Test debug message history endpoints"""

    def test_get_debug_messages_empty(self, client):
        """Test getting debug messages for non-existent tab"""
        response = client.get("/api/debug/messages/999")
        assert response.status_code == 200
        # API returns {"calls": []}
        data = response.json()
        assert "calls" in data
        assert data["calls"] == []

    def test_debug_messages_recorded(self, client):
        """Test that API calls are recorded for debugging"""
        # This is more of an integration test
        # The actual recording happens during chat streams
        response = client.get("/api/debug/messages/test-tab")
        assert response.status_code == 200
        assert "calls" in response.json()


class TestTitleGeneration:
    """Test title generation endpoint"""

    def test_generate_title_requires_fields(self, client):
        """Test title generation requires proper fields"""
        # Missing required fields should return 422 (validation error)
        response = client.post("/api/generate-title", json={
            "query": "Test query"
            # Missing endpoint, token, model
        })
        assert response.status_code == 422

    def test_generate_title_with_invalid_endpoint(self, client):
        """Test title generation with invalid endpoint"""
        response = client.post("/api/generate-title", json={
            "query": "Test query",
            "endpoint": "https://invalid.endpoint",
            "token": "test-token",
            "model": "gpt-4"
        })
        # Should return 500 due to connection error
        assert response.status_code == 500


class TestStaticFiles:
    """Test static file serving"""

    def test_root_serves_index(self, client):
        """Test that root serves index.html"""
        response = client.get("/")
        assert response.status_code == 200
        # Should be HTML content
        assert "text/html" in response.headers.get("content-type", "")

    def test_static_css_served(self, client):
        """Test that CSS files are served"""
        response = client.get("/style.css")
        assert response.status_code == 200
        assert "text/css" in response.headers.get("content-type", "")

    def test_static_js_served(self, client):
        """Test that JS files are served"""
        response = client.get("/script.js")
        assert response.status_code == 200
        assert "javascript" in response.headers.get("content-type", "")
