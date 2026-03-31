"""
Local Coworker - Tools Layer
Browser automation tool using Playwright
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from pathlib import Path
from datetime import datetime

from core.models import ToolType, ActionCategory
from core.config import get_settings
from tools.base import BaseTool, register_tool

logger = logging.getLogger(__name__)


@register_tool
class BrowserTool(BaseTool):
    """
    Browser automation tool using Playwright
    
    Actions:
    - open_url: Navigate to a URL
    - click: Click an element
    - type_text: Type text into an element
    - scroll: Scroll the page
    - screenshot: Take a screenshot
    - get_content: Get page content
    - fill_form: Fill form fields
    - execute_js: Execute JavaScript
    """
    
    name = "browser"
    description = "Browser automation: navigate, click, type, scroll, screenshot"
    tool_type = ToolType.BROWSER
    default_category = ActionCategory.MODERATE
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self._browser = None
        self._context = None
        self._page = None
        self._initialized = False
    
    def _register_actions(self):
        self._actions = {
            "open_url": self.open_url,
            "click": self.click,
            "type_text": self.type_text,
            "scroll": self.scroll,
            "screenshot": self.screenshot,
            "get_content": self.get_content,
            "get_text": self.get_text,
            "fill_form": self.fill_form,
            "execute_js": self.execute_js,
            "wait_for": self.wait_for,
            "get_elements": self.get_elements,
            "close": self.close_browser,
        }
    
    async def _ensure_initialized(self):
        """Initialize browser if not already done"""
        if self._initialized and self._page:
            return
        
        try:
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            
            browser_type = self.settings.goose.browser
            
            if browser_type == "chromium":
                self._browser = await self._playwright.chromium.launch(
                    headless=self.settings.goose.headless,
                    slow_mo=self.settings.goose.slow_mo,
                )
            elif browser_type == "firefox":
                self._browser = await self._playwright.firefox.launch(
                    headless=self.settings.goose.headless,
                    slow_mo=self.settings.goose.slow_mo,
                )
            elif browser_type == "webkit":
                self._browser = await self._playwright.webkit.launch(
                    headless=self.settings.goose.headless,
                    slow_mo=self.settings.goose.slow_mo,
                )
            else:
                self._browser = await self._playwright.chromium.launch(
                    headless=self.settings.goose.headless,
                    slow_mo=self.settings.goose.slow_mo,
                )
            
            self._context = await self._browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            )
            
            self._page = await self._context.new_page()
            self._initialized = True
            
            logger.info(f"Browser initialized: {browser_type}")
            
        except ImportError:
            raise RuntimeError(
                "Playwright not installed. Run: pip install playwright && playwright install"
            )
        except Exception as e:
            logger.error(f"Browser initialization failed: {e}")
            raise
    
    async def close_browser(self) -> Dict[str, Any]:
        """Close the browser"""
        if self._browser:
            await self._browser.close()
        if hasattr(self, '_playwright') and self._playwright:
            await self._playwright.stop()
        
        self._browser = None
        self._context = None
        self._page = None
        self._initialized = False
        
        return {"action": "close", "success": True}
    
    # ========================================================================
    # Navigation Operations
    # ========================================================================
    
    async def open_url(
        self,
        url: str,
        wait_until: str = "domcontentloaded",  # load, domcontentloaded, networkidle
        timeout: int = 30000,
    ) -> Dict[str, Any]:
        """
        Navigate to a URL
        
        Args:
            url: URL to navigate to
            wait_until: Wait condition
            timeout: Timeout in milliseconds
        
        Returns:
            Dict with navigation result
        """
        await self._ensure_initialized()
        
        try:
            response = await self._page.goto(
                url,
                wait_until=wait_until,
                timeout=timeout,
            )
            
            return {
                "action": "open_url",
                "url": url,
                "final_url": self._page.url,
                "status": response.status if response else None,
                "success": True,
            }
        except Exception as e:
            logger.error(f"Navigation failed: {e}")
            return {
                "action": "open_url",
                "url": url,
                "success": False,
                "error": str(e),
            }
    
    # ========================================================================
    # Interaction Operations
    # ========================================================================
    
    async def click(
        self,
        selector: str,
        button: str = "left",  # left, right, middle
        click_count: int = 1,
        timeout: int = 30000,
    ) -> Dict[str, Any]:
        """
        Click an element
        
        Args:
            selector: CSS selector or text selector
            button: Mouse button
            click_count: Number of clicks
            timeout: Timeout in milliseconds
        """
        await self._ensure_initialized()
        
        try:
            await self._page.click(
                selector,
                button=button,
                click_count=click_count,
                timeout=timeout,
            )
            
            return {
                "action": "click",
                "selector": selector,
                "success": True,
            }
        except Exception as e:
            logger.error(f"Click failed: {e}")
            return {
                "action": "click",
                "selector": selector,
                "success": False,
                "error": str(e),
            }
    
    async def type_text(
        self,
        selector: str,
        text: str,
        delay: int = 50,  # Delay between keystrokes
        clear_first: bool = True,
        timeout: int = 30000,
    ) -> Dict[str, Any]:
        """
        Type text into an element
        
        Args:
            selector: CSS selector
            text: Text to type
            delay: Delay between keystrokes (ms)
            clear_first: Clear existing content first
            timeout: Timeout in milliseconds
        """
        await self._ensure_initialized()
        
        try:
            if clear_first:
                await self._page.fill(selector, "", timeout=timeout)
            
            await self._page.type(selector, text, delay=delay, timeout=timeout)
            
            return {
                "action": "type_text",
                "selector": selector,
                "text_length": len(text),
                "success": True,
            }
        except Exception as e:
            logger.error(f"Type failed: {e}")
            return {
                "action": "type_text",
                "selector": selector,
                "success": False,
                "error": str(e),
            }
    
    async def fill_form(
        self,
        fields: Dict[str, str],
        submit_selector: Optional[str] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Fill multiple form fields
        
        Args:
            fields: Dict of {selector: value}
            submit_selector: Optional submit button selector
            dry_run: If True, don't actually submit
        """
        await self._ensure_initialized()
        
        results = []
        
        for selector, value in fields.items():
            try:
                await self._page.fill(selector, value)
                results.append({
                    "selector": selector,
                    "success": True,
                })
            except Exception as e:
                results.append({
                    "selector": selector,
                    "success": False,
                    "error": str(e),
                })
        
        submitted = False
        if submit_selector and not dry_run:
            try:
                await self._page.click(submit_selector)
                submitted = True
            except Exception as e:
                logger.error(f"Form submit failed: {e}")
        
        return {
            "action": "fill_form",
            "fields_filled": len([r for r in results if r["success"]]),
            "total_fields": len(fields),
            "submitted": submitted,
            "dry_run": dry_run,
            "results": results,
        }
    
    async def scroll(
        self,
        direction: str = "down",  # up, down, left, right
        amount: int = 500,
        selector: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Scroll the page or element
        
        Args:
            direction: Scroll direction
            amount: Scroll amount in pixels
            selector: Optional element selector to scroll
        """
        await self._ensure_initialized()
        
        try:
            if selector:
                element = await self._page.query_selector(selector)
                if element:
                    if direction == "down":
                        await element.evaluate(f"el => el.scrollTop += {amount}")
                    elif direction == "up":
                        await element.evaluate(f"el => el.scrollTop -= {amount}")
            else:
                if direction == "down":
                    await self._page.evaluate(f"window.scrollBy(0, {amount})")
                elif direction == "up":
                    await self._page.evaluate(f"window.scrollBy(0, -{amount})")
                elif direction == "right":
                    await self._page.evaluate(f"window.scrollBy({amount}, 0)")
                elif direction == "left":
                    await self._page.evaluate(f"window.scrollBy(-{amount}, 0)")
            
            return {
                "action": "scroll",
                "direction": direction,
                "amount": amount,
                "success": True,
            }
        except Exception as e:
            logger.error(f"Scroll failed: {e}")
            return {
                "action": "scroll",
                "success": False,
                "error": str(e),
            }
    
    # ========================================================================
    # Content Extraction
    # ========================================================================
    
    async def get_content(
        self,
        selector: Optional[str] = None,
        include_html: bool = False,
    ) -> Dict[str, Any]:
        """
        Get page or element content
        
        Args:
            selector: Optional element selector (None for full page)
            include_html: Include raw HTML
        """
        await self._ensure_initialized()
        
        try:
            if selector:
                element = await self._page.query_selector(selector)
                if element:
                    text = await element.inner_text()
                    html = await element.inner_html() if include_html else None
                else:
                    return {
                        "action": "get_content",
                        "selector": selector,
                        "success": False,
                        "error": "Element not found",
                    }
            else:
                text = await self._page.inner_text("body")
                html = await self._page.content() if include_html else None
            
            return {
                "action": "get_content",
                "selector": selector,
                "url": self._page.url,
                "title": await self._page.title(),
                "text": text[:10000],  # Limit text length
                "html": html[:50000] if html else None,
                "success": True,
            }
        except Exception as e:
            logger.error(f"Get content failed: {e}")
            return {
                "action": "get_content",
                "success": False,
                "error": str(e),
            }
    
    async def get_text(self, selector: str) -> Dict[str, Any]:
        """Get text content of an element"""
        await self._ensure_initialized()
        
        try:
            element = await self._page.query_selector(selector)
            if element:
                text = await element.inner_text()
                return {
                    "action": "get_text",
                    "selector": selector,
                    "text": text,
                    "success": True,
                }
            else:
                return {
                    "action": "get_text",
                    "selector": selector,
                    "success": False,
                    "error": "Element not found",
                }
        except Exception as e:
            return {
                "action": "get_text",
                "selector": selector,
                "success": False,
                "error": str(e),
            }
    
    async def get_elements(
        self,
        selector: str,
        attributes: List[str] = None,
        max_elements: int = 50,
    ) -> Dict[str, Any]:
        """
        Get multiple elements matching selector
        
        Args:
            selector: CSS selector
            attributes: List of attributes to extract
            max_elements: Maximum elements to return
        """
        await self._ensure_initialized()
        attributes = attributes or ["text", "href", "src"]
        
        try:
            elements = await self._page.query_selector_all(selector)
            results = []
            
            for i, element in enumerate(elements[:max_elements]):
                item = {"index": i}
                
                if "text" in attributes:
                    item["text"] = await element.inner_text()
                
                for attr in attributes:
                    if attr != "text":
                        val = await element.get_attribute(attr)
                        if val:
                            item[attr] = val
                
                results.append(item)
            
            return {
                "action": "get_elements",
                "selector": selector,
                "count": len(results),
                "elements": results,
                "success": True,
            }
        except Exception as e:
            return {
                "action": "get_elements",
                "selector": selector,
                "success": False,
                "error": str(e),
            }
    
    # ========================================================================
    # Screenshot & Utility
    # ========================================================================
    
    async def screenshot(
        self,
        path: Optional[str] = None,
        full_page: bool = False,
        selector: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Take a screenshot
        
        Args:
            path: Save path (auto-generated if not provided)
            full_page: Capture full page
            selector: Screenshot specific element
        """
        await self._ensure_initialized()
        
        if not path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            screenshot_dir = Path(self.settings.goose.screenshot_dir)
            screenshot_dir.mkdir(parents=True, exist_ok=True)
            path = str(screenshot_dir / f"screenshot_{timestamp}.png")
        
        try:
            if selector:
                element = await self._page.query_selector(selector)
                if element:
                    await element.screenshot(path=path)
                else:
                    return {
                        "action": "screenshot",
                        "success": False,
                        "error": "Element not found",
                    }
            else:
                await self._page.screenshot(path=path, full_page=full_page)
            
            return {
                "action": "screenshot",
                "path": path,
                "full_page": full_page,
                "success": True,
            }
        except Exception as e:
            return {
                "action": "screenshot",
                "success": False,
                "error": str(e),
            }
    
    async def execute_js(self, script: str) -> Dict[str, Any]:
        """Execute JavaScript on the page"""
        await self._ensure_initialized()
        
        try:
            result = await self._page.evaluate(script)
            return {
                "action": "execute_js",
                "result": result,
                "success": True,
            }
        except Exception as e:
            return {
                "action": "execute_js",
                "success": False,
                "error": str(e),
            }
    
    async def wait_for(
        self,
        selector: Optional[str] = None,
        state: str = "visible",  # visible, hidden, attached, detached
        timeout: int = 30000,
    ) -> Dict[str, Any]:
        """
        Wait for an element or condition
        
        Args:
            selector: Element selector to wait for
            state: Element state to wait for
            timeout: Timeout in milliseconds
        """
        await self._ensure_initialized()
        
        try:
            if selector:
                await self._page.wait_for_selector(
                    selector,
                    state=state,
                    timeout=timeout,
                )
            else:
                await self._page.wait_for_load_state("networkidle", timeout=timeout)
            
            return {
                "action": "wait_for",
                "selector": selector,
                "state": state,
                "success": True,
            }
        except Exception as e:
            return {
                "action": "wait_for",
                "selector": selector,
                "success": False,
                "error": str(e),
            }
