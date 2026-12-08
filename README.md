# College Admission RAG Assistant

An **Agentic RAG (Retrieval-Augmented Generation) chatbot** for college admissions, powered by:

| Layer | Technology |
|---|---|
| LLM | IBM Granite (`ibm/granite-4-h-small`) via **watsonx.ai** |
| Vector DB | **ChromaDB** (persistent, local/container) |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers, runs locally) |
| Backend | **FastAPI** + Python 3.11 |
| Frontend | Vanilla **HTML / CSS / JavaScript** |
| Deployment | **IBM Cloud Code Engine** (Docker container) |

---

## Project Structure

```
.
├── backend/
│   ├── main.py           # FastAPI app + route handlers
│   ├── rag_agent.py      # Agentic RAG orchestrator (Plan→Retrieve→Filter→Answer)
│   ├── granite_llm.py    # IBM Granite via watsonx.ai SDK
│   ├── vector_store.py   # ChromaDB wrapper (embed + search)
│   ├── pdf_loader.py     # PDF parsing & chunking
│   ├── ingest.py         # One-shot ingestion script
│   ├── config.py         # Pydantic settings (loaded from .env)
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
├── manifest.yml          # IBM Cloud Foundry (legacy)
└── ce-deploy.yaml        # IBM Cloud Code Engine
```

---

## 1. Prerequisites

- Python **3.11+**
- An **IBM Cloud account** with a **watsonx.ai** project
- IBM Cloud CLI + Code Engine plugin (for cloud deployment)
- Docker (for container builds)

---

## 2. Local Development

### 2.1 Install dependencies

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

### 2.2 Configure credentials

Create `backend/.env`:

```env
WATSONX_API_KEY=your_ibm_cloud_api_key
WATSONX_PROJECT_ID=your_watsonx_project_id
WATSONX_URL=https://eu-de.ml.cloud.ibm.com
GRANITE_MODEL_ID=ibm/granite-4-h-small
```

