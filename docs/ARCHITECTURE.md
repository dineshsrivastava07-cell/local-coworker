# Local Coworker System - Architecture Document
## Trusted Desktop Agent Model (Single User) - v1

---

## 1. Executive Summary

**System Type**: Intelligent Desktop Operator (Trusted Mode)  
**Target Environment**: DSR-AI-Lab (Mac Mini M-series, 16GB RAM)  
**Primary LLM**: Ollama (qwen2.5-coder:7b local, with fallback options)  
**Security Model**: Single-user, session-based, no RBAC, lightweight safety controls

### What This System IS:
- Personal AI coworker that operates your desktop
- Local-first with no cloud dependencies for core operations
- Claude-like assistant with real execution capabilities

### What This System IS NOT:
- Enterprise secured AI platform
- Multi-user authenticated system
- Cloud-dependent service

---

## 2. System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         LOCAL COWORKER SYSTEM                          │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                 │
│  │  INTERFACE  │───▶│    BRAIN    │───▶│  EXECUTION  │                 │
│  │   LAYER     │    │   LAYER     │    │    LAYER    │                 │
│  │             │    │             │    │             │                 │
│  │ Atomic Chat │    │  LangGraph  │    │    Goose    │                 │
│  │  (FastAPI)  │    │ (Workflow)  │    │  (Desktop)  │                 │
│  └─────────────┘    └──────┬──────┘    └─────────────┘                 │
│                            │                                            │
│         ┌──────────────────┼──────────────────┐                        │
│         │                  │                  │                        │
│         ▼                  ▼                  ▼                        │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                 │
│  │INTELLIGENCE │    │   MEMORY    │    │   SAFETY    │                 │
│  │   LAYER     │    │   LAYER     │    │   LAYER     │                 │
│  │             │    │             │    │             │                 │
│  │   Ollama    │    │   Chroma    │    │  Approval   │                 │
│  │  (Local)    │    │ (VectorDB)  │    │   Gates     │                 │
│  └─────────────┘    └─────────────┘    └─────────────┘                 │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                         TOOL LAYER                              │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐        │   │
│  │  │FileSystem│  │ Browser  │  │  Email   │  │  Search  │        │   │
│  │  │  Tool    │  │Automation│  │   Tool   │  │   Tool   │        │   │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────┘        │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐                      │   │
│  │  │ Document │  │ Calendar │  │  Shell   │                      │   │
│  │  │Generator │  │   Tool   │  │   Tool   │                      │   │
│  │  └──────────┘  └──────────┘  └──────────┘                      │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Component Specifications

### 3.1 Interface Layer - Atomic Chat

| Property | Value |
|----------|-------|
| Technology | FastAPI + WebSocket |
| Port | 8765 |
| Protocol | HTTP/WS |
| UI | React (optional) / CLI |

**Responsibilities:**
- Accept user requests (text, files)
- Display responses with rich formatting
- Show approval dialogs before critical actions
- Stream responses in real-time

### 3.2 Brain Layer - LangGraph Orchestrator

| Property | Value |
|----------|-------|
| Technology | LangGraph + LangChain |
| Pattern | StateGraph with typed state |
| Nodes | Planner, Executor, Critic, Router |

**Workflow Nodes:**
1. **Intent Router** - Classify user intent
2. **Task Planner** - Break into executable steps
3. **Tool Selector** - Choose appropriate tools
4. **Executor** - Run tools with safety checks
5. **Critic** - Validate results
6. **Responder** - Format final output

### 3.3 Execution Layer - Goose Integration

| Property | Value |
|----------|-------|
| Technology | Goose Desktop Agent |
| Capabilities | Mouse, Keyboard, App Control |
| Browser | Playwright integration |

**Actions:**
- Click, type, scroll
- Open/close applications
- Browser navigation
- Form filling

### 3.4 Intelligence Layer - Ollama

| Property | Value |
|----------|-------|
| Primary Model | qwen2.5-coder:7b |
| Fallback Model | llama3.2:3b |
| Endpoint | http://localhost:11434 |
| Context Window | 32K tokens |

### 3.5 Memory Layer - Chroma

| Property | Value |
|----------|-------|
| Technology | ChromaDB (persistent) |
| Storage | ~/.local-coworker/chroma |
| Embedding Model | nomic-embed-text |

**Collections:**
- `tasks` - Past task history
- `documents` - Knowledge base
- `preferences` - User preferences
- `context` - Session context

---

## 4. Safety Architecture (Lightweight Controls)

### 4.1 Action Approval Gate

```
┌──────────────────────────────────────────────────────┐
│                 APPROVAL FLOW                        │
├──────────────────────────────────────────────────────┤
│                                                      │
│  AI Plans Action                                     │
│       │                                              │
│       ▼                                              │
│  ┌────────────────┐                                  │
│  │ Is Critical?   │──No──▶ Execute Directly         │
│  └───────┬────────┘                                  │
│          │Yes                                        │
│          ▼                                           │
│  ┌────────────────┐                                  │
│  │ Show to User   │                                  │
│  │ "I will..."    │                                  │
│  └───────┬────────┘                                  │
│          ▼                                           │
│  ┌────────────────────────────────────┐              │
│  │  [Approve]  [Edit]  [Cancel]       │              │
│  └────────────────────────────────────┘              │
│                                                      │
└──────────────────────────────────────────────────────┘
```

### 4.2 Command Classification

| Category | Actions | Approval |
|----------|---------|----------|
| SAFE | Read files, search, open browser | None |
| MODERATE | Create files, browser form fill | Confirm |
| CRITICAL | Send email, delete files, bulk ops | Full approval |
| BLOCKED | System commands, unknown domains | Never execute |

### 4.3 Safe Defaults

