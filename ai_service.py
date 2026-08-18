"""
ai_service.py — LLM integration module.

Handles AI model calls with:
- Schema validation using Pydantic
- Timeout and retry logic with exponential backoff
- Response caching with cache keys
- Kill switch and stub mode for safety
- Repair retry for schema failures
"""

import os
import time
import hashlib
import json
from typing import Any, Optional
from enum import Enum

import httpx
from pydantic import BaseModel, Field, ValidationError
from dotenv import load_dotenv

load_dotenv()


# ---- Configuration ----------------------------------------------------------

class AIProvider(str, Enum):
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"


class Category(str, Enum):
    BILLING = "billing"
    BUG = "bug"
    FEATURE = "feature"
    OTHER = "other"


# ---- Pydantic Schemas -------------------------------------------------------

class TaskClassification(BaseModel):
    """Schema for AI task classification response."""
    category: Category = Field(
        description="The category of the task: billing, bug, feature, or other"
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0 and 1"
    )
    reasoning: str = Field(
        description="Brief explanation for the classification"
    )


class AIRequest(BaseModel):
    """Request schema for AI classification."""
    text: str = Field(..., min_length=1, max_length=1000)


class AIResponse(BaseModel):
    """Response schema for AI classification."""
    category: str
    confidence: float
    reasoning: str


class QuarantineEntry(BaseModel):
    """Schema for quarantined failed responses."""
    original_input: str
    failed_response: str
    validation_error: str
    timestamp: float


# ---- Cache Implementation ----------------------------------------------------

class SimpleCache:
    """In-memory cache with hash-based keys."""
    
    def __init__(self):
        self._cache: dict[str, Any] = {}
    
    def _make_key(self, input_text: str, prompt_version: str = "v1") -> str:
        """Create cache key from input and prompt version."""
        key_string = f"{input_text}:{prompt_version}"
        return hashlib.sha256(key_string.encode()).hexdigest()
    
    def get(self, input_text: str, prompt_version: str = "v1") -> Optional[Any]:
        """Get cached response if exists."""
        key = self._make_key(input_text, prompt_version)
        return self._cache.get(key)
    
    def set(self, input_text: str, value: Any, prompt_version: str = "v1") -> None:
        """Cache a response."""
        key = self._make_key(input_text, prompt_version)
        self._cache[key] = value


# ---- AI Service -------------------------------------------------------------

class AIService:
    """Service for making AI model calls with safety features."""
    
    def __init__(self):
        self.provider = AIProvider(os.getenv("AI_PROVIDER", "openrouter"))
        self.model_id = os.getenv("AI_MODEL_ID", "openrouter/free")
        self.api_key = os.getenv("AI_API_KEY", "")
        self.timeout = int(os.getenv("AI_TIMEOUT", "30"))
        self.stub_mode = os.getenv("AI_STUB_MODE", "false").lower() == "true"
        self.kill_switch = os.getenv("AI_KILL_SWITCH", "false").lower() == "true"
        self.cache = SimpleCache()
        self.quarantine: list[QuarantineEntry] = []
        
        # System prompt for task classification
        self.system_prompt = """You are a task classification assistant. 
Classify the given task into one of these categories: billing, bug, feature, or other.
Provide a confidence score (0-1) and brief reasoning.
Respond in JSON format with fields: category, confidence, reasoning."""
    
    def _should_use_stub(self) -> bool:
        """Check if stub mode or kill switch is active."""
        return self.stub_mode or self.kill_switch
    
    def _get_stub_response(self, input_text: str) -> TaskClassification:
        """Return a fixed fake response for stub mode."""
        return TaskClassification(
            category=Category.OTHER,
            confidence=0.5,
            reasoning="Stub mode - fake response"
        )
    
    def _call_openrouter(self, messages: list[dict]) -> dict:
        """Make API call to OpenRouter."""
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        data = {
            "model": self.model_id,
            "messages": messages,
            "temperature": 0.3,
            "response_format": {"type": "json_object"}
        }
        
        response = httpx.post(
            url,
            headers=headers,
            json=data,
            timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()
    
    def _call_ollama(self, messages: list[dict]) -> dict:
        """Make API call to Ollama (local)."""
        url = "http://localhost:11434/api/chat"
        data = {
            "model": self.model_id,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.3}
        }
        
        response = httpx.post(url, json=data, timeout=self.timeout)
        response.raise_for_status()
        return response.json()
    
    def _call_model_with_retry(
        self,
        messages: list[dict],
        max_retries: int = 3,
        initial_delay: float = 1.0
    ) -> dict:
        """Call model with exponential backoff retry."""
        last_error = None
        
        for attempt in range(max_retries):
            try:
                if self.provider == AIProvider.OPENROUTER:
                    return self._call_openrouter(messages)
                else:
                    return self._call_ollama(messages)
            except httpx.HTTPStatusError as e:
                last_error = e
                if e.response.status_code == 429:  # Rate limit
                    # Check for Retry-After header
                    retry_after = e.response.headers.get("Retry-After")
                    if retry_after:
                        delay = float(retry_after)
                    else:
                        delay = initial_delay * (2 ** attempt) + time.random() * 0.1
                    time.sleep(delay)
                elif e.response.status_code >= 500:
                    # Server error, retry with backoff
                    delay = initial_delay * (2 ** attempt) + time.random() * 0.1
                    time.sleep(delay)
                else:
                    # Client error, don't retry
                    raise
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                last_error = e
                delay = initial_delay * (2 ** attempt) + time.random() * 0.1
                time.sleep(delay)
        
        raise last_error or Exception("Max retries exceeded")
    
    def _extract_content(self, response: dict) -> str:
        """Extract content from model response."""
        if self.provider == AIProvider.OPENROUTER:
            return response["choices"][0]["message"]["content"]
        else:
            return response["message"]["content"]
    
    def _validate_and_repair(
        self,
        content: str,
        original_input: str
    ) -> TaskClassification:
        """Validate response against schema and attempt repair if needed."""
        try:
            data = json.loads(content)
            return TaskClassification.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as e:
            # Repair retry: send the model its broken answer
            repair_messages = [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": f"Original task: {original_input}"},
                {"role": "assistant", "content": content},
                {"role": "user", "content": f"Your previous response was invalid: {str(e)}. Please provide a valid JSON response with category, confidence, and reasoning."}
            ]
            
            try:
                repair_response = self._call_model_with_retry(repair_messages, max_retries=1)
                repair_content = self._extract_content(repair_response)
                data = json.loads(repair_content)
                return TaskClassification.model_validate(data)
            except Exception:
                # Quarantine the failed response
                self.quarantine.append(QuarantineEntry(
                    original_input=original_input,
                    failed_response=content,
                    validation_error=str(e),
                    timestamp=time.time()
                ))
                raise
    
    def classify_task(self, text: str) -> TaskClassification:
        """Classify a task using AI model."""
        # Check kill switch
        if self.kill_switch:
            return self._get_stub_response(text)
        
        # Check cache
        cached = self.cache.get(text)
        if cached:
            return cached
        
        # Check stub mode
        if self.stub_mode:
            response = self._get_stub_response(text)
            self.cache.set(text, response)
            return response
        
        # Prepare messages
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": f"Classify this task: {text}"}
        ]
        
        # Call model with retry
        response = self._call_model_with_retry(messages)
        content = self._extract_content(response)
        
        # Validate and repair if needed
        result = self._validate_and_repair(content, text)
        
        # Cache the result
        self.cache.set(text, result)
        
        return result


# Global service instance
ai_service = AIService()
