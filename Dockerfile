# One container runs both the FastAPI API and the Chainlit UI.
FROM python:3.11-slim

# Don't write .pyc files; print logs straight away (needed to see logs on Render)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first: this layer is cached until requirements.txt changes
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as a normal user, not root
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# Render sets $PORT; default to 8000 locally
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