- Draft instead of send
- Preview instead of execute
- Suggest instead of act
- Single retry on failure, then ask user

---

## 5. Data Flow Architecture

### 5.1 Standard Request Flow

```
User Input
    │
    ▼
┌───────────────┐
│ Atomic Chat   │ ─────────────────────────────────┐
│ (Interface)   │                                   │
└───────┬───────┘                                   │
        │                                           │
        ▼                                           │
┌───────────────┐     ┌───────────────┐            │
│  LangGraph    │────▶│    Chroma     │            │
│   (Brain)     │◀────│   (Memory)    │            │
└───────┬───────┘     └───────────────┘            │
        │                                           │
        ▼                                           │
┌───────────────┐     ┌───────────────┐            │
│    Ollama     │────▶│  Safety Gate  │            │
│(Intelligence) │     │  (Approval)   │            │
└───────────────┘     └───────┬───────┘            │
                              │                     │
                              ▼                     │
                      ┌───────────────┐            │
                      │    Tools      │            │
                      │  (Execution)  │            │
                      └───────┬───────┘            │
                              │                     │
                              ▼                     │
                      ┌───────────────┐            │
                      │    Goose      │            │
                      │  (Desktop)    │            │
                      └───────┬───────┘            │
                              │                     │
                              ▼                     │
                       Result ◀─────────────────────┘
```

---

## 6. Integration Matrix

| Task Type | Components Used | Flow |
|-----------|-----------------|------|
| Email sending | LangGraph → Ollama → Safety → Goose → Browser | Approval required |
| Report creation | LangGraph → Ollama → FileSystem → DocGen | Preview first |
| Web research | LangGraph → Search → Ollama → Memory | Direct |
| File management | LangGraph → FileSystem → Goose | Confirm deletes |
| App automation | LangGraph → Goose → Desktop | Context-aware |
| Data analysis | LangGraph → Ollama → FileSystem | Direct |

---

## 7. Directory Structure

```
local-coworker/
├── core/
│   ├── __init__.py
│   ├── config.py           # Central configuration
│   ├── models.py           # Pydantic models
│   └── exceptions.py       # Custom exceptions
├── layers/
│   ├── interface/
│   │   ├── __init__.py
│   │   ├── server.py       # FastAPI server
│   │   ├── websocket.py    # WebSocket handler
│   │   └── cli.py          # CLI interface
│   ├── brain/
│   │   ├── __init__.py
│   │   ├── graph.py        # LangGraph workflow
│   │   ├── nodes.py        # Graph nodes
│   │   └── state.py        # State management
│   ├── execution/
│   │   ├── __init__.py
│   │   ├── goose.py        # Goose integration
│   │   └── desktop.py      # Desktop automation
│   ├── intelligence/
│   │   ├── __init__.py
│   │   ├── ollama.py       # Ollama client
│   │   └── prompts.py      # System prompts
│   └── memory/
│       ├── __init__.py
│       ├── chroma.py       # ChromaDB client
│       └── embeddings.py   # Embedding utils
├── tools/
│   ├── __init__.py
│   ├── base.py             # Base tool class
│   ├── filesystem.py       # File operations
│   ├── browser.py          # Browser automation
│   ├── email.py            # Email handling
│   ├── search.py           # Web search
│   ├── document.py         # Doc generation
│   └── shell.py            # Shell commands
├── safety/
│   ├── __init__.py
│   ├── gate.py             # Approval gate
│   ├── classifier.py       # Action classifier
│   └── whitelist.py        # Command whitelist
├── config/
│   ├── settings.yaml       # Main config
│   └── prompts.yaml        # Prompt templates
├── scripts/
│   ├── install.sh          # Installation script
│   ├── start.sh            # Startup script
│   └── test_setup.py       # Verify setup
├── tests/
│   ├── __init__.py
│   ├── test_brain.py
│   ├── test_tools.py
│   └── test_e2e.py
└── main.py                 # Entry point
```

---

## 8. Deployment Specifications

### 8.1 System Requirements

| Resource | Minimum | Recommended |
|----------|---------|-------------|
| RAM | 8GB | 16GB |
| Storage | 10GB | 50GB |
| CPU | 4 cores | 8 cores |
| GPU | Not required | Apple Silicon |

### 8.2 Dependencies

```
Python >= 3.11
Ollama >= 0.5
ChromaDB >= 0.5
LangGraph >= 0.2
LangChain >= 0.3
FastAPI >= 0.115
Playwright >= 1.48
```

---

## 9. Risk Acceptance (v1)

| Risk | Reason | Mitigation |
|------|--------|------------|
| No user isolation | Single user system | N/A |
| Session misuse | Trusted environment | Auto-logout |
| UI automation errors | Acceptable for v1 | Confirmation loop |
| LLM hallucination | Local model limitation | Critic node validation |

---

## 10. Roadmap

### Phase 1: Foundation (Weeks 1-2)
- [ ] Core infrastructure setup
- [ ] Ollama integration
- [ ] Basic LangGraph workflow
- [ ] CLI interface

### Phase 2: Tools (Weeks 3-4)
- [ ] FileSystem tool
- [ ] Browser automation
- [ ] Search integration
- [ ] Document generation

### Phase 3: Safety (Week 5)
- [ ] Approval gate implementation
- [ ] Action classifier
- [ ] Command whitelist

### Phase 4: Integration (Weeks 6-8)
- [ ] Full E2E flow
- [ ] Memory persistence
- [ ] Error handling
- [ ] Testing suite

### Phase 5: Polish (Weeks 9-10)
- [ ] Performance optimization
- [ ] Documentation
- [ ] Installation scripts
- [ ] Production hardening

---

*Document Version: 1.0*  
*Last Updated: March 2026*
