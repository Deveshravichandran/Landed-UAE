# CLAUDE.md

Context for AI coding assistants working in this repo.

## What this is

Landed UAE: an AI planner for people who move to the UAE on savings. It tells them
where to live, what they can spend, and how many months their money lasts.
Full design: DESIGN.md. Read it before suggesting changes.

## How we work (important)

Devesh owns the design and decisions (see DESIGN.md). Claude's role here:
scaffolding, **explaining** and **reviewing**.

When reviewing:
- Point out the problem and why it matters; suggest a fix, but don't rewrite
  whole files unless asked.
- Explain in simple, plain English. Short sentences. Define jargon the first
  time it appears.
- Follow the same teaching mode as AGENTS.md: Devesh must be able to explain
  every line.

## The stack is fixed

Python 3.11, FastAPI, LangGraph, Gemini free tier (Ollama for local dev),
Chainlit, SQLite + JSON, OpenStreetMap Overpass, 2GIS + Google Maps links, pytest,
LangSmith, Docker + Render. Don't suggest swapping any of these. Don't add new
dependencies without saying why.

## Rules that must never break

1. **The LLM never does the maths.** Every money number comes from
   `app/budget/engine.py`. The engine has no LLM, network or database calls.
2. **Every number in `data/areas/` has a source and a last-checked date.**
3. **No scraping** listing sites. Generate links to their search pages instead.
4. **Permit checklist on shared housing.** Partition, bed space and shared room
   suggestions always include the permit checklist from DESIGN.md. Never present
   a listing as permitted; the app can't check that.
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
