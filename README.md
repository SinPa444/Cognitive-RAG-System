<div align="center">

# 🧠 Cognitive RAG
### Source-cited document chat · Native LangChain memory · Local & cloud LLMs · RSS intelligence

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](#quick-start)
[![LangChain](https://img.shields.io/badge/LangChain-LCEL-1C3C3C?style=for-the-badge&logo=chainlink&logoColor=white)](#memory-architecture)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?style=for-the-badge&logo=fastapi&logoColor=white)](#api-at-a-glance)
[![Ollama](https://img.shields.io/badge/Ollama-Local_LLM-000000?style=for-the-badge&logo=ollama&logoColor=white)](#models-and-providers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

**A production-oriented RAG service that turns uploaded documents and RSS articles into isolated, cited conversations — in Persian, English, and multilingual workflows.**

[Quick start](#quick-start) · [Architecture](#architecture) · [Providers](#models-and-providers) · [Documents](#document-support) · [API](#api-at-a-glance) · [امنیت](#security-and-operations)

</div>

---

## چرا این نسخه متفاوت است؟

نسخه‌ی اولیه یک اسکریپت CLI با مسیرهای hard-code، فقط CSV، یک مدل Ollama و حافظه‌ی دست‌نویس بود. این بازطراحی آن را به یک پروژه‌ی قابل ارائه در رزومه تبدیل می‌کند:

- **حافظه‌ی استاندارد LangChain:** `RunnableWithMessageHistory` + `SQLChatMessageHistory`؛ بدون `deque`، JSON history یا heuristic دست‌نویس.
- **مدل‌محور و قابل تعویض:** Ollama، Hugging Face محلی، OpenAI، Azure OpenAI، Anthropic، Gemini، Groq، Mistral و هر endpoint سازگار با OpenAI مثل **LM Studio / vLLM / llama.cpp / LocalAI**.
- **Ingestion واقعی، نه فقط CSV:** PDF، Word، PowerPoint، Excel، CSV/TSV، Markdown/Text، HTML/XML، JSON/JSONL/YAML، ایمیل، RTF، ZIP و fallback اختیاری برای legacy/OCR.
- **API-first:** FastAPI با OpenAPI/Swagger، streaming SSE، CLI حرفه‌ای و Docker Compose.
- **RAG قابل اعتمادتر:** chunking چندزبانه، Chroma persistence، source provenance، citation labels، حذف سطح سند، deduplication و جلوگیری از مخلوط‌شدن فضای embedding.
- **Multi-tenant by design:** collection، سند و conversation همگی به `X-User-ID` scope می‌شوند؛ هر collection فضای برداری مستقل دارد.
- **RSS ایمن‌تر:** dedupe با URL canonical، استخراج متن مقاله، محدودیت حجم/timeout و جلوگیری از SSRF به شبکه‌های private در حالت پیش‌فرض.

> پاسخ مدل همراه metadata منبع برگردانده می‌شود و prompt آن را مجبور می‌کند ادعاهای داکیومنتی را با `[S1]`، `[S2]` و… ارجاع دهد. مانند هر RAG دیگری، citation را باید در UI/فرآیند انسانی بررسی کنید.

---

## Architecture

```mermaid
flowchart LR
    Client[CLI / Web Client / API Consumer] --> API[FastAPI + SSE]
    API --> Service[RAG Service]

    Upload[Upload / RSS] --> Loader[Format-aware loaders]
    Loader --> Splitter[Multilingual chunker]
    Splitter --> Chroma[(Chroma vector store)]
    Service --> Chroma

    Service --> Prompt[LCEL prompt + cited context]
    Prompt --> History[RunnableWithMessageHistory]
    History --> SQL[(LangChain SQLChatMessageHistory)]
    Prompt --> Provider{LLM provider}
    Provider --> Local[Ollama / HF local / LM Studio]
    Provider --> Cloud[OpenAI / Claude / Gemini / Groq / Mistral]

    Service --> Metadata[(SQLite metadata & provenance)]
```

### جریان پاسخ

1. API ownership collection را بررسی می‌کند.
2. query با embedding همان collection در Chroma جست‌وجو می‌شود.
3. context دارای label و metadata منبع ساخته می‌شود.
4. `RunnableWithMessageHistory` تاریخچه‌ی session را از `SQLChatMessageHistory` می‌خواند/می‌نویسد.
5. LCEL prompt + مدل منتخب جواب را تولید می‌کند.
6. answer و source previewها به‌صورت JSON یا token stream (SSE) بازگردانده می‌شوند.

---

## Quick start

### 1) پیش‌نیازها

- Python **3.10+**
- برای اجرای کاملاً local: [Ollama](https://ollama.com/)
- Docker (اختیاری)

```bash
git clone https://github.com/SinPa444/Cognitive-RAG-System.git
cd Cognitive-RAG-System

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install --upgrade pip

# Full local stack: Chroma + common documents + RSS + Ollama + local HF embeddings + dev tools
pip install -e ".[vector,documents,rss,ollama,local-hf,dev]"

cp .env.example .env
```

### 2) مدل local را آماده کنید

```bash
ollama serve                             # اگر سرویس Ollama از قبل اجرا نیست
ollama pull qwen2.5:7b-instruct
```

تنظیم پیش‌فرض embedding محلی `intfloat/multilingual-e5-base` است و در نخستین ingestion از Hugging Face دانلود می‌شود. اگر همه‌چیز باید از Ollama باشد، در `.env` بگذارید:

```dotenv
COGNITIVE_RAG_EMBEDDING_PROVIDER=ollama
COGNITIVE_RAG_EMBEDDING_MODEL=nomic-embed-text
```

و سپس:

```bash
ollama pull nomic-embed-text
```

### 3) سرویس را اجرا کنید

```bash
cognitive-rag serve --reload
# یا
uvicorn cognitive_rag.api:app --host 0.0.0.0 --port 8000 --reload
```

- Swagger UI: <http://localhost:8000/docs>
- OpenAPI JSON: <http://localhost:8000/openapi.json>
- Health: <http://localhost:8000/health>

---

## Models and providers

پیکربندی از `.env` و متغیرهای `COGNITIVE_RAG_*` خوانده می‌شود؛ هیچ API key یا مسیر شخصی در کد نیست.

| `COGNITIVE_RAG_LLM_PROVIDER` | نوع | extra موردنیاز | نمونه کاربرد |
|---|---|---:|---|
| `ollama` | Local | `.[ollama]` | `qwen2.5:7b-instruct`, Llama, Gemma, Dorna در Ollama |
| `huggingface_local` | Local in-process | `.[local-hf]` | مدل Transformers از disk/Hugging Face |
| `openai_compatible` | Local / gateway | `.[openai]` | LM Studio، vLLM، llama.cpp server، LocalAI، OpenRouter |
| `openai` | Hosted API | `.[openai]` | GPT family |
| `azure_openai` | Hosted API | `.[openai]` | Azure deployment |
| `anthropic` | Hosted API | `.[anthropic]` | Claude |
| `google` | Hosted API | `.[google]` | Gemini |
| `groq` | Hosted API | `.[groq]` | low-latency inference |
| `mistral` | Hosted API | `.[mistral]` | Mistral models |

### نمونه: LM Studio یا vLLM

```dotenv
COGNITIVE_RAG_LLM_PROVIDER=openai_compatible
COGNITIVE_RAG_LLM_MODEL=Qwen2.5-7B-Instruct-GGUF
COGNITIVE_RAG_OPENAI_BASE_URL=http://localhost:1234/v1
# در صورت نیاز runtime محلی:
# COGNITIVE_RAG_OPENAI_API_KEY=not-needed
```

### نمونه: OpenAI

```dotenv
COGNITIVE_RAG_LLM_PROVIDER=openai
COGNITIVE_RAG_LLM_MODEL=gpt-4.1-mini
COGNITIVE_RAG_OPENAI_API_KEY=...
COGNITIVE_RAG_EMBEDDING_PROVIDER=openai
COGNITIVE_RAG_EMBEDDING_MODEL=text-embedding-3-small
```

> embedding model بخشی از هویت collection است. برای جلوگیری از retrieval خراب، سرویس اجازه نمی‌دهد collectionی که با embedding متفاوت ساخته شده با تنظیم جدید query شود؛ آن را با تنظیم قبلی باز کنید یا collection جدید بسازید/re-index کنید.

---

## Document support

| دسته | native loader | توضیح |
|---|---|---|
| متن و کد | TXT, MD, RST, LOG, PY, JS/TS, Java, Go, Rust, SQL, Shell, TOML/INI | encoding detection و متن Unicode/Persian |
| اسناد | PDF, DOCX, PPTX, RTF, EML | page/slide metadata در صورت امکان |
| داده | CSV, TSV, XLSX, XLS, XLSM, XLSB, ODS | هر row به document provenance‌دار تبدیل می‌شود |
| وب/ساخت‌یافته | HTML, XML, JSON, JSONL, YAML | record-level metadata |
| آرشیو | ZIP | path traversal، تعداد فایل و uncompressed-size limit کنترل می‌شود |
| legacy/OCR | DOC, PPT, ODT, EPUB, PNG/JPG/TIFF/WebP | با `pip install -e ".[unstructured]"`؛ نیازمندی‌های OCR/OS آن ابزار جداست |

برای مشاهده‌ی capabilityهای محیط خود:

```bash
cognitive-rag capabilities
# یا GET /v1/capabilities/documents
```

به‌جای ادعای غیرواقعی «هر فایل باینری»، pipeline برای فرمت‌های رایج parser مشخص دارد و برای فرمت‌های legacy/OCR fallback اختیاری و پیام نصب واضح ارائه می‌کند. نوع فایل مجاز و سقف upload نیز از config قابل کنترل است.

---

## Memory architecture

این پروژه عمداً `memory_manager.py` دست‌نویس قدیمی را حذف می‌کند.

```python
base_chain = prompt | chat_model
chain = RunnableWithMessageHistory(
    base_chain,
    get_session_history=SQLChatMessageHistory(...),
    input_messages_key="question",
    history_messages_key="history",
)
```

- **Persistence:** `langchain_community.chat_message_histories.SQLChatMessageHistory` در SQLite.
- **Session isolation:** کلید opaque از `user_id + collection_id + conversation_id` ساخته می‌شود.
- **Context window:** `MessagesPlaceholder(n_messages=COGNITIVE_RAG_MEMORY_WINDOW_MESSAGES)` فقط تعداد امنی از پیام‌های اخیر را وارد prompt می‌کند؛ کل history همچنان persistent و قابل مشاهده/پاک‌سازی است.
- **No homemade memory:** نه `deque`، نه فایل JSON history، نه FAISS memory جداگانه و نه heuristic «مهم بودن» وجود دارد.

این رویکرد با LCEL مدرن LangChain سازگار است و lifecycle پیام‌ها را خود LangChain مدیریت می‌کند.

---

## API at a glance

در حالت development کاربر پیش‌فرض `demo` است. در production این دو تنظیم را فعال کنید:

```dotenv
COGNITIVE_RAG_REQUIRE_USER_ID=true
COGNITIVE_RAG_API_KEY=a-long-random-secret
```

سپس headerهای زیر را برای endpointهای `/v1/*` ارسال کنید:

```bash
export API_KEY='a-long-random-secret'
export USER_ID='sina'
-H "X-API-Key: $API_KEY" -H "X-User-ID: $USER_ID"
```

### ساخت collection و upload

```bash
COLLECTION_ID=$(curl -sS -X POST http://localhost:8000/v1/collections \
  -H 'Content-Type: application/json' \
  -H 'X-User-ID: sina' \
  -d '{"name":"company-handbook","description":"Internal policies"}' | jq -r .id)

curl -sS -X POST "http://localhost:8000/v1/collections/$COLLECTION_ID/documents" \
  -H 'X-User-ID: sina' \
  -F 'files=@./handbook.pdf' \
  -F 'files=@./faq.docx'
```

### chat با citation و memory

```bash
curl -sS -X POST http://localhost:8000/v1/chat \
  -H 'Content-Type: application/json' \
  -H 'X-User-ID: sina' \
  -d "{
    \"collection_id\": \"$COLLECTION_ID\",
    \"conversation_id\": \"onboarding-01\",
    \"question\": \"مرخصی سالانه چند روز است؟\"
  }"
```

نمونه response:

```json
{
  "answer": "طبق آیین‌نامه، کارکنان ... [S1]",
  "conversation_id": "onboarding-01",
  "provider": "ollama",
  "model": "qwen2.5:7b-instruct",
  "sources": [
    {
      "label": "S1",
      "filename": "handbook.pdf",
      "page": 12,
      "chunk_index": 4,
      "score": 0.87,
      "preview": "..."
    }
  ]
}
```

### streaming و RSS

```bash
# SSE tokens: metadata -> token* -> done
curl -N -X POST http://localhost:8000/v1/chat/stream \
  -H 'Content-Type: application/json' -H 'X-User-ID: sina' \
  -d "{\"collection_id\":\"$COLLECTION_ID\",\"question\":\"خلاصه کن\"}"

curl -X POST "http://localhost:8000/v1/collections/$COLLECTION_ID/rss/ingest" \
  -H 'Content-Type: application/json' -H 'X-User-ID: sina' \
  -d '{"feed_url":"https://www.zoomit.ir/feed/","max_entries":10}'
```

Endpointهای اصلی:

| Method | Endpoint | کاربرد |
|---|---|---|
| `GET` | `/health` | liveness check |
| `GET` | `/v1/providers` | providerهای قابل پیکربندی |
| `POST/GET/DELETE` | `/v1/collections` | lifecycle collection |
| `POST/GET` | `/v1/collections/{id}/documents` | multi-file upload و list |
| `DELETE` | `/v1/documents/{id}` | حذف document و vectorهای آن |
| `POST` | `/v1/chat` / `/v1/chat/stream` | پاسخ JSON / SSE |
| `GET/DELETE` | `/v1/collections/{id}/conversations/{session}` | مشاهده/پاک‌سازی LangChain history |
| `POST` | `/v1/collections/{id}/rss/ingest` | ingest یک RSS feed |

---

## CLI

```bash
cognitive-rag create-collection company-handbook --user sina
cognitive-rag collections --user sina
cognitive-rag ingest ./handbook.pdf --collection company-handbook --user sina
cognitive-rag documents --collection company-handbook --user sina
cognitive-rag chat --collection company-handbook --user sina --conversation onboarding-01
cognitive-rag rss-ingest https://www.zoomit.ir/feed/ --collection company-handbook --user sina
# Long-running, coalescing monitor (suitable for a worker/container/cron replacement):
cognitive-rag rss-watch https://www.zoomit.ir/feed/ --collection company-handbook --user sina --interval-minutes 15
```

در chat از `/history`، `/clear` و `/exit` استفاده کنید.

---

## Docker

```bash
export COGNITIVE_RAG_API_KEY="$(openssl rand -hex 32)"
docker compose up --build -d

# بار اول، modelها را داخل Ollama container دانلود کنید:
docker compose exec ollama ollama pull qwen2.5:7b-instruct
docker compose exec ollama ollama pull nomic-embed-text
```

Compose برای image سبک‌تر از embeddingهای Ollama استفاده می‌کند و state را در volumeهای `rag_data` و `ollama_data` نگه می‌دارد.

---

## Security and operations

- `.env`، SQLiteها، Chroma و uploadها در `.gitignore` هستند؛ کلید یا document واقعی commit نکنید.
- `X-User-ID` یک **tenant scope** است، نه authentication کامل. در production آن را از JWT/OIDC gateway یا identity provider مورد اعتماد استخراج کنید، `REQUIRE_USER_ID=true` و `API_KEY`/reverse-proxy auth را فعال کنید.
- API key با `hmac.compare_digest` مقایسه می‌شود.
- filename sanitization، extension allowlist، hard byte limit، ZIP traversal/size limits و ownership checks پیاده‌سازی شده‌اند.
- RSS پیش از هر request و هر redirect hostname را resolve می‌کند و localhost/private/link-local/reserved addressها را به‌صورت پیش‌فرض رد می‌کند؛ فقط در محیط تست با `COGNITIVE_RAG_RSS_ALLOW_PRIVATE_HOSTS=true` تغییر دهید.
- Chroma collectionها با metadata SQLite و vector IDهای stable مدیریت می‌شوند؛ حذف document، vectorهای همان document را حذف می‌کند.
- برای production بزرگ‌تر، SQLite/Chroma محلی را با Postgres + managed vector DB، queue worker، object storage، auth واقعی، rate limit و observability مرکزی جایگزین کنید.

---

## Development quality

```bash
make install-local
make lint
make test
```

ساختار پروژه:

```text
src/cognitive_rag/
  api.py          # FastAPI, SSE, auth boundary, OpenAPI
  rag.py          # collection/document/chat application service
  history.py      # RunnableWithMessageHistory + SQLChatMessageHistory
  providers.py    # lazy multi-provider LLM/embedding factories
  loaders.py      # safe format-aware document ingestion
  index.py        # Chroma indexing, retrieval, provenance
  repository.py   # SQLite collection/document/vector metadata
  rss.py          # safe RSS/article ingestion
  cli.py          # Typer operator CLI
```

CI configuration and automated tests live under `.github/workflows/` and `tests/`.

---

## Migration from the original prototype

| قدیم | جدید |
|---|---|
| `MemoryManager` با `deque` + JSON + FAISS | native LangChain `RunnableWithMessageHistory` + persistent SQL history |
| فقط CSV در folder محلی | API/CLI upload با loader registry و provenance |
| pathهای `/home/...` در `config.py` | typed `Settings` و `.env` portable |
| فقط `OllamaLLM` | factory برای local/API providers و embeddings مستقل |
| dataset switching دستی | collection lifecycle + isolated vector collection |
| RSS scheduler در UI process | ingestor قابل فراخوانی از API/CLI/cron/worker |
| پاسخ بدون source response | citation labels و source metadata |

---

## Roadmap

- [ ] JWT/OIDC integration and role-based collection sharing
- [ ] async ingestion jobs + Celery/Redis or managed queue
- [ ] hybrid (BM25 + vector) retrieval and reranking
- [ ] evaluation dataset, RAGAS/LangSmith tracing, feedback loop
- [ ] web dashboard with upload/progress/citation viewer
- [ ] Postgres + S3 + managed vector-store deployment profile

## License

Released under the [MIT License](LICENSE). See [SECURITY.md](SECURITY.md) for responsible disclosure and deployment guidance.
