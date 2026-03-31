"""
Local Cowork - Server with Auto-Start/Stop
Automatically shuts down when no browser connections for 60 seconds.
"""
import logging
import asyncio
import json
import uuid
import os
import re
import subprocess
import signal
from typing import Optional, Dict, Any, List
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from enum import Enum

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import sys
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.config import load_settings

logger = logging.getLogger(__name__)

# =============================================================================
# AUTO-SHUTDOWN CONFIGURATION
# =============================================================================
IDLE_SHUTDOWN_SECONDS = 60  # Shutdown after 60s with no connections
shutdown_task = None
last_activity = None

class TaskStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class PlanStep(BaseModel):
    index: int
    title: str
    description: str
    tool: Optional[str] = None
    action: Optional[str] = None
    params: Optional[Dict[str, Any]] = None

class ExecutionPlan(BaseModel):
    task_id: str
    description: str
    steps: List[PlanStep]

class TaskState(BaseModel):
    task_id: str
    description: str
    status: TaskStatus = TaskStatus.PENDING
    plan: Optional[ExecutionPlan] = None
    current_step: int = 0
    progress: List[Dict[str, Any]] = []
    folders: List[str] = []
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    result: Optional[str] = None
    output_files: List[str] = []

class AppState:
    def __init__(self):
        self.settings = None
        self.active_connections: Dict[str, WebSocket] = {}
        self.active_tasks: Dict[str, TaskState] = {}
        self._paused_tasks: set = set()
        self._cancelled_tasks: set = set()

app_state = AppState()

# =============================================================================
# AUTO-SHUTDOWN LOGIC
# =============================================================================
async def idle_shutdown_monitor():
    """Monitor for idle connections and shutdown when none active"""
    global last_activity
    while True:
        await asyncio.sleep(10)  # Check every 10 seconds
        
        if len(app_state.active_connections) == 0:
            if last_activity is None:
                last_activity = datetime.utcnow()
            
            idle_seconds = (datetime.utcnow() - last_activity).total_seconds()
            logger.info(f"No connections. Idle: {idle_seconds:.0f}s / {IDLE_SHUTDOWN_SECONDS}s")
            
            if idle_seconds >= IDLE_SHUTDOWN_SECONDS:
                logger.info("=" * 50)
                logger.info("AUTO-SHUTDOWN: No active connections")
                logger.info("=" * 50)
                os.kill(os.getpid(), signal.SIGTERM)
                break
        else:
            last_activity = None  # Reset when connections exist

class ConnectionManager:
    async def connect(self, websocket: WebSocket, session_id: str):
        global last_activity
        await websocket.accept()
        app_state.active_connections[session_id] = websocket
        last_activity = None  # Reset idle timer
        logger.info(f"✓ Connected: {session_id} (Total: {len(app_state.active_connections)})")
    
    def disconnect(self, session_id: str):
        global last_activity
        if session_id in app_state.active_connections:
            del app_state.active_connections[session_id]
        logger.info(f"✗ Disconnected: {session_id} (Remaining: {len(app_state.active_connections)})")
        if len(app_state.active_connections) == 0:
            last_activity = datetime.utcnow()
    
    async def send(self, session_id: str, message: dict):
        ws = app_state.active_connections.get(session_id)
        if ws:
            try:
                await ws.send_json(message)
            except:
                self.disconnect(session_id)

manager = ConnectionManager()

