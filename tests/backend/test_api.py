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

    def test_chat_stream_accepts_frontend_context(self, client):
        """Test that chat accepts frontend_context parameter"""
        response = client.post("/api/chat/stream", json={
            "messages": [{"role": "user", "content": "Hello"}],
            "notebook_type": "code",
            "endpoint": "https://api.openai.com/v1",
            "token": "test",
            "model": "gpt-4",
            "notebook_id": "1",
            "frontend_context": {
                "theme": {
                    "name": "forest",
                    "accent": "#1b5e20",
                    "bg": "#e8f5e9",
                    "border": "#1b5e20"
                },
                "open_notebooks": ["command", "code"]
            }
        })
        # Request should be valid (actual streaming would fail due to invalid endpoint, but request is accepted)
        # The request gets accepted and starts streaming, so we won't get a 4xx error
        # Since we're using an invalid API key, it will eventually error but should accept the request format
        assert response.status_code == 200  # SSE stream starts


class TestFrontendContextModel:
    """Test FrontendContext Pydantic model"""

    def test_frontend_context_model_creation(self):
        """Test that FrontendContext model can be created"""
        import main
        ctx = main.FrontendContext(
            theme={"name": "forest", "accent": "#1b5e20", "bg": "#e8f5e9"},
            open_notebooks=["command", "code"]
        )
        assert ctx.theme["name"] == "forest"
        assert ctx.open_notebooks == ["command", "code"]

    def test_frontend_context_optional_fields(self):
        """Test that FrontendContext fields are optional"""
        import main
        ctx = main.FrontendContext()
        assert ctx.theme is None
        assert ctx.open_notebooks is None

    def test_chat_request_with_frontend_context(self):
        """Test ChatRequest with frontend_context"""
        import main
        ctx = main.FrontendContext(
            theme={"name": "sapphire", "accent": "#0d47a1"}
        )
        req = main.ChatRequest(
            messages=[],
            endpoint="https://api.openai.com/v1",
            frontend_context=ctx
        )
        assert req.frontend_context is not None
        assert req.frontend_context.theme["name"] == "sapphire"


class TestStylingContext:
    """Test styling context generation"""

    def test_get_styling_context_without_theme(self):
        """Test get_styling_context without theme"""
        import main
        result = main.get_styling_context(None)
        assert "Visual Style Guidelines" in result
        assert "minimalist" in result

    def test_get_styling_context_with_theme(self):
        """Test get_styling_context with theme"""
        import main
        theme = {"name": "forest", "accent": "#1b5e20", "bg": "#e8f5e9"}
        result = main.get_styling_context(theme)
        assert "forest" in result
        assert "#1b5e20" in result
        assert "#e8f5e9" in result

    def test_get_system_prompt_code_with_context(self):
        """Test get_system_prompt for code notebook includes styling"""
        import main
        context = {"theme": {"name": "ocean", "accent": "#00796b", "bg": "#e0f2f1"}}
        result = main.get_system_prompt("code", context)
        assert "Visual Style Guidelines" in result
        assert "ocean" in result
        assert "#00796b" in result

    def test_get_system_prompt_chat_no_styling(self):
        """Test get_system_prompt for chat notebook doesn't include styling"""
        import main
        context = {"theme": {"name": "forest", "accent": "#1b5e20"}}
        result = main.get_system_prompt("chat", context)
        # Chat notebooks should not have styling guidelines
        assert "Visual Style Guidelines" not in result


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


class TestFilesEndpoint:
    """Test file tree endpoint"""

    def test_get_files_returns_tree(self, client):
        """Test that /api/files returns a file tree"""
        response = client.get("/api/files")
        assert response.status_code == 200
        data = response.json()
        assert "root" in data
        assert "tree" in data
        assert isinstance(data["tree"], list)

    def test_get_files_with_show_hidden(self, client):
        """Test that show_hidden parameter works"""
        response = client.get("/api/files?show_hidden=true")
        assert response.status_code == 200
        data = response.json()
        assert "tree" in data

    def test_file_tree_structure(self, client):
        """Test that file tree items have correct structure"""
        response = client.get("/api/files")
        data = response.json()
        # Should have at least some items (frontend, backend folders)
        assert len(data["tree"]) > 0
        for item in data["tree"]:
            assert "name" in item
            assert "type" in item
            assert item["type"] in ["file", "folder"]
            assert "path" in item
            if item["type"] == "folder":
                assert "children" in item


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
