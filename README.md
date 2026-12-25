# Orbit | AI Tutor

Study your own PDFs, DOCX files and text notes. Ask a question, follow a citation to the indexed page, or generate a practice quiz and track your results.

Orbit is a local, single-user Python application. Streamlit renders the workspace and FastAPI owns model calls, document indexing, chat history, grading and settings. There is no JavaScript build step, Docker requirement or separate database server.

## Run on Windows

Use Python 3.11 or newer. The project was tested with Python 3.13.1. From the repository root, run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe run.py
```

On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
.venv/bin/python run.py
```

Open [Orbit](http://127.0.0.1:8501) and go to **Settings**. Enter an OpenRouter or Groq key and choose a model available to your account. Alternatively, set `OPENROUTER_API_KEY` or `GROQ_API_KEY` in your local `.env`. Auto mode prefers OpenRouter when both are present. A blank key field keeps its saved value.

On later starts, just run `python run.py` from the activated environment. Stop both processes with Ctrl+C. The launcher uses ports 8000 and 8501 and exits if either is busy.

## Study workflow

1. In **Documents**, upload a file with extractable text. The default local embedding model downloads on first use. Scanned images without a text layer need OCR first.
2. Open **Tutor chat** from the document, or attach a file using the plus button in the composer. In Normal mode, choose files explicitly for grounded answers. Teacher, Revision and Exam use all indexed files if none are selected.
3. Select a source under a reply to view its indexed page text. Pin or rename a conversation from its sidebar menu.
4. Use **Quizzes** to practice with multiple-choice questions. **Progress** shows completed attempts, recent scores and tracked topic confidence without inventing missing scores.

## Architecture and data

- `app.py` and `ui/`: Streamlit screens, navigation, Python-generated art and the HTTP client.
- `api.py`: FastAPI routes. Browse the [interactive API docs](http://127.0.0.1:8000/docs) while running. `POST /chat` sends newline-delimited JSON text deltas followed by a session receipt or error.
- `tutor/`: Python services for document parsing, LangChain and LangGraph workflows, retrieval, adaptive feedback and quiz grading. SQLite stores the workspace; Qdrant runs in embedded mode by default.
- `tests/`: isolated API, retrieval, quiz and Streamlit navigation tests. Run `python -m pytest -q` with the virtual environment activated. Tests use model doubles, not a live provider.

Keep both services bound to loopback. This is not a shared or authenticated web service. The model provider receives prompts and relevant excerpts when you ask questions or generate quizzes. Choosing OpenRouter embeddings also sends document chunks for embedding. Local embeddings do not make the chat model offline.

Keep `.env`, `adaptive_tutor.db`, `uploads/` and `qdrant_data/` private. Back up these files together while the app is stopped. Existing workspaces can keep their local files in the project root. Run only one FastAPI worker against an embedded index. Restart after changing database or index paths.

## Project origin

Adapted from [agentic_ai_pdf_rag](https://github.com/Shreeyanshjanu/agentic_ai_pdf_rag), based on [adaptive-ai-tutor](https://github.com/Harshit1676/adaptive-ai-tutor). This version separates Streamlit from the study services through FastAPI and replaces the platform-specific launch scripts with one Python entry point.
