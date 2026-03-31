"""
Tools Layer - Email Tool
Provides email composition capabilities using browser automation.
Note: This uses browser automation for web-based email (Gmail, Outlook, etc.)
      rather than SMTP to avoid credential management.
"""
import asyncio
import logging
from typing import Optional
from dataclasses import dataclass
from enum import Enum

from core.models import ActionCategory
from tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)


class EmailProvider(str, Enum):
    """Supported email providers."""
    GMAIL = "gmail"
    OUTLOOK = "outlook"
    YAHOO = "yahoo"


@dataclass
class EmailDraft:
    """Represents an email draft."""
    to: list[str]
    subject: str
    body: str
    cc: Optional[list[str]] = None
    bcc: Optional[list[str]] = None
    attachments: Optional[list[str]] = None
    is_html: bool = False


class EmailTool(BaseTool):
    """
    Tool for composing and sending emails via browser automation.
    Uses the browser's logged-in session for authentication.
    """
    
    name = "email"
    description = "Compose and send emails using browser-based email clients"
    
    def __init__(self, default_provider: EmailProvider = EmailProvider.GMAIL):
        """
        Initialize the email tool.
        
        Args:
            default_provider: Default email provider to use
        """
        super().__init__()
        self.default_provider = default_provider
        self._browser = None
        
        # Register actions
        self.register_action("compose", self.compose_email)
        self.register_action("compose_draft", self.compose_draft)
        self.register_action("send", self.send_email)
        self.register_action("open_inbox", self.open_inbox)
        self.register_action("search", self.search_emails)
    
    def get_action_category(self, action: str, params: dict) -> ActionCategory:
        """Get the category for an action."""
        if action == "send":
            return ActionCategory.CRITICAL
        elif action in ["compose", "compose_draft"]:
            return ActionCategory.MODERATE
        else:
            return ActionCategory.SAFE
    
    def _get_browser(self):
        """Get or create browser tool instance."""
        if self._browser is None:
            from tools.browser import browser_tool
            self._browser = browser_tool
        return self._browser
    
    def _get_provider_urls(self, provider: EmailProvider) -> dict:
        """Get URLs for an email provider."""
        urls = {
            EmailProvider.GMAIL: {
                "compose": "https://mail.google.com/mail/?view=cm",
                "inbox": "https://mail.google.com/mail/u/0/#inbox",
                "search": "https://mail.google.com/mail/u/0/#search/{query}"
            },
            EmailProvider.OUTLOOK: {
                "compose": "https://outlook.live.com/mail/0/deeplink/compose",
                "inbox": "https://outlook.live.com/mail/0/",
                "search": "https://outlook.live.com/mail/0/search/{query}"
            },
            EmailProvider.YAHOO: {
                "compose": "https://compose.mail.yahoo.com/",
                "inbox": "https://mail.yahoo.com/d/folders/1",
                "search": "https://mail.yahoo.com/d/search/keyword={query}"
            }
        }
        return urls.get(provider, urls[EmailProvider.GMAIL])
    
    async def compose_email(
        self,
        to: str | list[str],
        subject: str,
        body: str,
        cc: Optional[str | list[str]] = None,
        bcc: Optional[str | list[str]] = None,
        provider: Optional[str] = None,
        open_in_browser: bool = True
    ) -> ToolResult:
        """
        Compose an email. Opens the compose window in the browser.
        Does NOT automatically send - user must review and click send.
        
        Args:
            to: Recipient email(s)
            subject: Email subject
            body: Email body
            cc: CC recipient(s)
            bcc: BCC recipient(s)
            provider: Email provider (gmail, outlook, yahoo)
            open_in_browser: Whether to open compose window
            
        Returns:
            ToolResult
        """
        try:
            # Normalize recipients
            to_list = [to] if isinstance(to, str) else to
            cc_list = [cc] if isinstance(cc, str) else (cc or [])
            bcc_list = [bcc] if isinstance(bcc, str) else (bcc or [])
            
            # Get provider
            email_provider = EmailProvider(provider) if provider else self.default_provider
            urls = self._get_provider_urls(email_provider)
            
            # Build compose URL with parameters
            if email_provider == EmailProvider.GMAIL:
                import urllib.parse
                params = {
                    "to": ",".join(to_list),
                    "su": subject,
                    "body": body
                }
                if cc_list:
                    params["cc"] = ",".join(cc_list)
                if bcc_list:
                    params["bcc"] = ",".join(bcc_list)
                
                compose_url = f"{urls['compose']}&{urllib.parse.urlencode(params)}"
                
            elif email_provider == EmailProvider.OUTLOOK:
                import urllib.parse
                params = {
                    "to": ",".join(to_list),
                    "subject": subject,
                    "body": body
                }
                compose_url = f"{urls['compose']}?{urllib.parse.urlencode(params)}"
                
            else:
                compose_url = urls["compose"]
            
            # Open in browser if requested
            if open_in_browser:
                browser = self._get_browser()
                result = await browser.execute("open_url", url=compose_url)
                
                if not result.success:
                    return ToolResult(
                        success=False,
                        error=f"Failed to open compose window: {result.error}"
                    )
            
            # Create draft record
            draft = EmailDraft(
                to=to_list,
                subject=subject,
                body=body,
                cc=cc_list if cc_list else None,
                bcc=bcc_list if bcc_list else None
            )
            
            return ToolResult(
                success=True,
                output=f"Email compose window opened in {email_provider.value}. Please review and click Send.",
                metadata={
                    "draft": {
                        "to": draft.to,
                        "subject": draft.subject,
                        "body_preview": draft.body[:100] + "..." if len(draft.body) > 100 else draft.body
                    },
                    "provider": email_provider.value,
                    "url": compose_url if open_in_browser else None
                }
            )
            
        except Exception as e:
            logger.error(f"Compose error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def compose_draft(
        self,
        to: str | list[str],
        subject: str,
        body: str,
        cc: Optional[str | list[str]] = None,
        bcc: Optional[str | list[str]] = None
    ) -> ToolResult:
        """
        Create an email draft without opening the browser.
        Returns the draft for review.
        
        Args:
            to: Recipient email(s)
            subject: Email subject
            body: Email body
            cc: CC recipient(s)
            bcc: BCC recipient(s)
            
        Returns:
            ToolResult with draft details
        """
        try:
            to_list = [to] if isinstance(to, str) else to
            cc_list = [cc] if isinstance(cc, str) else (cc or [])
            bcc_list = [bcc] if isinstance(bcc, str) else (bcc or [])
            
            draft = EmailDraft(
                to=to_list,
                subject=subject,
                body=body,
                cc=cc_list if cc_list else None,
                bcc=bcc_list if bcc_list else None
            )
            
            # Format draft for display
            draft_text = f"""
To: {', '.join(draft.to)}
{f"CC: {', '.join(draft.cc)}" if draft.cc else ""}
{f"BCC: {', '.join(draft.bcc)}" if draft.bcc else ""}
Subject: {draft.subject}

{draft.body}
"""
            
            return ToolResult(
                success=True,
                output=draft_text.strip(),
                metadata={
                    "draft": {
                        "to": draft.to,
                        "cc": draft.cc,
                        "bcc": draft.bcc,
                        "subject": draft.subject,
                        "body": draft.body
                    },
                    "status": "draft_created",
                    "action_required": "Review and approve to send"
                }
            )
            
        except Exception as e:
            logger.error(f"Draft error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def send_email(
        self,
        to: str | list[str],
        subject: str,
        body: str,
        cc: Optional[str | list[str]] = None,
        bcc: Optional[str | list[str]] = None,
        provider: Optional[str] = None
    ) -> ToolResult:
        """
        Compose and prepare to send an email.
        NOTE: Actual sending still requires user action in the browser.
        
        This method opens the compose window and provides instructions.
        For full automation, browser automation would need to click Send.
        
        Args:
            to: Recipient email(s)
            subject: Email subject
            body: Email body
            cc: CC recipient(s)
            bcc: BCC recipient(s)
            provider: Email provider
            
        Returns:
            ToolResult
        """
        # First compose the email
        result = await self.compose_email(
            to=to,
            subject=subject,
            body=body,
            cc=cc,
            bcc=bcc,
            provider=provider,
            open_in_browser=True
        )
        
        if not result.success:
            return result
        
        # Return with send instructions
        return ToolResult(
            success=True,
            output=f"Email composed and ready to send. Please review the email in your browser and click 'Send' to complete.",
            metadata={
                **result.metadata,
                "status": "awaiting_user_send",
                "action_required": "Click Send in browser to complete"
            }
        )
    
    async def open_inbox(
        self,
        provider: Optional[str] = None
    ) -> ToolResult:
        """
        Open the email inbox.
        
        Args:
            provider: Email provider
            
        Returns:
            ToolResult
        """
        try:
            email_provider = EmailProvider(provider) if provider else self.default_provider
            urls = self._get_provider_urls(email_provider)
            
            browser = self._get_browser()
            result = await browser.execute("open_url", url=urls["inbox"])
            
            if result.success:
                return ToolResult(
                    success=True,
                    output=f"Opened {email_provider.value} inbox"
                )
            else:
                return result
                
        except Exception as e:
            logger.error(f"Open inbox error: {e}")
            return ToolResult(success=False, error=str(e))
    
    async def search_emails(
        self,
        query: str,
        provider: Optional[str] = None
    ) -> ToolResult:
        """
        Search emails.
        
        Args:
            query: Search query
            provider: Email provider
            
        Returns:
            ToolResult
        """
        try:
            import urllib.parse
            
            email_provider = EmailProvider(provider) if provider else self.default_provider
            urls = self._get_provider_urls(email_provider)
            
            search_url = urls["search"].format(query=urllib.parse.quote(query))
            
            browser = self._get_browser()
            result = await browser.execute("open_url", url=search_url)
            
            if result.success:
                return ToolResult(
                    success=True,
                    output=f"Searching for: {query} in {email_provider.value}"
                )
            else:
                return result
                
        except Exception as e:
            logger.error(f"Search error: {e}")
            return ToolResult(success=False, error=str(e))
