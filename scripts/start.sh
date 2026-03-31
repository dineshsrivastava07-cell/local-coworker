#!/bin/bash
# Local Coworker - Start Script
# ==============================
# Starts the Local Coworker system

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
VENV_DIR="${PROJECT_DIR}/venv"

# Parse arguments
MODE="server"
PORT=8765
DEBUG=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --cli)
            MODE="cli"
            shift
            ;;
        --port)
            PORT="$2"
            shift 2
            ;;
        --debug)
            DEBUG=true
            shift
            ;;
        --help)
            echo "Usage: start.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --cli      Start in CLI mode (default: server mode)"
            echo "  --port N   Set server port (default: 8765)"
            echo "  --debug    Enable debug logging"
            echo "  --help     Show this help message"
            exit 0
            ;;
        *)
            echo -e "${RED}[ERROR]${NC} Unknown option: $1"
            exit 1
            ;;
    esac
done

# Print banner
echo -e "${BLUE}"
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║                LOCAL COWORKER v1.0                        ║"
echo "║              Trusted Desktop AI Agent                     ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo -e "${NC}"

# Check virtual environment
if [ ! -d "$VENV_DIR" ]; then
    echo -e "${RED}[ERROR]${NC} Virtual environment not found."
    echo -e "${YELLOW}[INFO]${NC} Run ./scripts/install.sh first"
    exit 1
fi

# Activate virtual environment
echo -e "${BLUE}[INFO]${NC} Activating virtual environment..."
source "${VENV_DIR}/bin/activate"

# Check Ollama
echo -e "${BLUE}[INFO]${NC} Checking Ollama..."
if ! curl -s http://localhost:11434/api/version &> /dev/null; then
    echo -e "${YELLOW}[WARN]${NC} Ollama is not running!"
    echo -e "${YELLOW}[INFO]${NC} Starting Ollama..."
    
    if command -v ollama &> /dev/null; then
        ollama serve &
        sleep 3
        if curl -s http://localhost:11434/api/version &> /dev/null; then
            echo -e "${GREEN}[OK]${NC} Ollama started"
        else
            echo -e "${RED}[ERROR]${NC} Failed to start Ollama"
            exit 1
        fi
    else
        echo -e "${RED}[ERROR]${NC} Ollama is not installed"
        echo -e "${YELLOW}[INFO]${NC} Install from: https://ollama.ai"
        exit 1
    fi
else
    echo -e "${GREEN}[OK]${NC} Ollama is running"
fi

# Pre-warm the model (optional background task)
echo -e "${BLUE}[INFO]${NC} Pre-warming LLM model..."
curl -s -X POST http://localhost:11434/api/generate \
    -d '{"model": "qwen2.5-coder:7b", "prompt": "", "keep_alive": "5m"}' \
    > /dev/null 2>&1 &

# Set environment variables
export LOCAL_COWORKER_DEBUG=$DEBUG
export LOCAL_COWORKER_PORT=$PORT

# Change to project directory
cd "$PROJECT_DIR"

# Start based on mode
if [ "$MODE" = "cli" ]; then
    echo -e "${GREEN}[START]${NC} Starting CLI mode..."
    echo ""
    python main.py --cli
else
    echo -e "${GREEN}[START]${NC} Starting server on port ${PORT}..."
    echo -e "${BLUE}[INFO]${NC} API endpoint: http://127.0.0.1:${PORT}"
    echo -e "${BLUE}[INFO]${NC} Health check: http://127.0.0.1:${PORT}/health"
    echo -e "${BLUE}[INFO]${NC} WebSocket: ws://127.0.0.1:${PORT}/ws/{session_id}"
    echo ""
    echo -e "${YELLOW}[INFO]${NC} Press Ctrl+C to stop"
    echo ""
    
    if [ "$DEBUG" = true ]; then
        python main.py --debug
    else
        python main.py
    fi
fi
