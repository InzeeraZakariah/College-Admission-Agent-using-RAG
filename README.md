# 🎓 College Admission RAG Assistant

An **Agentic RAG (Retrieval-Augmented Generation) chatbot** that answers questions about admissions, fees, scholarships, hostel facilities and FAQs, using only the college's official PDF documents, with source citations for every answer.

| Layer | Technology |
|---|---|
| LLM | IBM Granite (`ibm/granite-4-h-small` by default) via **watsonx.ai** |
| Vector DB | **ChromaDB** (persistent, local or in-container) |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers, runs locally, no API cost) |
| Backend | **FastAPI** + Python 3.11 |
| Frontend | Vanilla **HTML / CSS / JavaScript** |
| Deployment | **IBM Cloud Code Engine** (Docker container) |

---

## Table of contents

1. [Features](#features)
2. [Project structure](#project-structure)
3. [Prerequisites](#1-prerequisites)
4. [Local development](#2-local-development)
5. [How the RAG pipeline works](#3-how-the-rag-pipeline-works)
6. [API reference](#4-api-reference)
7. [IBM Cloud deployment](#5-ibm-cloud-deployment-code-engine)
8. [Environment variables](#6-environment-variables)
9. [Security](#7-security)
10. [Troubleshooting](#8-troubleshooting)
11. [Notes and limitations](#9-notes-and-limitations)

---

## Features

- **Grounded answers**: responses come only from the ingested PDFs, and the bot says so when it doesn't know.
- **Source citations**: every answer lists the document and page it came from, with a details popup.
- **Topic routing**: a keyword router restricts search to the relevant document (fees, scholarship, hostel, admission, FAQ) before falling back to a full search.
- **Follow-up aware**: short follow-ups such as "what about hostel?" are expanded using the previous question.
- **Conversation history**: the last turns are passed to the model for context.
- **Auto-ingestion**: PDFs are chunked and embedded on first startup.
- **Mock mode**: runs without watsonx credentials, which is useful for UI work.
- **Responsive UI**: collapsible sidebar, quick-topic buttons, typing indicator, mobile layout.

---

## Project structure

```
.
├── backend/
│   ├── main.py           # FastAPI app + route handlers
│   ├── rag_agent.py      # RAG orchestrator (Route → Retrieve → Filter → Answer)
│   ├── granite_llm.py    # IBM Granite via the watsonx.ai SDK
│   ├── vector_store.py   # ChromaDB wrapper (embed, search, list sources)
│   ├── pdf_loader.py     # PDF parsing & line-aware chunking
│   ├── ingest.py         # One-shot ingestion script (supports --force)
│   ├── config.py         # Pydantic settings (loaded from .env)
│   ├── requirements.txt
│   └── .env.example      # Template for your credentials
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

> **File names matter.** The topic router matches on the PDF file name without the extension (`fees`, `scholarship`, `hostel`, `admission`, `faq`). If you rename a PDF, update `TOPIC_MAP` in `rag_agent.py`.

---

## 1. Prerequisites

- Python **3.11+**
- An **IBM Cloud account** with a **watsonx.ai** project that has a **watsonx.ai Runtime** service associated with it
- IBM Cloud CLI + Code Engine plugin (for cloud deployment)
- Docker (for container builds)

---

## 2. Local development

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

Copy the template and fill it in:

```bash
cp .env.example .env     # Windows: copy .env.example .env
```

```env
WATSONX_API_KEY=your_ibm_cloud_api_key
WATSONX_PROJECT_ID=your_watsonx_project_id
WATSONX_URL=https://eu-de.ml.cloud.ibm.com
GRANITE_MODEL_ID=ibm/granite-4-h-small
```

Use no quotes and no spaces around `=`. The file lives in `backend/`, next to `config.py`.

**Where to find each value**

| Value | Where |
|---|---|
| API key | [cloud.ibm.com](https://cloud.ibm.com) → **Manage → Access (IAM) → API keys → Create**. Copy it immediately, it is shown only once. |
| Project ID | Your watsonx project → **Manage → General → Project ID**. |
| Region URL | Must match the region of your watsonx.ai Runtime instance (table below). |
| Model ID | watsonx **Prompt Lab → model dropdown → View all foundation models**. Available models differ by region. |

| Region | `WATSONX_URL` | watsonx site |
|---|---|---|
| Dallas | `https://us-south.ml.cloud.ibm.com` | `dataplatform.cloud.ibm.com` |
| Frankfurt | `https://eu-de.ml.cloud.ibm.com` | `eu-de.dataplatform.cloud.ibm.com` |
| London | `https://eu-gb.ml.cloud.ibm.com` | `eu-gb.dataplatform.cloud.ibm.com` |
| Tokyo | `https://jp-tok.ml.cloud.ibm.com` | `jp-tok.dataplatform.cloud.ibm.com` |
| Sydney | `https://au-syd.ml.cloud.ibm.com` | `au-syd.dataplatform.cloud.ibm.com` |

> **Important:** the Runtime instance, the watsonx project and `WATSONX_URL` must all be in the **same region**. A mismatch causes `403 … not associated with a WML instance`.

You can list the models your region offers (no login needed):

```
https://<region>.ml.cloud.ibm.com/ml/v1/foundation_model_specs?version=2024-06-24&filters=function_text_generation
```

### 2.3 Start the server

```bash
cd backend
python main.py
# or
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open **http://localhost:8000**. PDFs are ingested automatically on first startup.

> Always use the page served by FastAPI. Opening `index.html` from a file or a static server (for example `python -m http.server`) breaks the API calls.

### 2.4 Manual re-ingestion

```bash
cd backend
python ingest.py            # only if the collection is empty
python ingest.py --force    # wipe and rebuild (stop the server first)

# or via the API (while the server is running):
curl -X POST "http://localhost:8000/api/ingest?force=true"
```

Re-ingest whenever you change the PDFs, the chunking settings or `EMBEDDING_MODEL`.

---

## 3. How the RAG pipeline works

```mermaid
flowchart TD
    Q[User question + history] --> C[1. Contextualize<br/>expand short follow-ups]
    C --> R[2. Route<br/>keyword → topic sources]
    R --> S[3. Retrieve<br/>filtered vector search in ChromaDB]
    S --> F[4. Filter<br/>drop chunks above distance threshold]
    F -->|no relevant chunks| N[Fallback: 'I don't have that information']
    F -->|chunks found| G[5. Answer<br/>IBM Granite with context + history]
    G --> A[Answer + source citations]
    N --> A
```

1. **Contextualize**: short follow-ups are combined with the previous user question for retrieval.
2. **Route**: keywords map the question to one or more source documents.
3. **Retrieve**: top-k chunks by cosine distance, restricted to the routed sources, with an unfiltered fallback if too few are found.
4. **Filter**: chunks with a distance above the threshold (default `0.82`) are dropped as noise.
5. **Answer**: Granite answers from the remaining chunks and recent conversation history, and cites sources.

Tunable constants (top-k, distance threshold, topic keywords) are at the top of `rag_agent.py`. Chunk size and overlap are in `pdf_loader.py`.

---

## 4. API reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat` | Send a question, get an answer |
| `GET`  | `/api/health` | Liveness probe, model ID and document count |
| `POST` | `/api/ingest?force=true` | Re-trigger PDF ingestion (admin) |
| `GET`  | `/api/sources` | List ingested document sources |

Interactive docs are available at **`/docs`** (Swagger UI) while the server is running.

**Chat request**
```json
{
  "question": "What courses are available?",
  "history": [
    {"role": "user",      "content": "Tell me about scholarships."},
    {"role": "assistant", "content": "There are merit and need-based…"}
  ]
}
```

Limits: `question` up to 2000 characters, `history` up to 20 messages of 4000 characters each.

**Chat response**
```json
{
  "answer": "ABC College offers B.E. CSE, B.Tech AI&DS, B.E. ECE and B.E. Mechanical Engineering.",
  "sources": [{"source": "admission", "page": 2}],
  "reasoning": "Topic sources: ['admission'] | Retrieved 8 chunks. | 7 chunks within distance 0.82."
}
```

**Admin route (ingest)**
```bash
curl -X POST "https://YOUR_APP_URL/api/ingest?force=true" -H "X-API-Key: YOUR_ADMIN_KEY"
```

**Quick test**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"question":"What scholarships are available?","history":[]}'
```

---

## 5. IBM Cloud deployment (Code Engine)

### 5.1 Install CLI tools

```bash
# IBM Cloud CLI: https://cloud.ibm.com/docs/cli
ibmcloud plugin install code-engine
ibmcloud plugin install container-registry
```

### 5.2 Log in and target your region

```bash
ibmcloud login --sso
ibmcloud target -g Default -r eu-de
ibmcloud target            # confirm account, group and region
```

### 5.3 Build and push the image

```bash
ibmcloud cr login
ibmcloud cr region-set eu-de
ibmcloud cr namespace-add my-rag-ns          # once only

docker build -t de.icr.io/my-rag-ns/college-admission-rag:latest .
docker push  de.icr.io/my-rag-ns/college-admission-rag:latest
```

### 5.4 Create the Code Engine project, secrets and registry access

```bash
ibmcloud ce project create --name rag-chatbot      # once only
ibmcloud ce project select --name rag-chatbot

# Credentials as a secret. The keys become environment variable names.
ibmcloud ce secret create --name watsonx-secrets \
  --from-literal WATSONX_API_KEY=YOUR_WATSONX_API_KEY \
  --from-literal WATSONX_PROJECT_ID=YOUR_WATSONX_PROJECT_ID \
  --from-literal ADMIN_KEY=A_LONG_RANDOM_STRING

# Let Code Engine pull from your registry
ibmcloud ce registry create --name icr-secret \
  --server de.icr.io \
  --username iamapikey \
  --password YOUR_IBM_CLOUD_API_KEY
```

### 5.5 Deploy

```bash
ibmcloud ce application create \
  --name college-admission-rag \
  --image de.icr.io/my-rag-ns/college-admission-rag:latest \
  --registry-secret icr-secret \
  --env-from-secret watsonx-secrets \
  --port 8080 \
  --cpu 1 \
  --memory 2G \
  --min-scale 0 \
  --max-scale 3 \
  --env WATSONX_URL=https://eu-de.ml.cloud.ibm.com \
  --env GRANITE_MODEL_ID=ibm/granite-4-h-small \
  --env PDF_DATA_DIR=/app/data \
  --env CHROMA_PERSIST_DIR=/app/chroma_db \
  --env APP_ENV=production
```

> `--port` must match the port your `Dockerfile` starts uvicorn on. Locally the app uses 8000, so check the `CMD` in your Dockerfile.

Using `--env-from-secret` keeps the API key out of the application's visible configuration.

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

### 5.8 View logs

```bash
ibmcloud ce application logs --name college-admission-rag --follow
```

---

## 6. Environment variables

| Variable | Default | Description |
|---|---|---|
| `WATSONX_API_KEY` | *(required)* | IBM Cloud API key |
| `WATSONX_PROJECT_ID` | *(required)* | watsonx.ai project ID |
| `WATSONX_URL` | `https://us-south.ml.cloud.ibm.com` | watsonx regional endpoint (must match your region) |
| `GRANITE_MODEL_ID` | `ibm/granite-3-3-8b-instruct` | Granite model ID. Set it explicitly; availability varies by region |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local sentence-transformer model |
| `CHROMA_PERSIST_DIR` | `<backend>/chroma_db` | ChromaDB storage path |
| `CHROMA_COLLECTION_NAME` | `college_admission_docs` | ChromaDB collection name |
| `PDF_DATA_DIR` | `<project>/data` | Path to PDF source files |
| `APP_ENV` | `development` | Set to `production` when deploying |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `ADMIN_KEY` | *(empty)* | Protects `POST /api/ingest`. Required when `APP_ENV` is not `development` |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins. Restrict in production |

Settings are read once at startup, so **restart the server after editing `.env`**.

---

## 7. Security

- **Never commit `.env`** or an API key. Add both `.env` and `chroma_db/` to `.gitignore`. If a key is ever exposed, delete it in IBM Cloud (IAM → API keys) and create a new one.
- In production, set `ADMIN_KEY`; without it `/api/ingest` is refused when `APP_ENV` is not `development`.
- Set `CORS_ORIGINS` to your real domain(s) instead of `*`.
- Store credentials in Code Engine secrets (`--env-from-secret`), not as plain `--env` values.
- Error responses to the browser are generic; full details are only in the server logs.
- Chat input is length-limited, and the frontend escapes all model output before rendering.

---

## 8. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Answer starts with `[MOCK – Granite not configured]` | `WATSONX_API_KEY` or `WATSONX_PROJECT_ID` is missing, or `.env` is not in `backend/`. Restart after fixing. |
| `403 … not associated with a WML instance` | The project has no watsonx.ai Runtime service. In the project: **Manage → Services & integrations → Associate service**. Also check that the project, the instance and `WATSONX_URL` are in the same region. |
| `401` / invalid API key | Wrong key, or the key belongs to a different IBM Cloud account. Create a new one. |
| Model not found / not supported | The model ID isn't available in your region, or has been withdrawn. Pick an ID from Prompt Lab. |
| `POST /api/chat … 501 Unsupported method` | The page is served by a static server (such as `python -m http.server`), not FastAPI. Open `http://localhost:8000`. |
| `/static/app.js` or `style.css` returns 404 | `index.html` must reference `/static/style.css` and `/static/app.js`. |
| Chat returns "Something went wrong" | The real error is in the server terminal (look for `Chat error` and the traceback). |
| Cannot create a Lite watsonx.ai Runtime | Only one Lite instance is allowed per resource group. Reuse the existing instance, or check **Resource reclamations** for a deleted one. |
| Answers ignore the PDFs or cut off mid-word | Delete `chroma_db/` and re-ingest after changing the chunker. |
| Bot often says "I don't have that information" | Raise the distance threshold in `rag_agent.py`, or check that the PDFs contain extractable text (scanned PDFs need OCR). |

---

## 9. Notes and limitations

- **Mock mode:** if credentials are missing, the app returns the top retrieved passage prefixed with `[MOCK]`. If credentials are set but wrong, the app returns an error instead of silently mocking.
- **ChromaDB on Code Engine:** the container filesystem is ephemeral. The default setup re-ingests the PDFs on each cold start. For larger or changing data, mount IBM Cloud Object Storage or use a managed vector database.
- **Scanned PDFs:** text extraction needs real text in the PDF. Image-only PDFs need OCR first.
- **Re-ingestion:** use `python ingest.py --force` or `POST /api/ingest?force=true`. A plain re-ingest does not remove stale chunks.
- **Cold starts:** with `--min-scale 0` the first request after idle takes about 30 seconds (the embedding model loads). Use `--min-scale 1` to keep one instance warm.
- **Scope:** answers are only as accurate as the source PDFs. Verify important details (fees, deadlines) with the admission office.


## Contributors
**Inzeera Z**
