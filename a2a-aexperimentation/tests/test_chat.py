"""
Tests for the web-based Chat API endpoints.
"""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app


client = TestClient(app)


class TestChatEndpoints:
    """Tests for the /chat endpoints."""
    
    def test_chat_welcome(self):
        """Test getting welcome message and examples."""
        response = client.get("/chat/welcome")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "welcome_message" in data
        assert "example_prompts" in data
        assert "commands" in data
        
        # Check welcome message content
        assert "Welcome" in data["welcome_message"]
        assert "experiment" in data["welcome_message"].lower()
        
        # Check example prompts
        assert len(data["example_prompts"]) >= 1
        for example in data["example_prompts"]:
            assert "title" in example
            assert "prompt" in example
        
        # Check commands
        assert len(data["commands"]) >= 1
        for cmd in data["commands"]:
            assert "command" in cmd
            assert "description" in cmd
    
    def test_chat_new_session(self):
        """Test starting a new chat session."""
        response = client.post(
            "/chat",
            json={"message": "help"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "session_id" in data
        assert "messages" in data
        assert len(data["messages"]) >= 1
        
        # Should get welcome/help message
        content = data["messages"][0]["content"]
        assert "Welcome" in content or "help" in content.lower()
    
    def test_chat_with_session_id(self):
        """Test continuing a conversation with session ID."""
        # First message - creates session
        response1 = client.post(
            "/chat",
            json={"message": "help"}
        )
        assert response1.status_code == 200
        session_id = response1.json()["session_id"]
        
        # Second message - continues session
        response2 = client.post(
            "/chat",
            json={"message": "examples", "session_id": session_id}
        )
        
        assert response2.status_code == 200
        data = response2.json()
        assert data["session_id"] == session_id
    
    def test_chat_commands(self):
        """Test various chat commands."""
        commands = ["help", "examples", "status", "new"]
        
        for cmd in commands:
            response = client.post(
                "/chat",
                json={"message": cmd}
            )
            
            assert response.status_code == 200, f"Command '{cmd}' failed"
            data = response.json()
            assert len(data["messages"]) >= 1, f"No response for '{cmd}'"
    
    def test_chat_get_session(self):
        """Test getting session history."""
        # Create a session
        response1 = client.post(
            "/chat",
            json={"message": "help"}
        )
        session_id = response1.json()["session_id"]
        
        # Get session
        response2 = client.get(f"/chat/session/{session_id}")
        
        assert response2.status_code == 200
        data = response2.json()
        
        assert data["session_id"] == session_id
        assert "messages" in data
        assert "created_at" in data
        assert "updated_at" in data
    
    def test_chat_get_nonexistent_session(self):
        """Test getting a session that doesn't exist."""
        response = client.get("/chat/session/nonexistent-session-id")
        
        assert response.status_code == 404
    
    def test_chat_delete_session(self):
        """Test ending a chat session."""
        # Create a session
        response1 = client.post(
            "/chat",
            json={"message": "help"}
        )
        session_id = response1.json()["session_id"]
        
        # Delete session
        response2 = client.delete(f"/chat/session/{session_id}")
        
        assert response2.status_code == 200
        assert response2.json()["session_id"] == session_id
        
        # Verify session is gone
        response3 = client.get(f"/chat/session/{session_id}")
        assert response3.status_code == 404
    
    def test_chat_message_format(self):
        """Test that messages have correct format."""
        response = client.post(
            "/chat",
            json={"message": "help"}
        )
        
        data = response.json()
        for msg in data["messages"]:
            assert "id" in msg
            assert "role" in msg
            assert "content" in msg
            assert "timestamp" in msg
            assert msg["role"] in ["user", "assistant", "system", "agent"]


class TestChatManager:
    """Tests for the ChatManager class."""
    
    def test_parse_experiment_input(self):
        """Test parsing natural language experiment descriptions."""
        from src.api.chat import ChatManager
        
        manager = ChatManager()
        
        # Test basic input
        result = manager._parse_experiment_input(
            "We want to test a new checkout flow. Timeline: 14 days. User-level randomization."
        )
        
        assert "business_question" in result
        assert "constraints" in result
        assert result["constraints"].get("timeline_days") == 14
        assert result["constraints"].get("randomization_unit") == "user"
    
    def test_parse_with_goals(self):
        """Test parsing input with goals section."""
        from src.api.chat import ChatManager
        
        manager = ChatManager()
        
        result = manager._parse_experiment_input("""
        We want to test a new feature.
        
        Goals:
        - Increase conversion by 5%
        - Reduce bounce rate
        
        Timeline: 21 days
        """)
        
        assert len(result.get("business_goals", [])) == 2
        assert result["constraints"].get("timeline_days") == 21
    
    def test_parse_with_baseline(self):
        """Test parsing input with baseline rate."""
        from src.api.chat import ChatManager
        
        manager = ChatManager()
        
        result = manager._parse_experiment_input(
            "Test new checkout. Baseline conversion rate is 15%. Timeline: 7 days."
        )
        
        assert result["constraints"].get("baseline_rate") == 0.15
        assert result["constraints"].get("timeline_days") == 7


class TestChatStreaming:
    """Tests for streaming chat endpoints."""
    
    def test_chat_stream_endpoint_exists(self):
        """Test that the streaming endpoint exists."""
        # Note: Testing actual SSE requires async client
        # This just verifies the endpoint is configured
        response = client.post(
            "/chat/stream",
            json={"message": "help"}
        )
        
        # Should get a streaming response (not a 404 or 405)
        assert response.status_code == 200
        assert response.headers.get("content-type") == "text/event-stream; charset=utf-8"
