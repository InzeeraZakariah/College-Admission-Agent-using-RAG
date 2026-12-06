<<<<<<< HEAD
# College Admission RAG Assistant

An **Agentic RAG (Retrieval-Augmented Generation) chatbot** for college admissions, powered by:

| Layer | Technology |
|---|---|
| LLM | IBM Granite (`ibm/granite-13b-chat-v2`) via **watsonx.ai** |
| Vector DB | **ChromaDB** (persistent, local/container) |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers, runs locally) |
| Backend | **FastAPI** + Python 3.11 |
| Frontend | Vanilla **HTML / CSS / JavaScript** |
| Deployment | **IBM Cloud** (Code Engine or Cloud Foundry) |

---

## Project Structure

```
.
├── backend/
│   ├── main.py           # FastAPI app + route handlers
│   ├── rag_agent.py      # Agentic RAG orchestrator (Plan→Act→Observe→Answer)
│   ├── granite_llm.py    # IBM Granite via watsonx.ai SDK
│   ├── vector_store.py   # ChromaDB wrapper (embed + search)
│   ├── pdf_loader.py     # PDF parsing & chunking
│   ├── ingest.py         # One-shot ingestion script
│   ├── config.py         # Pydantic settings
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── data/
│   ├── admission.pdf
│   ├── fees.pdf
│   ├── scholarship.pdf
│   ├── hostel.pdf
│   └── faq.pdf
├── Dockerfile
├── .dockerignore
├── manifest.yml          # IBM Cloud Foundry
└── ce-deploy.yaml        # IBM Cloud Code Engine
```

---

## 1. Prerequisites

- Python **3.11+**
- An **IBM Cloud account** with a **watsonx.ai** project
- IBM Cloud CLI (`ibmcloud`) + Code Engine plugin (`ibmcloud plugin install code-engine`)
- Docker (for container builds)

---

## 2. Local Development Setup

### 2.1 Clone & install

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

### 2.2 Configure credentials

```bash
cp .env.example .env
# Edit .env and fill in:
#   WATSONX_API_KEY=<your IBM Cloud API key>
#   WATSONX_PROJECT_ID=<your watsonx project ID>
```

**How to get watsonx credentials:**
1. Log in at [cloud.ibm.com](https://cloud.ibm.com)
2. Go to **Manage → Access (IAM) → API keys** → Create key
3. Open [dataplatform.cloud.ibm.com](https://dataplatform.cloud.ibm.com) → Your project → **Manage → General** → copy Project ID
4. Paste both values into `.env`

### 2.3 Ingest PDFs (optional – auto-runs on first API start)

```bash
cd backend
python ingest.py
```

### 2.4 Start the server

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open **http://localhost:8000** in your browser.  
The frontend is served directly by FastAPI from the `frontend/` directory.

---

## 3. How the Agentic RAG Works

```
User question
      │
      ▼
  [1] PLAN  — classify topic (fees / scholarship / hostel / admission / faq)
      │
      ▼
  [2] ACT   — similarity search in ChromaDB (top-6 chunks)
      │
      ▼
  [3] OBSERVE — re-rank: boost source-matched chunks, filter by cosine distance
      │
      ▼
  [4] ANSWER — Granite generates answer from ranked context + history
      │
      ▼
  Response + source citations
```

---

## 4. API Reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat` | Send a question, get an answer |
| `GET`  | `/api/health` | Liveness probe |
| `GET`  | `/api/ingest?force=true` | Re-trigger PDF ingestion |
| `GET`  | `/api/sources` | List available document sources |

**Chat request body:**
```json
{
  "question": "What are the tuition fees?",
  "history": [
    {"role": "user",      "content": "Tell me about scholarships."},
    {"role": "assistant", "content": "There are merit and need-based…"}
  ]
}
```

---

## 5. IBM Cloud Deployment

### Option A — Code Engine (Recommended, serverless)

```bash
# 1. Login
ibmcloud login --sso
ibmcloud target -g Default

# 2. Build & push image to IBM Container Registry
ibmcloud cr login
ibmcloud cr namespace-add my-rag-ns

docker build -t us.icr.io/my-rag-ns/college-admission-rag:latest .
docker push  us.icr.io/my-rag-ns/college-admission-rag:latest

# 3. Create Code Engine project
ibmcloud ce project create --name rag-chatbot

# 4. Store secrets
ibmcloud ce secret create --name watsonx-secrets \
  --from-literal api_key=YOUR_API_KEY \
  --from-literal project_id=YOUR_PROJECT_ID

# 5. Deploy
ibmcloud ce application create \
  --name college-admission-rag \
  --image us.icr.io/my-rag-ns/college-admission-rag:latest \
  --registry-secret icr-secret \
  --port 8080 \
  --cpu 1 --memory 2G \
  --min-scale 0 --max-scale 3 \
  --env WATSONX_API_KEY=$(ibmcloud ce secret get --name watsonx-secrets -o jsonpath='{.data.api_key}') \
  --env WATSONX_PROJECT_ID=$(ibmcloud ce secret get --name watsonx-secrets -o jsonpath='{.data.project_id}') \
  --env WATSONX_URL=https://us-south.ml.cloud.ibm.com \
  --env GRANITE_MODEL_ID=ibm/granite-13b-chat-v2 \
  --env PDF_DATA_DIR=/app/data \
  --env CHROMA_PERSIST_DIR=/app/chroma_db

# 6. Get the URL
ibmcloud ce application get --name college-admission-rag --output url
```

### Option B — Cloud Foundry

```bash
ibmcloud login --sso
ibmcloud target --cf
# Edit manifest.yml with your credentials, then:
ibmcloud cf push
```

---

## 6. Environment Variables

| Variable | Default | Description |
|---|---|---|
| `WATSONX_API_KEY` | *(required)* | IBM Cloud API key |
| `WATSONX_PROJECT_ID` | *(required)* | watsonx.ai project ID |
| `WATSONX_URL` | `https://us-south.ml.cloud.ibm.com` | watsonx endpoint |
| `GRANITE_MODEL_ID` | `ibm/granite-13b-chat-v2` | Granite model |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local embedding model |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | ChromaDB storage path |
| `PDF_DATA_DIR` | `../data` | Path to PDF files |
| `LOG_LEVEL` | `INFO` | Logging level |

---

## 7. Notes

- **Mock mode**: if `WATSONX_API_KEY` is not set, the app returns mock responses — useful for UI development without watsonx access.
- **Re-ingestion**: delete the `chroma_db/` directory and restart, or call `GET /api/ingest?force=true`.
- **ChromaDB persistence in Code Engine**: the default setup uses an ephemeral container filesystem. For production, mount an IBM Cloud Object Storage bucket or use a managed vector DB.
=======
# College-Admission-Agent-using-RAG
>>>>>>> 8b8546b672e78de9dbffe7ae1d0a5180218bc484
