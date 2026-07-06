"""
Tests for A2A protocol components.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
import json
import base64


class TestExperimentationAgentExecutor:
    """Test the A2A agent executor."""
    
    @pytest.fixture
    def mock_token(self):
        """Create a mock JWT token."""
        payload = {
            "preferred_username": "test@example.com",
            "upn": "test@example.com",
            "email": "test@example.com",
        }
        # Create base64-encoded payload (simplified JWT)
        payload_json = json.dumps(payload)
        payload_b64 = base64.urlsafe_b64encode(payload_json.encode()).decode().rstrip('=')
        return f"header.{payload_b64}.signature"
    
    def test_extract_email_from_valid_token(self, mock_token):
        """Test email extraction from valid JWT."""
        # Only run if a2a-sdk is installed
        try:
            from src.api.a2a_executor import ExperimentationAgentExecutor
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        executor = ExperimentationAgentExecutor(require_auth=False)
        email = executor._extract_email_from_token(mock_token)
        assert email == "test@example.com"
    
    def test_extract_email_from_invalid_token(self):
        """Test email extraction from invalid JWT."""
        try:
            from src.api.a2a_executor import ExperimentationAgentExecutor
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        executor = ExperimentationAgentExecutor(require_auth=False)
        
        # Invalid format
        assert executor._extract_email_from_token("invalid") is None
        assert executor._extract_email_from_token("only.two") is None
        assert executor._extract_email_from_token("") is None
    
    def test_authorization_cache(self):
        """Test authorization caching."""
        try:
            from src.api.a2a_executor import ExperimentationAgentExecutor
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        executor = ExperimentationAgentExecutor(require_auth=False)
        
        # Test set and get
        executor._set_auth_cache("test_key", True)
        assert executor._get_auth_cache("test_key") is True
        
        # Test non-existent key
        assert executor._get_auth_cache("nonexistent") is None
    
    @pytest.mark.asyncio
    async def test_check_authorization_no_domains(self):
        """Test authorization with no restricted domains."""
        try:
            from src.api.a2a_executor import ExperimentationAgentExecutor
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        executor = ExperimentationAgentExecutor(
            require_auth=True,
            authorized_domains=[]  # No restrictions
        )
        
        # Should allow all when no domains configured
        result = await executor._check_authorization("anyone@anywhere.com")
        assert result is True
    
    @pytest.mark.asyncio
    async def test_check_authorization_with_domains(self):
        """Test authorization with restricted domains."""
        try:
            from src.api.a2a_executor import ExperimentationAgentExecutor
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        executor = ExperimentationAgentExecutor(
            require_auth=True,
            authorized_domains=["example.com", "company.com"]
        )
        
        # Should allow authorized domain
        result = await executor._check_authorization("user@example.com")
        assert result is True
        
        # Should deny unauthorized domain
        result = await executor._check_authorization("user@other.com")
        assert result is False


class TestRequestHandler:
    """Test the A2A request handlers."""
    
    @pytest.fixture
    def mock_handler(self):
        """Create a mock handler for testing."""
        try:
            from src.api.a2a_handlers import ExperimentationRequestHandler
            from a2a.server.tasks import InMemoryTaskStore
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        mock_task_store = InMemoryTaskStore()
        return ExperimentationRequestHandler(
            task_store=mock_task_store,
            auto_approve=False,
            require_auth=False,
        )
    
    def test_validate_create_experiment(self, mock_handler):
        """Test validation for create_experiment."""
        handler = mock_handler
        
        # Valid request
        error = handler._validate_request({
            "operation": "create_experiment",
            "business_question": "Will a new checkout flow increase conversion?"
        })
        assert error is None
        
        # Missing business_question
        error = handler._validate_request({
            "operation": "create_experiment"
        })
        assert error is not None
        assert "business_question" in error
        
        # Too short business_question
        error = handler._validate_request({
            "operation": "create_experiment",
            "business_question": "Short"
        })
        assert error is not None
    
    def test_validate_get_experiment(self, mock_handler):
        """Test validation for get_experiment."""
        handler = mock_handler
        
        # Valid request
        error = handler._validate_request({
            "operation": "get_experiment",
            "experiment_id": "exp-123"
        })
        assert error is None
        
        # Missing experiment_id
        error = handler._validate_request({
            "operation": "get_experiment"
        })
        assert error is not None
    
    def test_validate_approve_gate(self, mock_handler):
        """Test validation for approve_gate."""
        handler = mock_handler
        
        # Valid request
        error = handler._validate_request({
            "operation": "approve_gate",
            "experiment_id": "exp-123",
            "gate": "gate1_design"
        })
        assert error is None
        
        # Invalid gate
        error = handler._validate_request({
            "operation": "approve_gate",
            "experiment_id": "exp-123",
            "gate": "invalid_gate"
        })
        assert error is not None
    
    def test_validate_unknown_operation(self, mock_handler):
        """Test validation for unknown operation."""
        handler = mock_handler
        
        error = handler._validate_request({
            "operation": "unknown_op"
        })
        assert error is not None
        assert "Unknown operation" in error


class TestAgentCards:
    """Test agent card creation."""
    
    def test_create_main_agent_card(self):
        """Test main agent card creation."""
        try:
            from src.api.a2a_cards import create_experimentation_agent_card
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        card = create_experimentation_agent_card()
        
        assert card.name == "Business Experimentation Agent"
        assert card.version == "2.0.0"
        assert len(card.skills) == 6  # simulation-doe, design, analysis, monitoring, decision, knowledge
        
        skill_names = [s.name for s in card.skills]
        assert "Simulation DoE" in skill_names
        assert "Experiment Design" in skill_names
        assert "Experiment Analysis" in skill_names
        assert "Experiment Monitoring" in skill_names
        assert "Decision Support" in skill_names
        assert "Knowledge Base" in skill_names
    
    def test_get_all_agent_cards(self):
        """Test getting all agent cards — single system-level card only."""
        try:
            from src.api.a2a_cards import get_all_agent_cards
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        
        cards = get_all_agent_cards()
        
        # Single system-level agent — sub-agents are internal orchestration
        assert len(cards) == 1
        assert cards[0].name == "Business Experimentation Agent"


class TestA2AEndpoints:
    """Test A2A-related API endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        from fastapi.testclient import TestClient
        from src.api.app import app
        return TestClient(app)
    
    def test_a2a_info_endpoint(self, client):
        """Test A2A info endpoint."""
        response = client.get("/a2a/info")
        assert response.status_code == 200
        data = response.json()
        # Will show either enabled or disabled
        assert "a2a_enabled" in data
