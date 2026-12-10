"""FastAPI entry point.

Run locally:   uvicorn app.main:app --reload
API docs:      http://localhost:8000/docs
Chat UI:       http://localhost:8000/ui

One process serves both the API and the Chainlit UI, so Render only
needs one container and one port.
"""

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

app = FastAPI(
    title="Landed UAE",
    description="AI planner for people who move to the UAE on savings.",
    version="0.1.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    """Used by Render (and you) to check the server is up."""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/ui")


# TODO (week 2, you): add the endpoints from DESIGN.md
#   POST /plan  -> takes a UserProfile, returns a Plan (no LLM, just the engine)
#   POST /chat  -> takes a message, runs the LangGraph agent, returns its reply


# Mount the Chainlit UI last, so it doesn't shadow the API routes above.
from chainlit.utils import mount_chainlit  # noqa: E402

mount_chainlit(app=app, target="ui/app.py", path="/ui")
