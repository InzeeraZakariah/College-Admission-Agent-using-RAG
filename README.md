# 🎓 College Admission Agent using RAG

<img width="1906" height="905" alt="Screenshot 2026-12-08 113557" src="https://github.com/user-attachments/assets/4b12852f-de9f-4ab5-87db-7e07d10804e1" />


An **Agentic RAG (Retrieval-Augmented Generation) chatbot** that answers questions about admissions, fees, scholarships, hostel facilities and FAQs from the college's PDF documents, with source citations. Developed with the help of **IBM Bob**.

| Layer | Technology |
|---|---|
| LLM | IBM Granite (`ibm/granite-4-h-small`) via **watsonx.ai** |
| Vector DB | **ChromaDB** |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers, runs inside the app) |
| Backend | **FastAPI** + Python 3.11 |
| Frontend | Vanilla **HTML / CSS / JavaScript** |
| Development tool | **IBM Bob** (AI development assistant) |
| Deployment | **Render** (Docker web service) |

---

## Features

- **Grounded answers**: the model is instructed to answer from the ingested PDFs and to say when it doesn't know.
- **Source citations**: answers list the document and page, with a details popup.
- **Topic routing**: a keyword router searches the relevant document first, then falls back to a full search.
- **Follow-up aware**: short follow-ups are expanded using the previous question.
- **Conversation history**: recent turns are passed to the model.
- **Auto-ingestion**: PDFs are chunked and embedded on first startup.
- **Mock mode**: runs without watsonx credentials for UI work.
- **Responsive UI**: collapsible sidebar, quick-topic buttons, typing indicator, mobile layout.

---

## Project structure

```
.
├── backend/
│   ├── main.py           # FastAPI app + route handlers
│   ├── rag_agent.py      # RAG orchestrator
│   ├── granite_llm.py    # IBM Granite via watsonx.ai SDK
│   ├── vector_store.py   # ChromaDB wrapper
│   ├── pdf_loader.py     # PDF parsing and chunking
│   ├── ingest.py         # Ingestion script (--force)
│   ├── config.py         # Settings loaded from .env
│   ├── requirements.txt
│   └── .env.example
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
└── .dockerignore
```

> The topic router matches PDF file names. If you rename a PDF, update `TOPIC_MAP` in `rag_agent.py`.

---

## 1. Prerequisites

- Python 3.11+
- IBM Cloud account with a watsonx.ai project and an associated watsonx.ai Runtime service
- GitHub account and Render account
- Docker (optional, for local container testing)

---

## 2. Local development

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Linux / macOS
pip install -r requirements.txt
cp .env.example .env           # Windows: copy .env.example .env
```

Fill in `backend/.env` (no quotes, no spaces around `=`):

```env
WATSONX_API_KEY=your_ibm_cloud_api_key
WATSONX_PROJECT_ID=your_watsonx_project_id
WATSONX_URL=https://eu-de.ml.cloud.ibm.com
GRANITE_MODEL_ID=ibm/granite-4-h-small
```

- **API key:** IBM Cloud → Manage → Access (IAM) → API keys.
- **Project ID:** watsonx project → Manage → General.
- **Region URL:** must match the region of your project and Runtime instance, for example `us-south`, `eu-de`, `eu-gb`, `jp-tok` or `au-syd` in `https://<region>.ml.cloud.ibm.com`.
- **Model ID:** check availability in Prompt Lab for your region.

Start the server:

```bash
python main.py
# or
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open http://localhost:8000. Use this FastAPI page, not `index.html` opened directly.

Re-ingest after changing PDFs, chunking settings or the embedding model:

```bash
python ingest.py            # only if the collection is empty
python ingest.py --force    # wipe and rebuild (stop the server first)
```

---

## 3. How the RAG pipeline works

```mermaid
flowchart TD
    Q[Question + history] --> C[1. Contextualize follow-ups]
    C --> R[2. Route by keyword]
    R --> S[3. Retrieve from ChromaDB]
    S --> F[4. Filter by distance]
    F -->|no relevant chunks| N[Fallback: no information]
    F -->|chunks found| G[5. IBM Granite answers]
    G --> A[Answer + citations]
```

Retrieval retries without the topic filter if too few chunks are found. Chunks with a cosine distance above `0.82` are dropped. Tune these in `rag_agent.py`; chunk size and overlap are in `pdf_loader.py`.

---

## 4. API reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat` | Ask a question |
| `GET` | `/api/health` | Health, model ID and document count |
| `POST` | `/api/ingest?force=true` | Re-ingest PDFs (admin) |
| `GET` | `/api/sources` | List ingested sources |

