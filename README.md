# Local Coworker

**Trusted Desktop AI Agent for Single-User Environments**

Local Coworker is an intelligent desktop operator that runs entirely on your local machine with no cloud dependencies for core operations. It combines local LLM reasoning (via Ollama) with desktop automation to help you with everyday tasks.

## Features

- 🧠 **Local LLM Intelligence** - Powered by Ollama with qwen2.5-coder:7b (no cloud API required)
- 🖥️ **Desktop Automation** - Control your desktop, browser, and applications
- 📁 **File Operations** - Read, write, organize, and search files
- 🌐 **Browser Automation** - Web search, form filling, data extraction via Playwright
- 📧 **Email Composition** - Draft and send emails through browser automation
- 📊 **Document Creation** - Create Excel, Word, PowerPoint, and PDF documents
- 🔒 **Safety Controls** - Approval gates for critical actions, command whitelisting
- 💾 **Memory** - ChromaDB-powered semantic memory across sessions

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     INTERFACE LAYER                         │
│         FastAPI Server + WebSocket + Rich CLI               │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                      BRAIN LAYER                             │
│              LangGraph Workflow Orchestration                │
│     Router → Planner → Executor → Critic → Responder        │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    INTELLIGENCE LAYER                        │
│                 Ollama Local LLM Runtime                     │
│           qwen2.5-coder:7b / nomic-embed-text               │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                     TOOL LAYER                               │
│  FileSystem │ Browser │ Search │ Shell │ Email │ Document   │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                     MEMORY LAYER                             │
│              ChromaDB Vector Storage                         │
│        Tasks │ Documents │ Preferences │ Context            │
└─────────────────────────────────────────────────────────────┘
```

## Requirements

- **OS**: macOS (Apple Silicon recommended) or Linux
- **Python**: 3.10+
- **Ollama**: Latest version
- **RAM**: 16GB recommended (8GB minimum)
- **Disk**: 10GB for models and data

## Quick Start

### 1. Install Ollama

```bash
# macOS
brew install ollama

# Or download from https://ollama.ai
```

### 2. Pull Required Models

```bash
ollama pull qwen2.5-coder:7b
ollama pull nomic-embed-text
```

### 3. Install Local Coworker

```bash
git clone https://github.com/yourusername/local-coworker.git
cd local-coworker
./scripts/install.sh
```

### 4. Start the System

```bash
# Start the server
./scripts/start.sh

# Or start in CLI mode
./scripts/start.sh --cli
```

### 5. Verify Installation

```bash
python scripts/test_setup.py
```

## Usage

### Server Mode (Default)

```bash
./scripts/start.sh
```

Access the API at `http://127.0.0.1:8765`

**Endpoints:**
- `GET /health` - Health check
- `POST /chat` - Send a message
- `POST /chat/stream` - Stream responses
- `WS /ws/{session_id}` - WebSocket connection

### CLI Mode

```bash
./scripts/start.sh --cli
```

Interactive terminal interface with Rich formatting.

### Example Tasks

```
# File operations
"Create a text file called notes.txt with today's date"
"Find all PDF files in my Downloads folder"
"Organize my Documents folder by file type"

# Research
"Search the web for Python async best practices"
"Find the latest news about AI developments"

# Documents
"Create an Excel spreadsheet with a budget template"
"Make a PowerPoint presentation about project status"

# Email (requires browser)
"Draft an email to team@company.com about the meeting"
```

## Configuration

Configuration files are stored in `~/.local-coworker/config/`:

### settings.yaml

```yaml
ollama:
  primary_model: "qwen2.5-coder:7b"
  fallback_model: "llama3.2:3b"
  timeout: 120

safety:
  approval_timeout: 300
  blocked_commands:
    - "rm -rf /"
```

### prompts.yaml

Customize system prompts for different agent roles.

## Safety Model

Local Coworker uses a lightweight safety layer instead of enterprise RBAC:

