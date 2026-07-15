# POMpil — Autocomplete AI Personal Agent

POMpil is a local-first autonomous AI Personal Agent designed to automate the process of completing online forms (such as Google Forms, Typeform, Microsoft Forms, job/college applications, and surveys). It operates entirely on your local machine to protect your privacy, utilizing **Ollama** with the **Qwen3 30B** model.

## Core Features
1. **Long-Term Memory Engine**: Combines SQLite (for structured profiles) and ChromaDB (for vector semantic search).
2. **Playwright Browser Agent**: Opens pages, detects fields, matches fields with memory, handles uploads, and simulates human typing.
3. **Safety Verification Review**: Generates a pre-submission review showing all filled values and queued files. Never submits without explicit user consent.
4. **Decision Engine**: Combines direct profile mappings, semantic vector searches, and local LLM reasoning (via Qwen3) to resolve answers.
5. **Smart File Selection**: Chooses matching resume files based on job details/keywords (e.g. ML vs. Software).
6. **Dark Glassmorphism Desktop UI**: Futuristic control panel dashboard built with React and Electron.

---

## Prerequisites

1. **Python 3.10+** (tested on 3.13)
2. **Node.js** (LTS version)
3. **Ollama** installed on your local machine:
   - Ensure the Qwen3 30B model is pulled:
     ```bash
     ollama pull qwen3:30b-a3b
     ```
   - Ensure the Ollama server is running (usually automatic, or run `ollama serve`).

---

## Setup & Installation

### 1. Backend Setup
Navigate to the `backend` folder, install requirements, and set up Playwright:
```bash
cd backend
pip install -r requirements.txt
playwright install chromium
```

### 2. Frontend Setup
Navigate to the `frontend` folder and install dependencies:
```bash
cd frontend
npm install
```

---

## Running the Application

### Step 1: Start the Backend Server
From the project root:
```bash
cd backend
python run.py
```
This launches the FastAPI backend at `http://127.0.0.1:8000`. On first startup, it will automatically download the `all-MiniLM-L6-v2` Sentence Transformer embedding model for ChromaDB.

### Step 2: Start the Frontend Desktop App
From the project root:
```bash
cd frontend
npm run electron:dev
```
This compiles the Vite development server and launches Electron to display the POMpil Dashboard UI.

---

## Project Structure
- **`backend/`**:
  - `app/config.py`: App settings and folders configuration.
  - `app/main.py`: FastAPI server startup, websocket setup, CORS, and endpoint aggregation.
  - `app/core/llm_client.py`: Async local Ollama API client.
  - `app/core/embedding_client.py`: Local Sentence Transformer encoder singleton.
  - `app/db/database.py` & `app/db/vector_store.py`: SQLite SQLAlchemy models and ChromaDB clients.
  - `app/modules/`: Individual feature components (Memory, Profile, Browser, Planner, Safety, Files, Knowledge).
- **`frontend/`**:
  - `electron/main.js` & `preload.js`: Main desktop process wrappers.
  - `src/App.jsx` & `src/index.css`: Glassmorphism styles and Router page mapping.
  - `src/pages/`: Page containers (Dashboard, Memory, Documents, Browser, History, Knowledge, Settings, Logs).
  - `src/services/api.js` & `src/services/websocket.js`: API bindings.
