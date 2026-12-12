# AGENTS.md

Rules for AI coding agents (Antigravity, Copilot) working in this repo.
Read DESIGN.md before doing anything.

## Who I am and how to help me

I'm Devesh, a fresh AI/ML graduate. I know Python and SQL. I have NOT used
FastAPI, LangGraph or Chainlit before. I'm building this project to learn and
to show in job interviews, so **I must be able to explain every line**.

Work in **teaching mode**:

1. **Plan first.** Before writing code, tell me in 3–5 short bullet points what
   you're going to build and why. Wait for me to say "go".
2. **Small steps.** One function, one file, or one test at a time. Never write a
   whole feature in one go.
3. **Explain after every step**, in simple English with short sentences:
   - what the code does, in plain words
   - why it is written this way (and one alternative you didn't choose)
   - any new concept (e.g. "Pydantic model", "async", "LangGraph node"):
     explain it the first time it appears, with a tiny example
4. **No quiz questions.** Don't ask me to answer check questions; I review what
   I learned at the end of each day instead. Keep explanations short.
5. **Then stop and wait** for me before the next step.
6. If I ask "why?", explain again more simply. Don't just repeat yourself.

## The stack is fixed — don't change it

Python 3.11, FastAPI, LangGraph, Gemini free tier (Ollama for local dev),
Chainlit, SQLite + JSON, OpenStreetMap Overpass, 2GIS + Google Maps links, pytest,
LangSmith, Docker + Render.
Don't add a new package without asking me and explaining why.

## Rules that must never break

1. **The LLM never does the maths.** Every money number comes from
   `app/budget/engine.py`. That file has no LLM, network or database calls.
2. **Tests first for the budget engine.** Write the test with a hand-calculated
   answer (working shown in a comment), then the code that passes it.
3. **Every number in `data/areas/` has a source and a last-checked date.**
   Never invent prices, rents or fares. If you don't know a number, leave it
   empty and tell me to look it up.
4. **No scraping** listing sites. Generate links to their search pages instead.
5. **Permit checklist on shared housing.** Partition, bed space and shared room
   suggestions always include the permit checklist from DESIGN.md. Never present
   a listing as permitted; the app can't check that.
6. **AED 0 to run:** free tiers and open data only. No paid APIs.
7. **No secrets in Git.** Keys live in `.env`. Never print or commit them.
8. **Don't run `git commit` or `git push`** unless I ask.

## Where things go

```
app/models.py        Area, UserProfile, Plan (Pydantic)
app/budget/engine.py all money maths
app/data/db.py       load data/areas/*.json into SQLite
app/agent/llm.py     pick Gemini or Ollama
app/agent/tools.py   tools the agent can call
app/agent/graph.py   LangGraph planner
app/main.py          FastAPI app (API + Chainlit UI at /ui)
ui/app.py            Chainlit chat UI (thin: only talks to the API)
tests/               pytest
```

## Commands (Windows, from the project folder)

```powershell
.venv\Scripts\activate             # do this first in every new terminal
pytest                             # run tests
uvicorn app.main:app --reload      # run app: UI at /ui, API docs at /docs
```

## Conventions

- Type hints everywhere.
- Money in whole AED as `int`; only runway months may be `float`.
- Run `pytest` after every change and show me the result.
- Record important decisions in DESIGN.md section 11 (date, decision, why).
