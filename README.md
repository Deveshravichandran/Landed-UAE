# Landed UAE

![tests](https://github.com/Deveshravichandran/Landed-UAE/actions/workflows/tests.yml/badge.svg)

An AI planner for people who move to the UAE on savings, without an income yet.

> Tell it your savings and what matters to you. It tells you where
> to live, what you can spend, and how many months you can last.

**Status:** in development (week 2 of 5). See [DESIGN.md](DESIGN.md) for the full design.

## How it works

The LLM never does the maths. A deterministic, unit-tested budget engine calculates
every number; the agent only understands the request, calls tools and explains the
results.

```
User ─► Chainlit UI ─► FastAPI ─► LangGraph agent ─► LLM (Gemini / Ollama)
                                        │
                     ┌──────────────────┼────────────────────┐
                Budget engine      Area data         Places + links
               (pure Python)   (SQLite + JSON)   (OpenStreetMap, Maps URLs,
                                                   listing search URLs)
```

## Stack

Python 3.11 · FastAPI · LangGraph · Gemini (free tier) / Ollama · Chainlit ·
SQLite + JSON · OpenStreetMap Overpass · 2GIS + Google Maps links · pytest · LangSmith ·
Docker + Render

## Project layout

```
app/
  main.py          FastAPI app; also serves the Chainlit UI at /ui
  config.py        settings from environment variables / .env
  models.py        Area, UserProfile, Plan (Pydantic)
  budget/engine.py all money maths (no LLM)
  agent/graph.py   LangGraph planner
  agent/tools.py   tools the agent can call
  agent/llm.py     picks Gemini or Ollama
  data/db.py       loads area JSON into SQLite
ui/app.py          Chainlit chat UI (thin: talks to the API)
data/areas/        one JSON file per area, every number sourced and dated
tests/             pytest
evals/personas/    20-persona evaluation
```

## Run locally

```bash
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # then add your GOOGLE_API_KEY
uvicorn app.main:app --reload
```

- Chat UI: http://localhost:8000/ui
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

Offline dev with Ollama: install Ollama, run `ollama pull llama3.1`, and set
`LLM_PROVIDER=ollama` in `.env`.

## Test

```bash
pytest
```

## Run with Docker

```bash
docker build -t landed-uae .
docker run -p 8000:8000 --env-file .env landed-uae
```

## Deploy (Render)

New Web Service → connect this repo → Runtime: Docker. Add the variables from
`.env.example` under Environment. Health check path: `/health`.

## Results

_Coming in week 3: evaluation results, demo GIF and user feedback._

## Principles

- **No invented numbers:** all maths in the budget engine; evals check every number.
- **Legal only:** no scraping (we link to listing sites' own search pages) and no
  illegal room types.
- **Costs AED 0 to run:** free tiers and open data only.