| Control | Description |
|---------|-------------|
| **Action Approval** | Critical actions require user confirmation |
| **Command Whitelisting** | Only safe commands execute without approval |
| **Domain Blocking** | Suspicious websites are blocked |
| **Safe Defaults** | Draft instead of send, preview instead of execute |
| **Single Retry** | On failure, retry once then ask user |

### Action Categories

| Category | Examples | Behavior |
|----------|----------|----------|
| SAFE | Read file, list directory | Execute immediately |
| MODERATE | Write file, run script | Proceed with caution |
| CRITICAL | Send email, delete file | Require approval |
| BLOCKED | System commands, malware | Never execute |

## Project Structure

```
local-coworker/
├── core/                 # Core models and configuration
│   ├── config.py        # Pydantic settings
│   ├── models.py        # Data models
│   └── exceptions.py    # Custom exceptions
├── layers/
│   ├── interface/       # API and CLI
│   │   ├── server.py    # FastAPI server
│   │   ├── websocket.py # WebSocket manager
│   │   └── cli.py       # Rich CLI
│   ├── brain/           # LangGraph orchestration
│   │   ├── graph.py     # Workflow graph
│   │   ├── nodes.py     # Node functions
│   │   └── state.py     # State management
│   ├── intelligence/    # LLM integration
│   │   ├── ollama.py    # Ollama client
│   │   └── prompts.py   # System prompts
│   ├── execution/       # Desktop automation
│   │   └── desktop.py   # PyAutoGUI wrapper
│   └── memory/          # Vector storage
│       └── chroma.py    # ChromaDB client
├── tools/               # Tool implementations
│   ├── filesystem.py    # File operations
│   ├── browser.py       # Playwright automation
│   ├── search.py        # Web search
│   ├── shell.py         # Command execution
│   ├── email.py         # Email composition
│   └── document.py      # Document creation
├── safety/              # Safety controls
│   ├── classifier.py    # Action classification
│   └── gate.py          # Approval gate
├── config/              # Configuration files
│   ├── settings.yaml    # Main settings
│   └── prompts.yaml     # LLM prompts
├── scripts/             # Utility scripts
│   ├── install.sh       # Installation
│   ├── start.sh         # Startup
│   └── test_setup.py    # Verification
├── tests/               # Test suite
├── main.py              # Entry point
└── requirements.txt     # Dependencies
```

## Development

### Run Tests

```bash
# All tests
pytest

# Specific test file
pytest tests/test_tools.py -v

# With coverage
pytest --cov=. --cov-report=html
```

### Code Style

```bash
# Format code
black .
isort .

# Type checking
mypy .
```

## Troubleshooting

### Ollama Connection Failed

```bash
# Check if Ollama is running
curl http://localhost:11434/api/version

# Start Ollama
ollama serve
```

### Model Not Found

```bash
# List available models
ollama list

# Pull required model
ollama pull qwen2.5-coder:7b
```

### Playwright Issues

```bash
# Install browsers
playwright install chromium

# macOS permissions
# Grant accessibility permissions in System Preferences
```

### Memory Issues

```bash
# Use smaller model
ollama pull llama3.2:3b

# Update settings.yaml
ollama:
  primary_model: "llama3.2:3b"
```

## Roadmap

- [x] Core architecture
- [x] LangGraph workflow
- [x] Tool implementations
- [x] Safety controls
- [x] Memory integration
- [ ] Voice interface
- [ ] Multi-agent coordination
- [ ] Plugin system
- [ ] Desktop GUI

## License

MIT License - See LICENSE file for details.

## Acknowledgments

- [Ollama](https://ollama.ai) - Local LLM runtime
- [LangGraph](https://github.com/langchain-ai/langgraph) - Workflow orchestration
- [ChromaDB](https://www.trychroma.com/) - Vector database
- [Playwright](https://playwright.dev/) - Browser automation
- [Rich](https://rich.readthedocs.io/) - Terminal formatting

---

**Built for DSR-AI-Lab** | Local-first AI that respects your privacy
