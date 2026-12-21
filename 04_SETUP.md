# Environment setup

## Architecture

The service runs as a FastAPI container on port 8000. It connects to the already-installed Windows Ollama service through host.docker.internal:11434, so no second Ollama container or model store is created. ChromaDB stays in the existing persistent directory at ../jss-pharma-rag-demo/chroma_db.

The host Python workflow uses the existing Python 3.12 virtual environment at ../jss-pharma-rag-demo/venv. No host environment is recreated.

## Configured models

| Use | Model |
|---|---|
| Chat | qwen2.5:3b |
| Embeddings | nomic-embed-text |

Do not pull either model when it is already present in the host Ollama installation.

## Run commands

Use the exact PowerShell commands in README.md. Docker Compose requires Docker Desktop's Linux engine to be running. The current API intentionally implements health checks only; RAG ingestion and answering belong to later tasks.

