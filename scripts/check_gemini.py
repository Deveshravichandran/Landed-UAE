"""Quick check that the Gemini key in .env works. Never prints the key."""
import os
from pathlib import Path

from langchain_google_genai import ChatGoogleGenerativeAI

# Load .env into environment variables (skips comments and blank lines)
for line in Path(".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip())

api_key = os.environ.get("GOOGLE_API_KEY", "")
model = os.environ.get("GEMINI_MODEL", "")
print(f"Key found: {'yes' if api_key else 'NO'} (length {len(api_key)})")
print(f"Model: {model or 'NOT SET'}")

llm = ChatGoogleGenerativeAI(model=model, google_api_key=api_key)
reply = llm.invoke("Say hello to Devesh in one short sentence.")
print("Gemini says:", reply.text)