Swagger UI is at `/docs`.

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"question":"What scholarships are available?","history":[]}'
```

The response contains `answer`, `sources` and `reasoning`. Limits: question up to 2000 characters; history up to 20 messages of 4000 characters each.

---

## 5. Deployment on Render

1. Push the project to GitHub. Do not commit `.env` or `chroma_db/`.
2. In the Render Dashboard, choose **New → Web Service** and connect the repository.
3. Select **Docker** as the language/runtime. Render builds from the `Dockerfile`.
4. Choose a region and an instance type.
5. Add these environment variables:

| Key | Value |
|---|---|
| `WATSONX_API_KEY` | your API key |
| `WATSONX_PROJECT_ID` | your project ID |
| `WATSONX_URL` | your watsonx region URL |
| `GRANITE_MODEL_ID` | `ibm/granite-4-h-small` |
| `ADMIN_KEY` | a long random string |
| `APP_ENV` | `production` |
| `PDF_DATA_DIR` | `/app/data` |
| `CHROMA_PERSIST_DIR` | `/app/chroma_db` |
| `PORT` | the port your Dockerfile's uvicorn command uses (e.g. `8080`) |

6. Set the **Health Check Path** to `/api/health`.
7. Deploy. The app is served at your `https://<service-name>.onrender.com` URL.

With auto-deploy enabled, pushing to the linked branch redeploys the app. Build and runtime logs are under **Logs**.

**Render notes**
- Free instances have 512 MB RAM and spin down after 15 minutes without traffic, so the next request is slow.
- The embedding model may need more than 512 MB. If the service runs out of memory, use a larger instance.
- The filesystem is ephemeral by default, so PDFs are re-ingested after restarts.

---

## 6. Environment variables

| Variable | Default | Description |
|---|---|---|
| `WATSONX_API_KEY` | required | IBM Cloud API key |
| `WATSONX_PROJECT_ID` | required | watsonx.ai project ID |
| `WATSONX_URL` | `https://us-south.ml.cloud.ibm.com` | Regional endpoint |
| `GRANITE_MODEL_ID` | `ibm/granite-3-3-8b-instruct` | Set explicitly |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Embedding model |
| `CHROMA_PERSIST_DIR` | `<backend>/chroma_db` | Storage path |
| `CHROMA_COLLECTION_NAME` | `college_admission_docs` | Collection name |
| `PDF_DATA_DIR` | `<project>/data` | PDF folder |
| `APP_ENV` | `development` | `production` when deployed |
| `LOG_LEVEL` | `INFO` | Log verbosity |
| `ADMIN_KEY` | empty | Protects `/api/ingest`; required outside development |
| `CORS_ORIGINS` | `*` | Allowed origins; restrict in production |

---

## 7. Security

- Never commit API keys. Revoke and replace any exposed key.
- Store secrets in Render environment variables.
- Set `ADMIN_KEY` and restrict `CORS_ORIGINS` to your domain.
- Admin re-ingestion: `curl -X POST "https://YOUR_APP_URL/api/ingest?force=true" -H "X-API-Key: YOUR_ADMIN_KEY"`
- Browser errors are generic, chat input is length-limited and model output is escaped.

---

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `[MOCK – Granite not configured]` | Add the API key and project ID, then restart |
| `403 … not associated with a WML instance` | Associate a Runtime service; match regions |
| `401` invalid API key | Create a new key in the correct account |
| Model not supported | Choose a model available in your region |
| `501 Unsupported method` | Open the page served by FastAPI |
| `style.css` / `app.js` 404 | Reference them as `/static/...` |
| "Something went wrong" | Check server or Render logs for `Chat error` |
| Render reports no open port | Match `PORT` to the Dockerfile and bind to `0.0.0.0` |
| Out of memory on Render | Use a larger instance |
| Frequent "I don't have that information" | Raise the distance threshold or check PDF text |

---

## 9. Notes and limitations

- Mock mode applies only when credentials are missing; wrong credentials return an error.
- Image-only PDFs need OCR before ingestion.
- A plain re-ingest does not remove stale chunks; use `--force`.
- Answers depend on the source PDFs and the model can make mistakes. Confirm fees and deadlines with the admission office.

## Contributors

**Inzeera Z**
