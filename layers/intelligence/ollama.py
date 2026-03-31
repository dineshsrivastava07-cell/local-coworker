"""
Local Coworker - Intelligence Layer
Ollama LLM client with fallback support
"""

import json
import logging
from typing import Optional, Dict, Any, List, AsyncGenerator, Union
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from core.config import get_settings, OllamaConfig
from core.exceptions import (
    LLMConnectionError,
    LLMTimeoutError,
    LLMResponseError,
    ModelNotFoundError,
)

logger = logging.getLogger(__name__)


class OllamaClient:
    """
    Ollama LLM client with retry logic and fallback support
    """
    
    def __init__(self, config: Optional[OllamaConfig] = None):
        self.config = config or get_settings().ollama
        self.base_url = self.config.base_url
        self._client: Optional[httpx.AsyncClient] = None
        self._sync_client: Optional[httpx.Client] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create async HTTP client"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.config.timeout),
            )
        return self._client
    
    def _get_sync_client(self) -> httpx.Client:
        """Get or create sync HTTP client"""
        if self._sync_client is None or self._sync_client.is_closed:
            self._sync_client = httpx.Client(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.config.timeout),
            )
        return self._sync_client
    
    async def close(self):
        """Close HTTP clients"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
        if self._sync_client and not self._sync_client.is_closed:
            self._sync_client.close()
    
    async def health_check(self) -> bool:
        """Check if Ollama is running and accessible"""
        try:
            client = await self._get_client()
            response = await client.get("/api/tags")
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"Ollama health check failed: {e}")
            return False
    
    async def list_models(self) -> List[Dict[str, Any]]:
        """List available models"""
        try:
            client = await self._get_client()
            response = await client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
            return data.get("models", [])
        except httpx.ConnectError as e:
            raise LLMConnectionError(f"Cannot connect to Ollama: {e}")
        except Exception as e:
            raise LLMResponseError(f"Failed to list models: {e}")
    
    async def is_model_available(self, model: str) -> bool:
        """Check if a specific model is available"""
        try:
            models = await self.list_models()
            model_names = [m.get("name", "").split(":")[0] for m in models]
            model_base = model.split(":")[0]
            return model_base in model_names or model in [m.get("name") for m in models]
        except Exception:
            return False
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
    )
    async def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        format: Optional[str] = None,  # "json" for JSON mode
        context: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """
        Generate a completion (non-streaming)
        
        Args:
            prompt: User prompt
            model: Model name (defaults to primary_model)
            system: System prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            format: Output format ("json" for JSON mode)
            context: Context from previous generation
        
        Returns:
            Dict with response, context, and metadata
        """
        model = model or self.config.primary_model
        temperature = temperature if temperature is not None else self.config.temperature
        
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
            }
        }
        
        if system:
            payload["system"] = system
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens
        if format:
            payload["format"] = format
        if context:
            payload["context"] = context
        
        try:
            client = await self._get_client()
            response = await client.post("/api/generate", json=payload)
            response.raise_for_status()
            return response.json()
        except httpx.ConnectError as e:
            raise LLMConnectionError(f"Cannot connect to Ollama: {e}")
        except httpx.TimeoutException as e:
            raise LLMTimeoutError(f"Ollama request timed out: {e}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise ModelNotFoundError(f"Model '{model}' not found")
            raise LLMResponseError(f"Ollama error: {e}")
    
    async def generate_stream(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Generate a completion with streaming
        
        Yields:
            Text chunks as they are generated
        """
        model = model or self.config.primary_model
        temperature = temperature if temperature is not None else self.config.temperature
        
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": temperature,
            }
        }
        
        if system:
            payload["system"] = system
        
        try:
            client = await self._get_client()
            async with client.stream("POST", "/api/generate", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            data = json.loads(line)
                            if "response" in data:
                                yield data["response"]
                            if data.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue
        except httpx.ConnectError as e:
            raise LLMConnectionError(f"Cannot connect to Ollama: {e}")
        except httpx.TimeoutException as e:
            raise LLMTimeoutError(f"Ollama stream timed out: {e}")
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        format: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Chat completion with message history
        
        Args:
            messages: List of {"role": "user/assistant/system", "content": "..."}
            model: Model name
            temperature: Sampling temperature
            format: Output format ("json" for JSON mode)
            tools: Tool definitions for function calling
        
        Returns:
            Dict with message response and metadata
        """
        model = model or self.config.primary_model
        temperature = temperature if temperature is not None else self.config.temperature
        
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
            }
        }
        
        if format:
            payload["format"] = format
        if tools:
            payload["tools"] = tools
        
        try:
            client = await self._get_client()
            response = await client.post("/api/chat", json=payload)
            response.raise_for_status()
            return response.json()
        except httpx.ConnectError as e:
            raise LLMConnectionError(f"Cannot connect to Ollama: {e}")
        except httpx.TimeoutException as e:
            raise LLMTimeoutError(f"Ollama chat timed out: {e}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise ModelNotFoundError(f"Model '{model}' not found")
            raise LLMResponseError(f"Ollama chat error: {e}")
    
    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Chat completion with streaming
        
        Yields:
            Text chunks as they are generated
        """
        model = model or self.config.primary_model
        temperature = temperature if temperature is not None else self.config.temperature
        
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": temperature,
            }
        }
        
        try:
            client = await self._get_client()
            async with client.stream("POST", "/api/chat", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            data = json.loads(line)
                            msg = data.get("message", {})
                            if "content" in msg:
                                yield msg["content"]
                            if data.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue
        except httpx.ConnectError as e:
            raise LLMConnectionError(f"Cannot connect to Ollama: {e}")
        except httpx.TimeoutException as e:
            raise LLMTimeoutError(f"Ollama chat stream timed out: {e}")
    
    async def embed(
        self,
        text: Union[str, List[str]],
        model: Optional[str] = None,
    ) -> List[List[float]]:
        """
        Generate embeddings for text
        
        Args:
            text: Single string or list of strings
            model: Embedding model name
        
        Returns:
            List of embedding vectors
        """
        model = model or self.config.embedding_model
        
        if isinstance(text, str):
            text = [text]
        
        payload = {
            "model": model,
            "input": text,
        }
        
        try:
            client = await self._get_client()
            response = await client.post("/api/embed", json=payload)
            response.raise_for_status()
            data = response.json()
            return data.get("embeddings", [])
        except httpx.ConnectError as e:
            raise LLMConnectionError(f"Cannot connect to Ollama: {e}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise ModelNotFoundError(f"Embedding model '{model}' not found")
            raise LLMResponseError(f"Embedding error: {e}")
    
    async def generate_with_fallback(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
        format: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate with automatic fallback to secondary model
        """
        try:
            return await self.generate(
                prompt=prompt,
                model=self.config.primary_model,
                system=system,
                temperature=temperature,
                format=format,
            )
        except (LLMTimeoutError, ModelNotFoundError) as e:
            logger.warning(f"Primary model failed, trying fallback: {e}")
            return await self.generate(
                prompt=prompt,
                model=self.config.fallback_model,
                system=system,
                temperature=temperature,
                format=format,
            )
    
    # Synchronous methods for non-async contexts
    def generate_sync(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Synchronous version of generate"""
        model = model or self.config.primary_model
        temperature = temperature if temperature is not None else self.config.temperature
        
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature}
        }
        if system:
            payload["system"] = system
        
        client = self._get_sync_client()
        response = client.post("/api/generate", json=payload)
        response.raise_for_status()
        return response.json()
    
    def embed_sync(
        self,
        text: Union[str, List[str]],
        model: Optional[str] = None,
    ) -> List[List[float]]:
        """Synchronous version of embed"""
        model = model or self.config.embedding_model
        if isinstance(text, str):
            text = [text]
        
        payload = {"model": model, "input": text}
        client = self._get_sync_client()
        response = client.post("/api/embed", json=payload)
        response.raise_for_status()
        return response.json().get("embeddings", [])


# Singleton instance
_ollama_client: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    """Get singleton Ollama client"""
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = OllamaClient()
    return _ollama_client


async def shutdown_ollama_client():
    """Shutdown Ollama client"""
    global _ollama_client
    if _ollama_client:
        await _ollama_client.close()
        _ollama_client = None
