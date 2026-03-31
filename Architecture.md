# Local Coworker — Architecture

**Trusted Desktop AI Agent | Local-First | LangGraph Orchestrated**

---

## System Flow Diagram

```
╔══════════════════════════════════════════════════════════════════════════════╗
║                        LOCAL COWORKER — SYSTEM FLOW                         ║
╚══════════════════════════════════════════════════════════════════════════════╝

  ┌──────────────────────────────────────────────────────────────┐
  │                      USER INPUT                              │
  │           CLI (Rich TUI)  │  FastAPI Server  │  WebSocket   │
  └──────────────────────────┬───────────────────────────────────┘
                             │
                             ▼
╔════════════════════════════════════════════════════════════════╗
║                      INTERFACE LAYER                           ║
║                    layers/interface/                           ║
║  ┌─────────────┐   ┌──────────────┐   ┌──────────────────┐   ║
║  │  cli.py     │   │  server.py   │   │  websocket.py    │   ║
║  │  Rich CLI   │   │  FastAPI     │   │  Real-time feed  │   ║
║  └─────────────┘   └──────────────┘   └──────────────────┘   ║
╚════════════════════════════════════╤═══════════════════════════╝
                                     │ Task Request
                                     ▼
╔════════════════════════════════════════════════════════════════╗
║                       BRAIN LAYER                              ║
║                  layers/brain/ — LangGraph                     ║
║                                                                ║
║   graph.py  ──►  STATE (state.py)                             ║
║                                                                ║
║   ┌──────────┐   ┌──────────┐   ┌──────────┐                 ║
║   │  Router  │──►│ Planner  │──►│ Executor │                 ║
║   └──────────┘   └──────────┘   └──────────┘                 ║
║                                      │                         ║
║                                      ▼                         ║
║                  ┌──────────┐   ┌──────────┐                 ║
║                  │  Critic  │◄──│ Tool Run │                 ║
║                  └────┬─────┘   └──────────┘                 ║
║                       │                                        ║
║                       ▼                                        ║
║                  ┌──────────┐                                  ║
║                  │Responder │ ── Final Answer                  ║
║                  └──────────┘                                  ║
╚══════════╤══════════════════════════╤══════════════════════════╝
           │ LLM Calls                │ Tool Calls
           ▼                          ▼
╔═══════════════════════╗  ╔══════════════════════════════════════╗
║   INTELLIGENCE LAYER  ║  ║            TOOL LAYER               ║
║  layers/intelligence/ ║  ║           tools/                    ║
║                       ║  ║                                      ║
║  ┌─────────────────┐  ║  ║  ┌──────────┐  ┌───────────────┐   ║
║  │   ollama.py     │  ║  ║  │filesystem│  │  browser.py   │   ║
║  │  Ollama Runtime │  ║  ║  │   .py    │  │  Playwright   │   ║
║  │ qwen2.5-coder:  │  ║  ║  └──────────┘  └───────────────┘   ║
║  │   7b / 14b      │  ║  ║  ┌──────────┐  ┌───────────────┐   ║
║  └─────────────────┘  ║  ║  │ shell.py │  │  document.py  │   ║
║                       ║  ║  │  Shell   │  │ Excel/Word/   │   ║
║  ┌─────────────────┐  ║  ║  └──────────┘  │  PDF/PPT      │   ║
║  │  prompts.py     │  ║  ║  ┌──────────┐  └───────────────┘   ║
║  │  System Prompts │  ║  ║  │ email.py │  ┌───────────────┐   ║
║  └─────────────────┘  ║  ║  │  Email   │  │  search.py    │   ║
║                       ║  ║  └──────────┘  │  Web Search   │   ║
╚═══════════════════════╝  ║                └───────────────┘   ║
                           ╚══════════════════════════════════════╝
                                          │
                                          ▼
╔════════════════════════════════════════════════════════════════╗
║                      MEMORY LAYER                              ║
║                   layers/memory/                               ║
║                                                                ║
║  ┌───────────────────────────────────────────────────────┐    ║
║  │                  chroma.py                            │    ║
║  │              ChromaDB Vector Store                    │    ║
║  │                                                       │    ║
║  │  [Tasks] [Documents] [Preferences] [Context]         │    ║
║  │                                                       │    ║
║  │  Embedding: nomic-embed-text (Ollama)                 │    ║
║  └───────────────────────────────────────────────────────┘    ║
╚════════════════════════════════════════════════════════════════╝
                                │
                                ▼
╔════════════════════════════════════════════════════════════════╗
║                    SAFETY CONTROLS                             ║
║                    safety/                                     ║
║                                                                ║
║   • Approval gates for destructive actions                    ║
║   • Shell command whitelist                                    ║
║   • File path sandboxing                                       ║
╚════════════════════════════════════════════════════════════════╝
```

