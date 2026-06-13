---
title: Enterprise Multi-Modal Agent
emoji: 🤖
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

#  Multi-Modal Enterprise Agent

API demonstrating an AI agent capable of combining:
-  **SQL** (SQLite) for structured financial data
-  **Vector search** (Qdrant) for textual context from 10-K reports

## Quick test

Once the Space is running (the first startup can take 2-3 minutes
because Qdrant needs to be populated), test the API:

```bash
curl -X POST https://YOUR-SPACE.hf.space/ask \
     -H "Content-Type: application/json" \
     -d '{"question": "What was Amazon's hardware revenue in 2023 and what supply chain risks do they mention?"}'
```

## Interactive documentation

FastAPI automatically generates Swagger documentation:
```
https://YOUR-SPACE.hf.space/docs
```

## Required environment variables

Configure in **Settings > Variables and secrets** of the Space:

| Variable | Description |
|----------|-------------|
| `GOOGLE_API_KEY` | Gemini API key (obtained from aistudio.google.com) |

## Architecture

```
User question
        │
        ▼
   FastAPI (/ask)
        │
        ▼
  LangGraph Agent
        │
   ┌────┴────┐
   ▼         ▼
 SQLite    Qdrant
(numbers) (PDF reports)
```