# =============================================================================
# REAL TOOLS
# =============================================================================
class RealTools:
    @staticmethod
    async def list_directory(path: str) -> Dict[str, Any]:
        try:
            expanded = os.path.expanduser(path)
            if not os.path.exists(expanded):
                return {"success": False, "output": f"Path not found: {path}"}
            files = []
            for item in os.listdir(expanded):
                item_path = os.path.join(expanded, item)
                stat = os.stat(item_path)
                files.append({"name": item, "type": "dir" if os.path.isdir(item_path) else "file", "size": stat.st_size})
            output = f"Found {len(files)} items in {path}:\n"
            for f in files[:20]:
                output += f"  {'📁' if f['type'] == 'dir' else '📄'} {f['name']}\n"
            return {"success": True, "output": output, "files": files}
        except Exception as e:
            return {"success": False, "output": str(e)}
    
    @staticmethod
    async def create_xlsx(filename: str) -> Dict[str, Any]:
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
            wb = openpyxl.Workbook()
            ws = wb.active
            header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            header_font = Font(bold=True, color="FFFFFF")
            thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
            
            if "invoice" in filename.lower() or "stationary" in filename.lower():
                headers = ["Item", "Description", "Qty", "Unit Price", "Total"]
                rows = [["Pen", "Blue ballpoint", 100, 5, 500], ["Pencil", "HB", 200, 3, 600], ["Notebook", "A4", 50, 25, 1250], ["Eraser", "White", 100, 2, 200]]
            elif "book" in filename.lower():
                headers = ["Title", "Author", "ISBN", "Price", "Qty", "Total"]
                rows = [["Python Programming", "John Smith", "978-0-13-110362-7", 450, 5, 2250], ["Data Science", "Jane Doe", "978-0-59-651798-4", 550, 3, 1650]]
            else:
                headers = ["A", "B", "C"]
                rows = [["Data 1", "Data 2", "Data 3"]]
            
            for col, h in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=h)
                cell.font, cell.fill, cell.border = header_font, header_fill, thin_border
            for r_idx, row in enumerate(rows, 2):
                for c_idx, val in enumerate(row, 1):
                    ws.cell(row=r_idx, column=c_idx, value=val).border = thin_border
            
            output_dir = os.path.expanduser("~/Documents/LocalCowork")
            os.makedirs(output_dir, exist_ok=True)
            filepath = os.path.join(output_dir, filename if filename.endswith('.xlsx') else filename + '.xlsx')
            wb.save(filepath)
            return {"success": True, "output": f"✅ Created: {filepath}", "filepath": filepath}
        except Exception as e:
            return {"success": False, "output": str(e)}
    
    @staticmethod
    async def create_docx(filename: str, title: str = None) -> Dict[str, Any]:
        try:
            from docx import Document
            doc = Document()
            doc.add_heading(title or "Document", 0)
            doc.add_paragraph(f"Created by Local Cowork on {datetime.now().strftime('%Y-%m-%d %H:%M')}")
            output_dir = os.path.expanduser("~/Documents/LocalCowork")
            os.makedirs(output_dir, exist_ok=True)
            filepath = os.path.join(output_dir, filename if filename.endswith('.docx') else filename + '.docx')
            doc.save(filepath)
            return {"success": True, "output": f"✅ Created: {filepath}", "filepath": filepath}
        except Exception as e:
            return {"success": False, "output": str(e)}
    
    @staticmethod
    async def web_search(query: str) -> Dict[str, Any]:
        try:
            from duckduckgo_search import DDGS
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=5))
            output = f"Results for '{query}':\n\n" + "\n".join(f"{i}. {r['title']}\n   {r['href']}" for i, r in enumerate(results, 1))
            return {"success": True, "output": output}
        except Exception as e:
            return {"success": False, "output": str(e)}
    
    @staticmethod
    async def open_url(url: str) -> Dict[str, Any]:
        try:
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            subprocess.run(["open", url], check=True)
            return {"success": True, "output": f"✅ Opened: {url}"}
        except Exception as e:
            return {"success": False, "output": str(e)}
    
    @staticmethod
    async def open_file(filepath: str) -> Dict[str, Any]:
        try:
            subprocess.run(["open", os.path.expanduser(filepath)], check=True)
            return {"success": True, "output": f"✅ Opened: {filepath}"}
        except Exception as e:
            return {"success": False, "output": str(e)}
    
    @staticmethod
    async def open_app(app_name: str) -> Dict[str, Any]:
        try:
            subprocess.run(["open", "-a", app_name], check=True)
            return {"success": True, "output": f"✅ Opened: {app_name}"}
        except Exception as e:
            return {"success": False, "output": str(e)}