---

## Layer Reference

### Interface Layer — `layers/interface/`
| File | Role |
|------|------|
| `cli.py` | Rich TUI — interactive terminal interface |
| `server.py` | FastAPI REST API — task submission & status |
| `websocket.py` | WebSocket — real-time streaming output |

### Brain Layer — `layers/brain/` (LangGraph)
| File | Role |
|------|------|
| `graph.py` | LangGraph workflow definition & compilation |
| `nodes.py` | Router → Planner → Executor → Critic → Responder |
| `state.py` | Shared state schema across all graph nodes |

### Intelligence Layer — `layers/intelligence/`
| File | Role |
|------|------|
| `ollama.py` | Ollama client — LLM inference (local, no cloud) |
| `prompts.py` | System prompts for each node role |

### Tool Layer — `tools/`
| File | Capability |
|------|-----------|
| `filesystem.py` | Read, write, search, organize files |
| `browser.py` | Playwright — web navigation, scraping, forms |
| `shell.py` | Sandboxed shell command execution |
| `email.py` | Draft & send email via browser automation |
| `document.py` | Create Excel, Word, PowerPoint, PDF |
| `search.py` | Web search with result parsing |

### Memory Layer — `layers/memory/`
| File | Role |
|------|------|
| `chroma.py` | ChromaDB — semantic vector storage & retrieval |

### Execution Layer — `layers/execution/`
| File | Role |
|------|------|
| `desktop.py` | PyAutoGUI desktop automation |
| `goose.py` | Goose AI agent integration |

---

## Data Flow (Request Lifecycle)

```
User Input
    │
    ├─► [Interface] Parse & validate request
    │
    ├─► [Brain / Router] Classify task type
    │
    ├─► [Brain / Planner] Break into steps + select tools
    │
    ├─► [Brain / Executor] Loop:
    │       ├─► Call Intelligence (Ollama LLM)
    │       ├─► Execute Tool(s)
    │       └─► Store intermediate to Memory
    │
    ├─► [Brain / Critic] Evaluate output quality
    │       └─► Retry loop if quality < threshold
    │
    └─► [Brain / Responder] Format & stream final response
            └─► Interface (CLI / API / WebSocket)
```

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Orchestration | LangGraph + LangChain |
| LLM Runtime | Ollama (local) — qwen2.5-coder:7b / 14b |
| Embeddings | nomic-embed-text (Ollama) |
| API Server | FastAPI + Uvicorn |
| Real-time | WebSocket |
| Browser | Playwright |
| Memory | ChromaDB |
| CLI | Rich |
| Desktop | PyAutoGUI |
| Config | Pydantic Settings |

---

## Design Principles

1. **Local-first** — No cloud APIs required for core operations
2. **Safety by default** — Approval gates before destructive actions
3. **Layered** — Clean separation: Interface → Brain → Intelligence → Tools → Memory
4. **Extensible** — Add new tools by subclassing `tools/base.py`
5. **Observable** — Structured logging to `~/.local-coworker/logs/`
