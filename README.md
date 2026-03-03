---
title: Agent UI
emoji: 🤖
colorFrom: green
colorTo: blue
sdk: docker
pinned: false
header: mini
---

# Agent UI

A multi-tab AI assistant interface with support for chat, code execution, and research workflows.

## Quick Start

```bash
make install   # Install dependencies
make dev       # Start server at http://localhost:8765
```

## Testing

```bash
make test           # Run all tests (58 total)
make test-backend   # Backend API tests (pytest)
make test-frontend  # Frontend unit tests (vitest)
make test-e2e       # E2E browser tests (playwright)
```

## Tab Types

- **Command Center**: Launch new notebooks and agent workflows
- **Code**: Jupyter-style notebook with AI agents
- **Research**: Deep research tasks with agents
- **Chat**: Standard chat interface

## Project Structure

```
├── backend/          # FastAPI server
│   └── main.py       # API endpoints
├── frontend/         # Web UI
│   ├── index.html    # Entry point
│   ├── script.js     # Application logic
│   └── style.css     # Styles
├── tests/
│   ├── backend/      # API tests (pytest)
│   ├── frontend/     # Unit tests (vitest)
│   └── e2e/          # Browser tests (playwright)
└── dev/              # Mockups and planning docs
```