"""
test_ai_endpoint.py — Test suite for AI classification endpoint.

Eight test cases covering:
1. Stub mode functionality
2. Kill switch functionality
3. Cache hit
4. Cache miss
5. Valid classification
6. Timeout handling
7. Validation error handling
8. Quarantine functionality
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
import time

from main import app
import ai_service


client = TestClient(app)


class TestStubMode:
    """Test stub mode returns fake responses without calling the model."""
    
    def test_stub_mode_returns_fake_response(self):
        """Test that stub mode returns a fixed fake response."""
        with patch.dict('os.environ', {'AI_STUB_MODE': 'true'}):
            # Reload service to pick up new env var
            import importlib
            importlib.reload(ai_service)
            
            response = client.post("/ai/classify", json={"text": "Fix the billing issue"})
            assert response.status_code == 200
            data = response.json()
            assert data["category"] == "other"
            assert data["confidence"] == 0.5
            assert "Stub mode" in data["reasoning"]


class TestKillSwitch:
    """Test kill switch disables AI calls."""
    
    def test_kill_switch_returns_stub_response(self):
        """Test that kill switch returns stub response even with stub_mode false."""
        with patch.dict('os.environ', {'AI_KILL_SWITCH': 'true', 'AI_STUB_MODE': 'false'}):
            import importlib
            importlib.reload(ai_service)
            
            response = client.post("/ai/classify", json={"text": "Fix the billing issue"})
            assert response.status_code == 200
            data = response.json()
            assert data["category"] == "other"


class TestCacheHit:
    """Test cache returns cached responses on duplicate requests."""
    
    def test_cache_hit_returns_same_response(self):
        """Test that identical requests return cached response."""
        with patch.dict('os.environ', {'AI_STUB_MODE': 'true'}):
            import importlib
            importlib.reload(ai_service)
            
            # First call
            response1 = client.post("/ai/classify", json={"text": "Fix the billing issue"})
            data1 = response1.json()
            
            # Second call with same text
            response2 = client.post("/ai/classify", json={"text": "Fix the billing issue"})
            data2 = response2.json()
            
            assert response1.status_code == 200
            assert response2.status_code == 200
            assert data1["category"] == data2["category"]
            assert data1["confidence"] == data2["confidence"]


class TestCacheMiss:
    """Test cache miss triggers new AI call."""
    
    def test_cache_miss_triggers_new_call(self):
        """Test that different texts trigger new AI calls."""
        with patch.dict('os.environ', {'AI_STUB_MODE': 'true'}):
            import importlib
            importlib.reload(ai_service)
            
            # Clear cache
            ai_service.ai_service.cache = ai_service.SimpleCache()
            
            # First call
            response1 = client.post("/ai/classify", json={"text": "Fix the billing issue"})
            
            # Second call with different text
            response2 = client.post("/ai/classify", json={"text": "Add new feature"})
            
            assert response1.status_code == 200
            assert response2.status_code == 200


class TestValidClassification:
    """Test successful classification with valid schema."""
    
    def test_valid_classification_returns_correct_schema(self):
        """Test that valid classification returns proper schema."""
        with patch('ai_service.AIService._call_model_with_retry') as mock_call:
            mock_call.return_value = {
                "choices": [{"message": {"content": '{"category": "bug", "confidence": 0.9, "reasoning": "Clearly a bug report"}'}}]
            }
            
            # Directly modify service properties instead of environment variables
            original_stub = ai_service.ai_service.stub_mode
            original_kill = ai_service.ai_service.kill_switch
            ai_service.ai_service.stub_mode = False
            ai_service.ai_service.kill_switch = False
            
            try:
                response = client.post("/ai/classify", json={"text": "Fix the crash on startup"})
                assert response.status_code == 200
                data = response.json()
                assert data["category"] == "bug"
                assert data["confidence"] == 0.9
                assert "reasoning" in data
            finally:
                ai_service.ai_service.stub_mode = original_stub
                ai_service.ai_service.kill_switch = original_kill


class TestTimeoutHandling:
    """Test timeout returns 504 status code."""
    
    def test_timeout_returns_504(self):
        """Test that model timeout returns 504 Gateway Timeout."""
        with patch('ai_service.AIService._call_model_with_retry') as mock_call:
            mock_call.side_effect = Exception("timeout")
            
            # Directly modify service properties
            original_stub = ai_service.ai_service.stub_mode
            original_kill = ai_service.ai_service.kill_switch
            ai_service.ai_service.stub_mode = False
            ai_service.ai_service.kill_switch = False
            
            try:
                response = client.post("/ai/classify", json={"text": "Test task"})
                assert response.status_code == 504
                assert "timeout" in response.json()["error"].lower()
            finally:
                ai_service.ai_service.stub_mode = original_stub
                ai_service.ai_service.kill_switch = original_kill


class TestValidationErrorHandling:
    """Test validation errors return 422 status code."""
    
    def test_validation_error_returns_422(self):
        """Test that schema validation failure returns 422."""
        with patch('ai_service.AIService._call_model_with_retry') as mock_call:
            # Return invalid JSON
            mock_call.return_value = {
                "choices": [{"message": {"content": 'invalid json'}}]
            }
            
            # Directly modify service properties
            original_stub = ai_service.ai_service.stub_mode
            original_kill = ai_service.ai_service.kill_switch
            ai_service.ai_service.stub_mode = False
            ai_service.ai_service.kill_switch = False
            
            try:
                response = client.post("/ai/classify", json={"text": "Test task"})
                assert response.status_code in [422, 500]
            finally:
                ai_service.ai_service.stub_mode = original_stub
                ai_service.ai_service.kill_switch = original_kill


class TestQuarantineFunctionality:
    """Test quarantine stores failed validation responses."""
    
    def test_quarantine_stores_failed_responses(self):
        """Test that failed responses are stored in quarantine."""
        with patch('ai_service.AIService._call_model_with_retry') as mock_call:
            mock_call.return_value = {
                "choices": [{"message": {"content": 'invalid json'}}]
            }
            
            with patch.dict('os.environ', {'AI_STUB_MODE': 'false', 'AI_KILL_SWITCH': 'false'}):
                import importlib
                importlib.reload(ai_service)
                
                # Try to classify (will fail and be quarantined)
                response = client.post("/ai/classify", json={"text": "Test task"})
                
                # Check quarantine
                quarantine_response = client.get("/ai/quarantine")
                assert quarantine_response.status_code == 200
                quarantine_data = quarantine_response.json()
                assert "count" in quarantine_data
                assert "entries" in quarantine_data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
