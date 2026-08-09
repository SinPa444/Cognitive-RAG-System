"""FastAPI application for collection management, uploads, chat, and RSS ingestion."""

import hmac
import json
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from cognitive_rag import __version__
from cognitive_rag.config import Settings, get_settings
from cognitive_rag.exceptions import (
    CognitiveRAGError,
    ConfigurationError,
    ConflictError,
    IngestionError,
    NotFoundError,
    OptionalDependencyError,
    UnsupportedDocumentType,
)
from cognitive_rag.loaders import DocumentLoader
from cognitive_rag.providers import provider_catalog
from cognitive_rag.rag import AnswerResult, IngestionOutcome, RAGService
from cognitive_rag.repository import CollectionRecord, DocumentRecord
from cognitive_rag.rss import RSSIngestor
from cognitive_rag.schemas import (
    BatchIngestionResponse,
    ChatRequest,
    ChatResponse,
    CollectionCreateRequest,
    CollectionResponse,
    DocumentResponse,
    ErrorResponse,
    HealthResponse,
    HistoryMessageResponse,
    IngestionResponse,
    ProviderInfo,
    RSSIngestRequest,
    RSSIngestResponse,
    SourceResponse,
    UploadFailure,
)
from cognitive_rag.utils import safe_filename, validate_identifier

logger = logging.getLogger(__name__)


