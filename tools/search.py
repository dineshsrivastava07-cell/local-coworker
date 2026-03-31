"""
Local Coworker - Tools Layer
Web search tool using DuckDuckGo
"""

import logging
from typing import Dict, Any, List, Optional
import httpx

from core.models import ToolType, ActionCategory
from tools.base import BaseTool, register_tool

logger = logging.getLogger(__name__)


@register_tool
class SearchTool(BaseTool):
    """
    Web search tool
    
    Uses DuckDuckGo for web searches (no API key required)
    Optionally supports Tavily for enhanced search
    
    Actions:
    - web_search: Search the web
    - news_search: Search for news
    - image_search: Search for images
    """
    
    name = "search"
    description = "Search the web for information using DuckDuckGo"
    tool_type = ToolType.SEARCH
    default_category = ActionCategory.SAFE
    
    def __init__(self, tavily_api_key: Optional[str] = None):
        super().__init__()
        self.tavily_api_key = tavily_api_key
        self._ddg_url = "https://api.duckduckgo.com/"
        self._http_client: Optional[httpx.AsyncClient] = None
    
    def _register_actions(self):
        self._actions = {
            "web_search": self.web_search,
            "news_search": self.news_search,
            "instant_answer": self.instant_answer,
        }
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client"""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(timeout=30.0)
        return self._http_client
    
    async def close(self):
        """Close HTTP client"""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
    
    # ========================================================================
    # Search Operations
    # ========================================================================
    
    async def web_search(
        self,
        query: str,
        max_results: int = 10,
        region: str = "wt-wt",  # Worldwide
    ) -> Dict[str, Any]:
        """
        Search the web using DuckDuckGo
        
        Args:
            query: Search query
            max_results: Maximum results to return
            region: Region code (e.g., us-en, uk-en, in-en)
        
        Returns:
            Dict with search results
        """
        try:
            # Try using duckduckgo-search library
            from duckduckgo_search import DDGS
            
            with DDGS() as ddgs:
                results = list(ddgs.text(
                    query,
                    region=region,
                    max_results=max_results,
                ))
            
            formatted_results = []
            for r in results:
                formatted_results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", r.get("link", "")),
                    "snippet": r.get("body", r.get("snippet", "")),
                })
            
            return {
                "query": query,
                "results": formatted_results,
                "total": len(formatted_results),
                "source": "duckduckgo",
            }
            
        except ImportError:
            # Fallback to DuckDuckGo API (limited)
            return await self._ddg_api_search(query, max_results)
        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return {
                "query": query,
                "results": [],
                "total": 0,
                "error": str(e),
            }
    
    async def _ddg_api_search(
        self,
        query: str,
        max_results: int = 10,
    ) -> Dict[str, Any]:
        """Fallback DDG API search (instant answers only)"""
        client = await self._get_client()
        
        params = {
            "q": query,
            "format": "json",
            "no_html": 1,
            "skip_disambig": 1,
        }
        
        try:
            response = await client.get(self._ddg_url, params=params)
            response.raise_for_status()
            data = response.json()
            
            results = []
            
            # Abstract
            if data.get("Abstract"):
                results.append({
                    "title": data.get("Heading", "Answer"),
                    "url": data.get("AbstractURL", ""),
                    "snippet": data.get("Abstract", ""),
                    "source": data.get("AbstractSource", ""),
                })
            
            # Related topics
            for topic in data.get("RelatedTopics", [])[:max_results - len(results)]:
                if isinstance(topic, dict) and "Text" in topic:
                    results.append({
                        "title": topic.get("Text", "")[:100],
                        "url": topic.get("FirstURL", ""),
                        "snippet": topic.get("Text", ""),
                    })
            
            return {
                "query": query,
                "results": results,
                "total": len(results),
                "source": "duckduckgo_api",
                "note": "Limited results from instant answer API",
            }
            
        except Exception as e:
            logger.error(f"DDG API search failed: {e}")
            return {
                "query": query,
                "results": [],
                "total": 0,
                "error": str(e),
            }
    
    async def news_search(
        self,
        query: str,
        max_results: int = 10,
        region: str = "wt-wt",
        time_range: str = "w",  # d=day, w=week, m=month
    ) -> Dict[str, Any]:
        """
        Search for news articles
        
        Args:
            query: Search query
            max_results: Maximum results
            region: Region code
            time_range: Time filter (d=day, w=week, m=month)
        
        Returns:
            Dict with news results
        """
        try:
            from duckduckgo_search import DDGS
            
            with DDGS() as ddgs:
                results = list(ddgs.news(
                    query,
                    region=region,
                    max_results=max_results,
                    timelimit=time_range,
                ))
            
            formatted_results = []
            for r in results:
                formatted_results.append({
                    "title": r.get("title", ""),
                    "url": r.get("url", r.get("link", "")),
                    "snippet": r.get("body", ""),
                    "source": r.get("source", ""),
                    "date": r.get("date", ""),
                })
            
            return {
                "query": query,
                "results": formatted_results,
                "total": len(formatted_results),
                "source": "duckduckgo_news",
            }
            
        except ImportError:
            return {
                "query": query,
                "results": [],
                "total": 0,
                "error": "duckduckgo-search package not installed",
            }
        except Exception as e:
            logger.error(f"News search failed: {e}")
            return {
                "query": query,
                "results": [],
                "total": 0,
                "error": str(e),
            }
    
    async def instant_answer(self, query: str) -> Dict[str, Any]:
        """
        Get instant answer from DuckDuckGo
        
        Good for quick facts, definitions, calculations
        """
        client = await self._get_client()
        
        params = {
            "q": query,
            "format": "json",
            "no_html": 1,
        }
        
        try:
            response = await client.get(self._ddg_url, params=params)
            response.raise_for_status()
            data = response.json()
            
            answer = {
                "query": query,
                "type": data.get("Type", ""),
            }
            
            # Check for different answer types
            if data.get("Answer"):
                answer["answer"] = data["Answer"]
                answer["answer_type"] = data.get("AnswerType", "")
            
            if data.get("Abstract"):
                answer["abstract"] = data["Abstract"]
                answer["abstract_source"] = data.get("AbstractSource", "")
                answer["abstract_url"] = data.get("AbstractURL", "")
            
            if data.get("Definition"):
                answer["definition"] = data["Definition"]
                answer["definition_source"] = data.get("DefinitionSource", "")
            
            if data.get("Image"):
                answer["image"] = data["Image"]
            
            # Infobox data
            if data.get("Infobox", {}).get("content"):
                answer["infobox"] = data["Infobox"]["content"]
            
            return answer
            
        except Exception as e:
            logger.error(f"Instant answer failed: {e}")
            return {
                "query": query,
                "error": str(e),
            }


# Optional: Tavily integration for enhanced search
class TavilySearchTool(BaseTool):
    """
    Enhanced web search using Tavily API
    
    Requires TAVILY_API_KEY environment variable
    """
    
    name = "tavily_search"
    description = "Enhanced web search with AI-powered results"
    tool_type = ToolType.SEARCH
    default_category = ActionCategory.SAFE
    
    def __init__(self, api_key: str):
        super().__init__()
        self.api_key = api_key
        self.base_url = "https://api.tavily.com"
    
    def _register_actions(self):
        self._actions = {
            "search": self.search,
            "search_context": self.search_context,
        }
    
    async def search(
        self,
        query: str,
        search_depth: str = "basic",  # basic or advanced
        max_results: int = 5,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Search using Tavily API"""
        async with httpx.AsyncClient() as client:
            payload = {
                "api_key": self.api_key,
                "query": query,
                "search_depth": search_depth,
                "max_results": max_results,
            }
            
            if include_domains:
                payload["include_domains"] = include_domains
            if exclude_domains:
                payload["exclude_domains"] = exclude_domains
            
            try:
                response = await client.post(
                    f"{self.base_url}/search",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                
                return {
                    "query": query,
                    "results": data.get("results", []),
                    "answer": data.get("answer"),
                    "source": "tavily",
                }
                
            except Exception as e:
                logger.error(f"Tavily search failed: {e}")
                return {
                    "query": query,
                    "results": [],
                    "error": str(e),
                }
    
    async def search_context(
        self,
        query: str,
        max_tokens: int = 4000,
    ) -> Dict[str, Any]:
        """Get search results optimized for LLM context"""
        async with httpx.AsyncClient() as client:
            payload = {
                "api_key": self.api_key,
                "query": query,
                "max_tokens": max_tokens,
            }
            
            try:
                response = await client.post(
                    f"{self.base_url}/search/context",
                    json=payload,
                )
                response.raise_for_status()
                
                return {
                    "query": query,
                    "context": response.text,
                    "source": "tavily_context",
                }
                
            except Exception as e:
                logger.error(f"Tavily context search failed: {e}")
                return {
                    "query": query,
                    "context": "",
                    "error": str(e),
                }