def generate_plan(description: str, folders: List[str]) -> List[PlanStep]:
    desc_lower = description.lower()
    target_folder = folders[0] if folders else "~/Downloads"
    
    # Browser/URL
    if any(w in desc_lower for w in ["open", "browse", "go to", "visit"]):
        url_match = re.search(r'([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})', description)
        if url_match:
            return [PlanStep(index=0, title="Open browser", description=f"Opening {url_match.group(0)}", tool="browser", action="open_url", params={"url": url_match.group(0)})]
        for app in ["finder", "terminal", "safari", "chrome", "vscode", "slack", "mail"]:
            if app in desc_lower:
                return [PlanStep(index=0, title="Open app", description=f"Opening {app}", tool="system", action="open_app", params={"app": app})]
    
    # Excel
    if any(w in desc_lower for w in ["excel", "xlsx", "spreadsheet", "invoice", "stationary", "book purchase"]):
        filename = "stationary_invoice" if "stationary" in desc_lower else "book_purchase" if "book" in desc_lower else "spreadsheet"
        return [
            PlanStep(index=0, title="Prepare data", description="Generate data", tool=None, action=None),
            PlanStep(index=1, title="Create Excel", description=f"Create {filename}.xlsx", tool="excel", action="create", params={"filename": filename}),
            PlanStep(index=2, title="Open file", description="Open file", tool="system", action="open_file", params={"filepath": f"~/Documents/LocalCowork/{filename}.xlsx"}),
        ]
    
    # Word
    if any(w in desc_lower for w in ["word", "docx", "document", "report"]):
        return [
            PlanStep(index=0, title="Create document", description="Create Word doc", tool="docx", action="create", params={"filename": "document"}),
            PlanStep(index=1, title="Open file", description="Open doc", tool="system", action="open_file", params={"filepath": "~/Documents/LocalCowork/document.docx"}),
        ]
    
    # Search
    if any(w in desc_lower for w in ["search", "find", "research"]):
        return [PlanStep(index=0, title="Web search", description=f"Search: {description}", tool="search", action="web", params={"query": description})]
    
    # Files
    if any(w in desc_lower for w in ["list", "show", "folder", "organize"]):
        return [PlanStep(index=0, title="List files", description=f"List {target_folder}", tool="filesystem", action="list", params={"path": target_folder})]
    
    return [PlanStep(index=0, title="Execute", description=description[:50], tool=None, action=None)]

async def execute_tool(tool: str, action: str, params: dict, task_desc: str = "") -> Dict[str, Any]:
    if tool == "filesystem":
        return await RealTools.list_directory(params.get("path", "~/"))
    elif tool == "excel":
        return await RealTools.create_xlsx(params.get("filename", "output"))
    elif tool == "docx":
        return await RealTools.create_docx(params.get("filename", "doc"), title=task_desc)
    elif tool == "search":
        return await RealTools.web_search(params.get("query", task_desc))
    elif tool == "browser":
        return await RealTools.open_url(params.get("url", ""))
    elif tool == "system":
        if action == "open_file":
            return await RealTools.open_file(params.get("filepath", ""))
        elif action == "open_app":
            return await RealTools.open_app(params.get("app", ""))
    await asyncio.sleep(1)
    return {"success": True, "output": f"Executed {tool}.{action}"}