def _collection_response(record: CollectionRecord) -> CollectionResponse:
    return CollectionResponse(
        id=record.id,
        name=record.name,
        description=record.description,
        owner_id=record.owner_id,
        embedding_fingerprint=record.embedding_fingerprint,
        document_count=record.document_count,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _document_response(record: DocumentRecord) -> DocumentResponse:
    return DocumentResponse(
        id=record.id,
        collection_id=record.collection_id,
        filename=record.filename,
        mime_type=record.mime_type,
        source_type=record.source_type,
        source_url=record.source_url,
        content_hash=record.content_hash,
        chunk_count=record.chunk_count,
        status=record.status,
        created_at=record.created_at,
        error_message=record.error_message,
    )


def _ingestion_response(outcome: IngestionOutcome) -> IngestionResponse:
    return IngestionResponse(
        document=_document_response(outcome.document),
        duplicate=outcome.duplicate,
        message=outcome.message,
    )


def _source_response(source: dict[str, object]) -> SourceResponse:
    # Internal source objects retain full chunk content only long enough to build the
    # LLM prompt; the HTTP contract exposes a bounded preview instead.
    return SourceResponse(
        label=str(source["label"]),
        document_id=str(source["document_id"]),
        filename=str(source["filename"]),
        chunk_index=int(source["chunk_index"]),
        score=float(source["score"]) if source.get("score") is not None else None,
        page=int(source["page"]) if source.get("page") is not None else None,
        source_url=str(source["source_url"]) if source.get("source_url") else None,
        preview=str(source["preview"]),
    )


def _chat_response(result: AnswerResult) -> ChatResponse:
    return ChatResponse(
        answer=result.answer,
        conversation_id=result.conversation_id,
        collection_id=result.collection_id,
        provider=result.provider,
        model=result.model,
        sources=[_source_response(source) for source in result.sources],
    )


def _error_status(exc: CognitiveRAGError) -> int:
    if isinstance(exc, NotFoundError):
        return status.HTTP_404_NOT_FOUND
    if isinstance(exc, ConflictError):
        return status.HTTP_409_CONFLICT
    if isinstance(exc, UnsupportedDocumentType):
        return status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    if isinstance(exc, OptionalDependencyError):
        return status.HTTP_503_SERVICE_UNAVAILABLE
    if isinstance(exc, ConfigurationError):
        return status.HTTP_422_UNPROCESSABLE_ENTITY
    if isinstance(exc, IngestionError):
        return status.HTTP_422_UNPROCESSABLE_ENTITY
    return status.HTTP_400_BAD_REQUEST


def create_app(
    settings: Settings | None = None,
    *,
    service_factory: Callable[[Settings], RAGService] = RAGService,
) -> FastAPI:
    """Create an application instance; injectable factory keeps integration tests fast."""
    runtime_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.service = service_factory(runtime_settings)
        logger.info("Cognitive RAG started (environment=%s)", runtime_settings.environment)
        yield
        logger.info("Cognitive RAG stopped")

    app = FastAPI(
        title="Cognitive RAG API",
        version=__version__,
        description=(
            "Document-grounded chat with persistent LangChain message history, source citations, "
            "multi-provider LLMs, and RSS ingestion."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(runtime_settings.cors_origins),
        allow_credentials=bool(runtime_settings.api_key),
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key", "X-User-ID", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID", uuid.uuid4().hex)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(CognitiveRAGError)
    async def cognitive_rag_error_handler(_: Request, exc: CognitiveRAGError) -> JSONResponse:
        logger.info("Domain error: %s", exc)
        return JSONResponse(
            status_code=_error_status(exc),
            content=ErrorResponse(detail=str(exc), code=exc.__class__.__name__).model_dump(),
        )

    def get_service(request: Request) -> RAGService:
        return request.app.state.service

    async def require_api_key(
        x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    ) -> None:
        expected = runtime_settings.secret_value("api_key")
        if expected and (not x_api_key or not hmac.compare_digest(x_api_key, expected)):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key."
            )

    def current_user(
        x_user_id: Annotated[str | None, Header(alias="X-User-ID")] = None,
    ) -> str:
        if not x_user_id:
            if runtime_settings.require_user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="X-User-ID header is required."
                )
            return "demo"
        try:
            return validate_identifier(x_user_id, "X-User-ID")
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

    protected = [Depends(require_api_key)]

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        """Send a browser opening the service root to the interactive API docs."""
        return RedirectResponse(url="/docs")

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            version=__version__,
            environment=runtime_settings.environment,
        )

    @app.get(
        "/v1/providers", response_model=list[ProviderInfo], dependencies=protected, tags=["system"]
    )
    async def providers() -> list[ProviderInfo]:
        return [ProviderInfo(**item) for item in provider_catalog(runtime_settings)]

    @app.get("/v1/capabilities/documents", dependencies=protected, tags=["system"])
    async def document_capabilities() -> dict[str, list[str]]:
        return DocumentLoader.capability_summary()

    @app.post(
        "/v1/collections",
        response_model=CollectionResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=protected,
        tags=["collections"],
    )
    async def create_collection(
        payload: CollectionCreateRequest,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> CollectionResponse:
        record = await run_in_threadpool(
            service.create_collection,
            user_id=user_id,
            name=payload.name,
            description=payload.description,
        )
        return _collection_response(record)

    @app.get(
        "/v1/collections",
        response_model=list[CollectionResponse],
        dependencies=protected,
        tags=["collections"],
    )
    async def list_collections(
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> list[CollectionResponse]:
        records = await run_in_threadpool(service.list_collections, user_id=user_id)
        return [_collection_response(record) for record in records]

    @app.delete(
        "/v1/collections/{collection_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=protected,
        tags=["collections"],
    )
    async def delete_collection(
        collection_id: str,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> None:
        await run_in_threadpool(
            service.delete_collection, user_id=user_id, collection_id=collection_id
        )

    @app.get(
        "/v1/collections/{collection_id}/documents",
        response_model=list[DocumentResponse],
        dependencies=protected,
        tags=["documents"],
    )
    async def list_documents(
        collection_id: str,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> list[DocumentResponse]:
        records = await run_in_threadpool(
            service.list_documents, user_id=user_id, collection_id=collection_id
        )
        return [_document_response(record) for record in records]

    @app.post(
        "/v1/collections/{collection_id}/documents",
        response_model=BatchIngestionResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=protected,
        tags=["documents"],
    )
    async def upload_documents(
        collection_id: str,
        files: Annotated[list[UploadFile], File(description="One or more documents to ingest")],
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> BatchIngestionResponse:
        # Verify ownership before any data is written to a tenant directory.
        await run_in_threadpool(
            service.get_collection, user_id=user_id, collection_id=collection_id
        )
        results: list[IngestionResponse] = []
        failures: list[UploadFailure] = []
        for upload in files:
            filename = safe_filename(upload.filename or "upload")
            target = service.managed_upload_path(
                user_id=user_id, collection_id=collection_id, filename=filename
            )
            try:
                await _save_upload(upload, target, runtime_settings.max_upload_bytes)
                outcome = await run_in_threadpool(
                    service.ingest_file,
                    user_id=user_id,
                    collection_id=collection_id,
                    path=target,
                    original_filename=filename,
                    mime_type=upload.content_type,
                )
                if outcome.duplicate:
                    target.unlink(missing_ok=True)
                results.append(_ingestion_response(outcome))
            except Exception as exc:
                target.unlink(missing_ok=True)
                logger.info("Upload failed for %s: %s", filename, exc)
                failures.append(UploadFailure(filename=filename, detail=str(exc)))
            finally:
                await upload.close()
        return BatchIngestionResponse(results=results, failures=failures)

    @app.delete(
        "/v1/documents/{document_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=protected,
        tags=["documents"],
    )
    async def delete_document(
        document_id: str,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> None:
        await run_in_threadpool(service.delete_document, user_id=user_id, document_id=document_id)

    @app.post("/v1/chat", response_model=ChatResponse, dependencies=protected, tags=["chat"])
    async def chat(
        payload: ChatRequest,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> ChatResponse:
        override = payload.model_override
        result = await run_in_threadpool(
            service.answer,
            user_id=user_id,
            collection_id=payload.collection_id,
            conversation_id=payload.conversation_id,
            question=payload.question,
            provider=override.provider if override else None,
            model=override.model if override else None,
        )
        return _chat_response(result)

    @app.post("/v1/chat/stream", dependencies=protected, tags=["chat"])
    async def stream_chat(
        payload: ChatRequest,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> StreamingResponse:
        override = payload.model_override
        # Fail with a normal HTTP status on tenant/collection errors before opening
        # an SSE connection; model/network errors are sent as an SSE error event.
        await run_in_threadpool(
            service.get_collection, user_id=user_id, collection_id=payload.collection_id
        )

        def generate():  # type: ignore[no-untyped-def]
            try:
                for event in service.stream_answer(
                    user_id=user_id,
                    collection_id=payload.collection_id,
                    conversation_id=payload.conversation_id,
                    question=payload.question,
                    provider=override.provider if override else None,
                    model=override.model if override else None,
                ):
                    yield _sse(event["event"], event["data"])
            except Exception as exc:
                logger.info("Streaming chat failed: %s", exc)
                yield _sse("error", {"detail": str(exc), "code": exc.__class__.__name__})

        return StreamingResponse(
            generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
        )

    @app.get(
        "/v1/collections/{collection_id}/conversations/{conversation_id}",
        response_model=list[HistoryMessageResponse],
        dependencies=protected,
        tags=["chat"],
    )
    async def history(
        collection_id: str,
        conversation_id: str,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> list[HistoryMessageResponse]:
        try:
            validate_identifier(conversation_id, "conversation_id")
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        messages = await run_in_threadpool(
            service.list_history,
            user_id=user_id,
            collection_id=collection_id,
            conversation_id=conversation_id,
        )
        return [HistoryMessageResponse(**message) for message in messages]

    @app.delete(
        "/v1/collections/{collection_id}/conversations/{conversation_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=protected,
        tags=["chat"],
    )
    async def clear_history(
        collection_id: str,
        conversation_id: str,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> None:
        try:
            validate_identifier(conversation_id, "conversation_id")
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        await run_in_threadpool(
            service.clear_history,
            user_id=user_id,
            collection_id=collection_id,
            conversation_id=conversation_id,
        )

    @app.post(
        "/v1/collections/{collection_id}/rss/ingest",
        response_model=RSSIngestResponse,
        dependencies=protected,
        tags=["rss"],
    )
    async def ingest_rss(
        collection_id: str,
        payload: RSSIngestRequest,
        user_id: Annotated[str, Depends(current_user)],
        service: Annotated[RAGService, Depends(get_service)],
    ) -> RSSIngestResponse:
        ingestor = RSSIngestor(runtime_settings, service)
        result = await run_in_threadpool(
            ingestor.ingest,
            user_id=user_id,
            collection_id=collection_id,
            feed_url=payload.feed_url,
            max_entries=payload.max_entries,
        )
        return RSSIngestResponse(
            feed_url=result.feed_url,
            discovered=result.discovered,
            indexed=result.indexed,
            duplicates=result.duplicates,
            failures=result.failures,
        )

    return app


async def _save_upload(upload: UploadFile, target: Path, max_bytes: int) -> None:
    """Stream an UploadFile to managed storage while enforcing a hard byte limit."""
    target.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    try:
        with target.open("wb") as destination:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise IngestionError(
                        f"Upload exceeds the {max_bytes // (1024 * 1024)} MB limit."
                    )
                destination.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def _sse(event: str, data: object) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


app = create_app()
