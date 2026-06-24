# Oakridge Academy FAQ Bot

A student support chatbot with a Python backend and Streamlit frontend.

## Architecture

- **Backend** (FastAPI + Ollama LLM): Chat API at `http://localhost:8000`
- **Frontend** (Streamlit): Chat UI at `http://localhost:8501`

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) running locally with the required models pulled:

```bash
ollama pull llama3.2:3b
ollama pull nomic-embed-text

## Running Locally

### 1. Run these commands

```bash
docker build -t school-faqbot .
docker run -p 8000:8000 -p 8501:8501 school-faqbot

```

Then open **http://localhost:8501**

## Dockerfile Size

```bash
docker build --check .
```
Dockerfile: 354B 

## Example Questions

- "What is the school uniform on Friday?"
- "How does the school handle prescription medications?"
- "What is the general dress code?"
- "What happens during emergency drills?""

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKEND_URL` | `http://localhost:8000` | Backend API URL (frontend only) |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama LLM server URL (backend only) |
| `OLLAMA_MODEL` | `llama3.2:3b` | Ollama model name (backend only) |
| `PORT` | `8000` / `8051` | Server port |
