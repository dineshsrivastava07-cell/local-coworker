"""
Interface Layer - Command Line Interface
Interactive CLI for the Local Coworker system.
"""
import asyncio
import sys
import logging
from typing import Optional
from datetime import datetime
import uuid

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt, Confirm
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.live import Live
from rich.text import Text

from core.config import Settings
from core.models import ApprovalStatus
from layers.brain.graph import create_coworker_graph, CoworkerGraph
from layers.brain.state import WorkflowPhase

logger = logging.getLogger(__name__)

console = Console()


class CoworkerCLI:
    """
    Interactive command-line interface for Local Coworker.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize the CLI.
        
        Args:
            settings: Optional settings (uses defaults if not provided)
        """
        self.settings = settings or Settings()
        self.graph: Optional[CoworkerGraph] = None
        self.session_id: str = str(uuid.uuid4())
        self.thread_id: Optional[str] = None
        self.running: bool = False
        
    async def initialize(self):
        """Initialize the coworker graph."""
        with console.status("[bold green]Initializing Local Coworker..."):
            try:
                self.graph = create_coworker_graph(
                    settings=self.settings,
                    approval_callback=self._approval_callback
                )
                console.print("[green]✓[/green] Local Coworker initialized")
            except Exception as e:
                console.print(f"[red]✗[/red] Initialization failed: {e}")
                raise
    
    async def _approval_callback(self, approval_request: dict):
        """Handle approval requests from the workflow."""
        # This is called when an action needs approval
        # In CLI mode, we'll handle it synchronously in the main loop
        pass
    
    def _print_welcome(self):
        """Print welcome message."""
        welcome = """
# Local Coworker

Your trusted desktop AI assistant.

**Commands:**
- Type your request or question
- `/quit` or `/exit` - Exit the CLI
- `/new` - Start a new conversation
- `/status` - Show system status
- `/help` - Show this help message

**Safety:**
- Critical actions require your approval
- Type `yes` or `no` when prompted
"""
        console.print(Panel(Markdown(welcome), title="Welcome", border_style="blue"))
    
    def _print_response(self, response: str, phase: WorkflowPhase):
        """Print the assistant's response."""
        status_color = {
            WorkflowPhase.COMPLETED: "green",
            WorkflowPhase.FAILED: "red",
        }.get(phase, "yellow")
        
        console.print()
        console.print(Panel(
            Markdown(response),
            title=f"[{status_color}]Assistant[/{status_color}]",
            border_style=status_color
        ))
    
    def _print_approval_request(self, approval: dict) -> bool:
        """
        Print approval request and get user decision.
        
        Returns:
            True if approved, False otherwise
        """
        console.print()
        
        table = Table(title="[yellow]Approval Required[/yellow]")
        table.add_column("Field", style="cyan")
        table.add_column("Value", style="white")
        
        table.add_row("Action", approval.get("action_description", "Unknown"))
        table.add_row("Category", approval.get("category", "Unknown"))
        
        details = approval.get("action_details", {})
        for key, value in details.items():
            table.add_row(f"  {key}", str(value)[:100])
        
        console.print(table)
        console.print()
        
        return Confirm.ask("[yellow]Approve this action?[/yellow]", default=False)
    
    def _print_status(self):
        """Print system status."""
        table = Table(title="System Status")
        table.add_column("Component", style="cyan")
        table.add_column("Status", style="white")
        
        table.add_row("Session ID", self.session_id[:8] + "...")
        table.add_row("Thread ID", (self.thread_id or "None")[:8] + "..." if self.thread_id else "None")
        
        if self.graph:
            table.add_row("Graph", "[green]Initialized[/green]")
            table.add_row("LLM", "[green]Connected[/green]" if self.graph.llm else "[red]Not Connected[/red]")
            table.add_row("Memory", "[green]Active[/green]" if self.graph.memory else "[red]Not Active[/red]")
        else:
            table.add_row("Graph", "[red]Not Initialized[/red]")
        
        console.print(table)
    
    async def _process_input(self, user_input: str) -> bool:
        """
        Process user input.
        
        Returns:
            False if should exit, True otherwise
        """
        # Handle commands
        if user_input.lower() in ["/quit", "/exit"]:
            return False
        
        if user_input.lower() == "/new":
            self.session_id = str(uuid.uuid4())
            self.thread_id = str(uuid.uuid4())
            console.print("[green]Started new conversation[/green]")
            return True
        
        if user_input.lower() == "/status":
            self._print_status()
            return True
        
        if user_input.lower() == "/help":
            self._print_welcome()
            return True
        
        # Process as chat message
        if not self.graph:
            console.print("[red]System not initialized. Please restart.[/red]")
            return True
        
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
                transient=True
            ) as progress:
                task = progress.add_task("Processing...", total=None)
                
                final_state = None
                pending_approval = None
                
                # Stream the workflow
                async for node_name, state in self.graph.stream(
                    user_input=user_input,
                    session_id=self.session_id,
                    thread_id=self.thread_id
                ):
                    phase = state.get("phase", WorkflowPhase.ROUTING)
                    progress.update(task, description=f"[cyan]{node_name}[/cyan]: {phase.value}")
                    
                    # Check for approval request
                    if phase == WorkflowPhase.APPROVING and state.get("pending_approval"):
                        pending_approval = state.get("pending_approval")
                        # Break out to handle approval
                        break
                    
                    final_state = state
            
            # Handle approval if needed
            if pending_approval:
                approved = self._print_approval_request(pending_approval.__dict__ if hasattr(pending_approval, '__dict__') else pending_approval)
                
                self.graph.submit_approval(
                    approval_id=pending_approval.id if hasattr(pending_approval, 'id') else pending_approval.get("id"),
                    approved=approved,
                    reason="User decision via CLI"
                )
                
                # Continue workflow after approval
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    console=console,
                    transient=True
                ) as progress:
                    task = progress.add_task("Continuing...", total=None)
                    
                    # We need to run the workflow again - it should pick up from approval
                    async for node_name, state in self.graph.stream(
                        user_input="",  # Empty input to continue
                        session_id=self.session_id,
                        thread_id=self.thread_id
                    ):
                        phase = state.get("phase", WorkflowPhase.ROUTING)
                        progress.update(task, description=f"[cyan]{node_name}[/cyan]: {phase.value}")
                        final_state = state
            
            # Print response
            if final_state:
                response = final_state.get("final_response", "No response generated.")
                phase = final_state.get("phase", WorkflowPhase.COMPLETED)
                
                self._print_response(response, phase)
                
                # Show any errors
                if final_state.get("error_message"):
                    console.print(f"[red]Error: {final_state['error_message']}[/red]")
                
                # Show tool results summary
                tool_results = final_state.get("tool_results", [])
                if tool_results:
                    console.print()
                    console.print("[dim]Tool executions:[/dim]")
                    for result in tool_results:
                        status = "[green]✓[/green]" if result.success else "[red]✗[/red]"
                        console.print(f"  {status} {result.tool_name}.{result.action}")
        
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
            logger.exception("CLI processing error")
        
        return True
    
    async def run(self):
        """Run the interactive CLI loop."""
        self.running = True
        
        # Initialize
        await self.initialize()
        
        # Print welcome
        self._print_welcome()
        
        # Main loop
        while self.running:
            try:
                console.print()
                user_input = Prompt.ask("[bold blue]You[/bold blue]")
                
                if not user_input.strip():
                    continue
                
                should_continue = await self._process_input(user_input.strip())
                
                if not should_continue:
                    break
                    
            except KeyboardInterrupt:
                console.print("\n[yellow]Interrupted. Type /quit to exit.[/yellow]")
            except EOFError:
                break
        
        console.print("[green]Goodbye![/green]")


def run_cli():
    """Entry point for CLI."""
    # Configure logging
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    cli = CoworkerCLI()
    
    try:
        asyncio.run(cli.run())
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted[/yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"[red]Fatal error: {e}[/red]")
        logger.exception("CLI fatal error")
        sys.exit(1)


if __name__ == "__main__":
    run_cli()
