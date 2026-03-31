#!/usr/bin/env python3
"""
Local Coworker - Main Entry Point
==================================
Trusted Desktop AI Agent for single-user environments.

Usage:
    python main.py           # Start server mode
    python main.py --cli     # Start CLI mode
    python main.py --debug   # Enable debug logging
"""

import asyncio
import argparse
import logging
import signal
import sys
from pathlib import Path

# Ensure project root is in path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.config import Settings, load_settings
from core.exceptions import ConfigurationError


def setup_logging(debug: bool = False):
    """Configure logging for the application."""
    settings = load_settings()
    
    level = logging.DEBUG if debug else getattr(logging, settings.log_level, logging.INFO)
    
    # Create logs directory
    log_file = Path(settings.data_dir).expanduser() / "logs" / "coworker.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Configure root logger
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, mode="a"),
        ]
    )
    
    # Reduce noise from external libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    
    return logging.getLogger("local-coworker")


async def start_server(port: int = 8765, debug: bool = False):
    """Start the FastAPI server."""
    import uvicorn
    from layers.interface.server import app, lifespan
    
    logger = logging.getLogger("local-coworker.server")
    logger.info(f"Starting Local Coworker server on port {port}")
    
    config = uvicorn.Config(
        app=app,
        host="127.0.0.1",
        port=port,
        log_level="debug" if debug else "info",
        reload=debug,
        lifespan="on",
    )
    
    server = uvicorn.Server(config)
    await server.serve()


async def start_cli():
    """Start the CLI interface."""
    from layers.interface.cli import CoworkerCLI
    
    logger = logging.getLogger("local-coworker.cli")
    logger.info("Starting Local Coworker CLI")
    
    cli = CoworkerCLI()
    await cli.run()


def handle_shutdown(signum, frame):
    """Handle shutdown signals gracefully."""
    logger = logging.getLogger("local-coworker")
    logger.info(f"Received signal {signum}, shutting down...")
    sys.exit(0)


def verify_dependencies():
    """Verify all required dependencies are available."""
    required = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("httpx", "HTTPX"),
        ("chromadb", "ChromaDB"),
        ("langgraph", "LangGraph"),
        ("rich", "Rich"),
        ("yaml", "PyYAML"),
    ]
    
    missing = []
    for module, name in required:
        try:
            __import__(module)
        except ImportError:
            missing.append(name)
    
    if missing:
        print(f"Missing dependencies: {', '.join(missing)}")
        print("Run: pip install -r requirements.txt")
        sys.exit(1)


def verify_ollama():
    """Verify Ollama is running."""
    try:
        import httpx
        response = httpx.get("http://localhost:11434/api/version", timeout=5)
        if response.status_code != 200:
            print("Warning: Ollama returned an error")
            return False
        return True
    except Exception:
        print("Warning: Ollama is not running (start with: ollama serve)")
        return False


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Local Coworker - Trusted Desktop AI Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py              Start the server
  python main.py --cli        Start interactive CLI
  python main.py --port 8080  Use custom port
  python main.py --debug      Enable debug mode
        """
    )
    
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Start in CLI mode instead of server"
    )
    
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Server port (default: 8765)"
    )
    
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging"
    )
    
    parser.add_argument(
        "--version",
        action="version",
        version="Local Coworker v1.0.0"
    )
    
    args = parser.parse_args()
    
    # Verify dependencies
    verify_dependencies()
    
    # Setup logging
    logger = setup_logging(debug=args.debug)
    
    # Verify Ollama
    if not verify_ollama():
        logger.warning("Continuing without Ollama verification...")
    
    # Register signal handlers
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)
    
    # Print banner
    print("""
╔═══════════════════════════════════════════════════════════╗
║                 LOCAL COWORKER v1.0.0                     ║
║            Trusted Desktop AI Agent                       ║
╚═══════════════════════════════════════════════════════════╝
    """)
    
    try:
        if args.cli:
            logger.info("Starting CLI mode")
            asyncio.run(start_cli())
        else:
            logger.info(f"Starting server mode on port {args.port}")
            asyncio.run(start_server(port=args.port, debug=args.debug))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
