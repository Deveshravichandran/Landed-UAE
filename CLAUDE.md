# CLAUDE.md

Context for AI coding assistants working in this repo.

## What this is

Landed UAE: an AI planner for people who move to the UAE on savings. It tells them
where to live, what they can spend, and how many months their money lasts.
Full design: DESIGN.md. Read it before suggesting changes.

## How we work (important)

Devesh is building this to learn. Split of work:

- **Devesh writes the core:** `app/budget/engine.py`, `app/models.py`,
  `app/agent/*`, `app/data/db.py`, and the tests for them.
- **The assistant** sets up scaffolding (config, Docker, CI, README, folder
  structure), **explains** and **reviews**.

So in core files:
- Do not write the implementation unless Devesh explicitly asks for it.
- When reviewing, point out the problem and why it matters; give hints or a
  small example rather than rewriting the whole file.
- Explain in simple, plain English. Short sentences. Define jargon the first
  time it appears.

## The stack is fixed

Python 3.11, FastAPI, LangGraph, Gemini free tier (Ollama for local dev),
Chainlit, SQLite + JSON, OpenStreetMap Overpass, Google Maps URLs, pytest,
LangSmith, Docker + Render. Don't suggest swapping any of these. Don't add new
dependencies without saying why.

## Rules that must never break

1. **The LLM never does the maths.** Every money number comes from
   `app/budget/engine.py`. The engine has no LLM, network or database calls.
2. **Every number in `data/areas/` has a source and a last-checked date.**
3. **No scraping** listing sites. Generate links to their search pages instead.
4. **No illegal room types** (e.g. partitions) in data or recommendations.
5. **AED 0 to run:** free tiers and open data only. No paid APIs.
6. **No secrets in Git.** Keys live in `.env` (git-ignored).

## Commands

```bash
uvicorn app.main:app --reload     # run (UI at /ui, docs at /docs)
pytest                            # tests
docker build -t landed-uae .      # container
```

## Conventions

- Type hints everywhere; Pydantic models for data crossing a boundary.
- Money in whole AED as `int`; only runway months may be `float`.
- Tests: hand-calculated expected answers, with the working in a comment.
- Record important decisions in DESIGN.md section 11 (date, decision, why).