**How to get watsonx credentials:**
1. Log in at [cloud.ibm.com](https://cloud.ibm.com)
2. Go to **Manage → Access (IAM) → API keys** → Create key
3. Open [dataplatform.cloud.ibm.com](https://dataplatform.cloud.ibm.com) → Your project → **Manage → General** → copy Project ID
4. Paste both values into `backend/.env`

> **Region note:** Use `eu-de.ml.cloud.ibm.com` for Frankfurt. Use `us-south.ml.cloud.ibm.com` for Dallas.  
> Run `ibmcloud ce application list` to confirm your region.

### 2.3 Start the server

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open **http://localhost:8000** in your browser.  
PDFs are ingested automatically on first startup.

### 2.4 Manual re-ingestion (optional)

```bash
cd backend
python ingest.py
# or via API:
curl -X POST http://localhost:8000/api/ingest?force=true
```

---

## 3. How the Agentic RAG Works

```
User question
      │
      ▼
  [1] ROUTE  — keyword router maps question to topic (fees / scholarship / hostel / admission / faq)
      │
      ▼
  [2] RETRIEVE — filtered vector search in ChromaDB (top-8 chunks, cosine distance)
      │
      ▼
  [3] FILTER — drop chunks with distance > 0.82 (irrelevant noise)
      │
      ▼
  [4] ANSWER — IBM Granite generates answer from ranked context + conversation history
      │
      ▼
  Response
```

---

## 4. API Reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat` | Send a question, get an answer |
| `GET`  | `/api/health` | Liveness probe + doc count |
| `POST` | `/api/ingest?force=true` | Re-trigger PDF ingestion (admin) |
| `GET`  | `/api/sources` | List ingested document sources |

**Chat request body:**
```json
{
  "question": "What courses are available?",
  "history": [
    {"role": "user",      "content": "Tell me about scholarships."},
    {"role": "assistant", "content": "There are merit and need-based…"}
  ]
}
```

**Chat response body:**
```json
{
  "answer": "ABC College offers B.E. CSE, B.Tech AI&DS, B.E. ECE and B.E. Mechanical Engineering.",
  "sources": [{"source": "admission", "page": 2}],
  "reasoning": "Topic sources: ['admission'] | Retrieved 8 chunks. | 7 chunks within distance 0.82."
}
```

---

## 5. IBM Cloud Deployment (Code Engine)

### 5.1 Install CLI tools

```bash
# IBM Cloud CLI
# Download from: https://cloud.ibm.com/docs/cli

# Code Engine plugin
ibmcloud plugin install code-engine

# Container Registry plugin
ibmcloud plugin install container-registry
```

### 5.2 Login & target your region

```bash
ibmcloud login --sso
ibmcloud target -g Default -r eu-de
```

### 5.3 Build & push image to IBM Container Registry

```bash
# Login to registry
ibmcloud cr login
ibmcloud cr region-set eu-de

# Create a namespace (once only)
ibmcloud cr namespace-add my-rag-ns

# Build and push
docker build -t de.icr.io/my-rag-ns/college-admission-rag:latest .
docker push  de.icr.io/my-rag-ns/college-admission-rag:latest
```

### 5.4 Create Code Engine project & secrets

```bash
# Create project (once only)
ibmcloud ce project create --name rag-chatbot
ibmcloud ce project select --name rag-chatbot

# Store watsonx credentials as a secret
ibmcloud ce secret create --name watsonx-secrets \
  --from-literal api_key=YOUR_WATSONX_API_KEY \
  --from-literal project_id=YOUR_WATSONX_PROJECT_ID

# Allow Code Engine to pull from your registry
ibmcloud ce registry create --name icr-secret \
  --server de.icr.io \
  --username iamapikey \
  --password YOUR_IBM_CLOUD_API_KEY
```

### 5.5 Deploy the application

```bash
ibmcloud ce application create \
  --name college-admission-rag \
  --image de.icr.io/my-rag-ns/college-admission-rag:latest \
  --registry-secret icr-secret \
  --port 8080 \
  --cpu 1 \
  --memory 2G \
  --min-scale 0 \
  --max-scale 3 \
  --env WATSONX_API_KEY=YOUR_WATSONX_API_KEY \
  --env WATSONX_PROJECT_ID=YOUR_WATSONX_PROJECT_ID \
  --env WATSONX_URL=https://eu-de.ml.cloud.ibm.com \
  --env GRANITE_MODEL_ID=ibm/granite-4-h-small \
  --env PDF_DATA_DIR=/app/data \
  --env CHROMA_PERSIST_DIR=/app/chroma_db \
  --env APP_ENV=production
```

### 5.6 Get the live URL

```bash
ibmcloud ce application get --name college-admission-rag --output url
```

### 5.7 Update after code changes

```bash
docker build -t de.icr.io/my-rag-ns/college-admission-rag:latest .
docker push  de.icr.io/my-rag-ns/college-admission-rag:latest

ibmcloud ce application update \
  --name college-admission-rag \
  --image de.icr.io/my-rag-ns/college-admission-rag:latest
```

---

## 6. Environment Variables

| Variable | Default | Description |
|---|---|---|
| `WATSONX_API_KEY` | *(required)* | IBM Cloud API key |
| `WATSONX_PROJECT_ID` | *(required)* | watsonx.ai project ID |
| `WATSONX_URL` | `https://eu-de.ml.cloud.ibm.com` | watsonx regional endpoint |
| `GRANITE_MODEL_ID` | `ibm/granite-4-h-small` | Granite model ID |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local sentence-transformer model |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | ChromaDB storage path |
| `CHROMA_COLLECTION_NAME` | `college_admission_docs` | ChromaDB collection name |
| `PDF_DATA_DIR` | `../data` | Path to PDF source files |
| `APP_ENV` | `development` | Set to `production` when deploying |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `ADMIN_KEY` | *(empty)* | Optional key to protect `/api/ingest` |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins |

---

## 7. Notes

- **Mock mode:** if `WATSONX_API_KEY` / `WATSONX_PROJECT_ID` are missing, the app returns mock responses — useful for UI development without watsonx access.
- **ChromaDB in Code Engine:** the default setup uses an ephemeral container filesystem. For production, pre-build the `chroma_db/` directory into the Docker image (already done via `COPY data/` + auto-ingest on startup) or mount IBM Cloud Object Storage.
- **Re-ingestion:** delete the `chroma_db/` directory and restart, or `POST /api/ingest?force=true`.
- **Cold starts:** Code Engine with `--min-scale 0` will have a ~30 s cold start on the first request. Set `--min-scale 1` to keep one instance warm.