async def execute_step(task: TaskState, step: PlanStep, session_id: str) -> Dict[str, Any]:
    if task.task_id in app_state._cancelled_tasks:
        raise asyncio.CancelledError()
    await manager.send(session_id, {"type": "step_started", "step_index": step.index, "step": step.model_dump()})
    
    if step.tool and step.action:
        await manager.send(session_id, {"type": "tool_call", "tool": step.tool, "action": step.action, "params": step.params})
        result = await execute_tool(step.tool, step.action, step.params or {}, task.description)
        await manager.send(session_id, {"type": "tool_result", "tool": step.tool, "success": result["success"], "output": result["output"]})
        if result.get("filepath"):
            task.output_files.append(result["filepath"])
    else:
        await manager.send(session_id, {"type": "thinking", "content": f"Processing: {step.description}"})
        await asyncio.sleep(1)
        result = {"success": True, "output": f"Completed: {step.description}"}
        await manager.send(session_id, {"type": "response", "content": result["output"]})
    
    await manager.send(session_id, {"type": "step_completed", "step_index": step.index, "step": step.model_dump(), "result": result.get("output", "")})
    return result

async def run_task(task: TaskState, session_id: str):
    try:
        task.status = TaskStatus.RUNNING
        results = []
        for step in task.plan.steps:
            task.current_step = step.index
            results.append(await execute_step(task, step, session_id))
        task.status = TaskStatus.COMPLETED
        msg = f"✅ Completed: {sum(1 for r in results if r.get('success'))}/{len(results)} steps"
        if task.output_files:
            msg += f"\nFiles: {', '.join(task.output_files)}"
        await manager.send(session_id, {"type": "task_completed", "task_id": task.task_id, "result": msg})
    except asyncio.CancelledError:
        await manager.send(session_id, {"type": "task_cancelled", "task_id": task.task_id})
    except Exception as e:
        await manager.send(session_id, {"type": "task_failed", "task_id": task.task_id, "error": str(e)})

@asynccontextmanager
async def lifespan(app: FastAPI):
    global shutdown_task
    logger.info("=" * 50)
    logger.info("LOCAL COWORK - Starting (auto-shutdown enabled)")
    logger.info(f"Will shutdown after {IDLE_SHUTDOWN_SECONDS}s idle")
    logger.info("=" * 50)
    app_state.settings = load_settings()
    shutdown_task = asyncio.create_task(idle_shutdown_monitor())
    logger.info("Server ready at http://127.0.0.1:8765")
    yield
    if shutdown_task:
        shutdown_task.cancel()
    logger.info("Server stopped")

app = FastAPI(title="Local Cowork", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

UI_DIR = Path(__file__).parent.parent.parent / "ui"
if UI_DIR.exists():
    app.mount("/ui", StaticFiles(directory=str(UI_DIR)), name="ui")

@app.get("/")
async def serve_ui():
    return FileResponse(UI_DIR / "index.html") if (UI_DIR / "index.html").exists() else {"status": "running"}

@app.get("/health")
async def health():
    return {"status": "healthy", "connections": len(app_state.active_connections)}

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await manager.connect(websocket, session_id)
    await websocket.send_json({"type": "status", "connected": True})
    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "")
            
            if msg_type == "task":
                task_id = data.get("task_id", str(uuid.uuid4()))
                description = data.get("description", "")
                folders = data.get("folders", [])
                steps = generate_plan(description, folders)
                plan = ExecutionPlan(task_id=task_id, description=description, steps=steps)
                task = TaskState(task_id=task_id, description=description, folders=folders, status=TaskStatus.PLANNING, plan=plan)
                app_state.active_tasks[task_id] = task
                await manager.send(session_id, {"type": "plan_created", "task_id": task_id, "plan": {"description": description, "steps": [s.model_dump() for s in steps]}})
            
            elif msg_type == "approve_plan":
                task = app_state.active_tasks.get(data.get("task_id"))
                if task:
                    await manager.send(session_id, {"type": "plan_approved", "task_id": task.task_id})
                    asyncio.create_task(run_task(task, session_id))
            
            elif msg_type == "cancel_task":
                app_state._cancelled_tasks.add(data.get("task_id"))
                await manager.send(session_id, {"type": "task_cancelled", "task_id": data.get("task_id")})
            
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        logger.error(f"WS error: {e}")
        manager.disconnect(session_id)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8765)
