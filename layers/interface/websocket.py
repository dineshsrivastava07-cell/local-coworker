"""
Interface Layer - WebSocket Connection Manager
Manages WebSocket connections for real-time communication.
"""
import logging
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime
import asyncio

from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass
class Connection:
    """Represents a single WebSocket connection."""
    websocket: WebSocket
    session_id: str
    connected_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_activity: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class ConnectionManager:
    """
    Manages WebSocket connections for the Local Coworker system.
    Supports:
    - Multiple concurrent connections
    - Session-based routing
    - Broadcast messaging
    - Connection health monitoring
    """
    
    def __init__(self):
        # Map of session_id -> Connection
        self.connections: dict[str, Connection] = {}
        # Lock for thread-safe operations
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket, session_id: str):
        """
        Accept and register a new WebSocket connection.
        
        Args:
            websocket: The WebSocket instance
            session_id: Session identifier for this connection
        """
        await websocket.accept()
        
        async with self._lock:
            # Close existing connection for this session if any
            if session_id in self.connections:
                try:
                    await self.connections[session_id].websocket.close()
                except Exception:
                    pass
            
            self.connections[session_id] = Connection(
                websocket=websocket,
                session_id=session_id
            )
        
        logger.info(f"WebSocket connected: {session_id}")
        
        # Send connection confirmation
        await websocket.send_json({
            "type": "connected",
            "session_id": session_id,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    def disconnect(self, session_id: str):
        """
        Remove a connection from the manager.
        
        Args:
            session_id: Session identifier to disconnect
        """
        if session_id in self.connections:
            del self.connections[session_id]
            logger.info(f"WebSocket disconnected: {session_id}")
    
    async def send_to_session(self, session_id: str, message: dict) -> bool:
        """
        Send a message to a specific session.
        
        Args:
            session_id: Target session
            message: Message to send
            
        Returns:
            True if message was sent, False if session not found
        """
        connection = self.connections.get(session_id)
        
        if not connection:
            logger.warning(f"No connection found for session: {session_id}")
            return False
        
        try:
            await connection.websocket.send_json(message)
            connection.last_activity = datetime.utcnow().isoformat()
            return True
        except Exception as e:
            logger.error(f"Failed to send to {session_id}: {e}")
            self.disconnect(session_id)
            return False
    
    async def broadcast(self, message: dict, exclude: Optional[list[str]] = None):
        """
        Broadcast a message to all connected clients.
        
        Args:
            message: Message to broadcast
            exclude: Optional list of session_ids to exclude
        """
        exclude = exclude or []
        
        disconnected = []
        
        for session_id, connection in self.connections.items():
            if session_id in exclude:
                continue
            
            try:
                await connection.websocket.send_json(message)
                connection.last_activity = datetime.utcnow().isoformat()
            except Exception as e:
                logger.error(f"Broadcast failed for {session_id}: {e}")
                disconnected.append(session_id)
        
        # Clean up disconnected
        for session_id in disconnected:
            self.disconnect(session_id)
    
    async def send_approval_request(
        self,
        session_id: str,
        approval_id: str,
        action_description: str,
        action_details: dict,
        category: str
    ):
        """
        Send an approval request notification to a session.
        
        Args:
            session_id: Target session
            approval_id: Unique approval request ID
            action_description: Description of the action
            action_details: Details of the action
            category: Action category (safe/moderate/critical)
        """
        message = {
            "type": "approval_request",
            "approval_id": approval_id,
            "action_description": action_description,
            "action_details": action_details,
            "category": category,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.send_to_session(session_id, message)
    
    async def send_status_update(
        self,
        session_id: str,
        phase: str,
        current_step: Optional[int] = None,
        total_steps: Optional[int] = None,
        message: Optional[str] = None
    ):
        """
        Send a status update to a session.
        
        Args:
            session_id: Target session
            phase: Current workflow phase
            current_step: Current step number
            total_steps: Total number of steps
            message: Optional status message
        """
        update = {
            "type": "status_update",
            "phase": phase,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        if current_step is not None:
            update["current_step"] = current_step
        if total_steps is not None:
            update["total_steps"] = total_steps
        if message:
            update["message"] = message
        
        await self.send_to_session(session_id, update)
    
    async def send_error(self, session_id: str, error: str, details: Optional[dict] = None):
        """
        Send an error notification to a session.
        
        Args:
            session_id: Target session
            error: Error message
            details: Optional error details
        """
        message = {
            "type": "error",
            "error": error,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        if details:
            message["details"] = details
        
        await self.send_to_session(session_id, message)
    
    def get_active_sessions(self) -> list[str]:
        """Get list of active session IDs."""
        return list(self.connections.keys())
    
    def get_connection_count(self) -> int:
        """Get number of active connections."""
        return len(self.connections)
    
    def is_connected(self, session_id: str) -> bool:
        """Check if a session is connected."""
        return session_id in self.connections
    
    async def close_all(self):
        """Close all connections."""
        for session_id, connection in list(self.connections.items()):
            try:
                await connection.websocket.close()
            except Exception:
                pass
            self.disconnect(session_id)
        
        logger.info("All WebSocket connections closed")


class StreamBuffer:
    """
    Buffer for accumulating streaming content.
    Useful for combining LLM tokens into coherent chunks.
    """
    
    def __init__(self, flush_threshold: int = 50):
        """
        Initialize stream buffer.
        
        Args:
            flush_threshold: Number of characters before auto-flush
        """
        self.buffer: str = ""
        self.flush_threshold = flush_threshold
        self._lock = asyncio.Lock()
    
    async def append(self, content: str) -> Optional[str]:
        """
        Append content to buffer.
        
        Args:
            content: Content to append
            
        Returns:
            Flushed content if threshold reached, None otherwise
        """
        async with self._lock:
            self.buffer += content
            
            if len(self.buffer) >= self.flush_threshold:
                return await self.flush()
            
            return None
    
    async def flush(self) -> str:
        """
        Flush and return buffer contents.
        
        Returns:
            Buffer contents
        """
        async with self._lock:
            content = self.buffer
            self.buffer = ""
            return content
    
    def is_empty(self) -> bool:
        """Check if buffer is empty."""
        return len(self.buffer) == 0
