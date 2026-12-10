"""Chainlit chat UI.

This file only handles the chat window. It does no planning itself:
it sends the user's message to the FastAPI backend (/chat) and shows
the reply. Keeping it thin means a React frontend can replace it later
without touching any logic.
"""

import chainlit as cl


@cl.on_chat_start
async def start() -> None:
    await cl.Message(
        content=(
            "Hi! I'm Landed UAE. Tell me your savings, when your visa ends, "
            "and what matters to you, and I'll plan where to live and how "
            "long your money lasts."
        )
    ).send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    # TODO (week 2, you): send message.content to POST {API_BASE_URL}/chat
    # with httpx.AsyncClient, then show the reply. Later: show the Plan
    # numbers in a table built from the engine's output, not from LLM text.
    await cl.Message(content="The planner isn't connected yet (week 2).").send()
