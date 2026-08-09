"""Operator-friendly CLI for local development, ingestion, chat, and RSS jobs."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from cognitive_rag.config import get_settings
from cognitive_rag.exceptions import NotFoundError
from cognitive_rag.loaders import DocumentLoader
from cognitive_rag.rag import RAGService
from cognitive_rag.rss import RSSIngestor

app = typer.Typer(
    name="cognitive-rag",
    help="Document-grounded chat with LangChain memory, local models, APIs, and RSS.",
    no_args_is_help=True,
)
console = Console()


def _service() -> RAGService:
    return RAGService(get_settings())


def _resolve_collection(service: RAGService, user_id: str, identifier: str):
    try:
        return service.get_collection(user_id=user_id, collection_id=identifier)
    except NotFoundError:
        return service.get_collection_by_name(user_id=user_id, name=identifier)


def _fail(exc: Exception) -> None:
    console.print(f"[bold red]Error:[/bold red] {exc}")
    raise typer.Exit(code=1)


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="Interface to bind."),
    port: int = typer.Option(8000, min=1, max=65535),
    reload: bool = typer.Option(False, help="Enable auto-reload for development."),
) -> None:
    """Run the FastAPI service (interactive docs: /docs)."""
    try:
        import uvicorn
    except ImportError as exc:
        _fail(exc)
    uvicorn.run("cognitive_rag.api:app", host=host, port=port, reload=reload)


@app.command("create-collection")
def create_collection(
    name: str = typer.Argument(..., help="Human-readable collection name."),
    user: str = typer.Option("demo", "--user", "-u"),
    description: str | None = typer.Option(None, "--description", "-d"),
) -> None:
    """Create an isolated collection for one user/tenant."""
    try:
        collection = _service().create_collection(user_id=user, name=name, description=description)
        console.print(f"[green]Created[/green] {collection.name}  [dim]{collection.id}[/dim]")
    except Exception as exc:
        _fail(exc)


@app.command("collections")
def collections(user: str = typer.Option("demo", "--user", "-u")) -> None:
    """List collections owned by a user."""
    try:
        rows = _service().list_collections(user_id=user)
    except Exception as exc:
        _fail(exc)
    table = Table(title=f"Collections for {user}")
    table.add_column("Name", style="bold")
    table.add_column("ID", style="dim")
    table.add_column("Documents", justify="right")
    table.add_column("Embedding")
    for collection in rows:
        table.add_row(
            collection.name,
            collection.id,
            str(collection.document_count),
            collection.embedding_fingerprint,
        )
    console.print(table)


@app.command()
def ingest(
    path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False, readable=True),
    collection: str = typer.Option(..., "--collection", "-c", help="Collection id or name."),
    user: str = typer.Option("demo", "--user", "-u"),
) -> None:
    """Parse, chunk, and index one local document."""
    try:
        service = _service()
        target = _resolve_collection(service, user, collection)
        outcome = service.ingest_file(user_id=user, collection_id=target.id, path=path)
        state = "[yellow]Duplicate[/yellow]" if outcome.duplicate else "[green]Indexed[/green]"
        console.print(
            f"{state}: {outcome.document.filename} ({outcome.document.chunk_count} chunks)"
        )
    except Exception as exc:
        _fail(exc)


@app.command()
def documents(
    collection: str = typer.Option(..., "--collection", "-c"),
    user: str = typer.Option("demo", "--user", "-u"),
) -> None:
    """Show document status and provenance for a collection."""
    try:
        service = _service()
        target = _resolve_collection(service, user, collection)
        records = service.list_documents(user_id=user, collection_id=target.id)
    except Exception as exc:
        _fail(exc)
    table = Table(title=f"Documents in {target.name}")
    table.add_column("Filename")
    table.add_column("Status")
    table.add_column("Chunks", justify="right")
    table.add_column("Source")
    for record in records:
        table.add_row(
            record.filename,
            record.status,
            str(record.chunk_count),
            record.source_url or record.source_type,
        )
    console.print(table)


@app.command()
def chat(
    collection: str = typer.Option(..., "--collection", "-c", help="Collection id or name."),
    user: str = typer.Option("demo", "--user", "-u"),
    conversation: str = typer.Option("default", "--conversation", "-s"),
) -> None:
    """Start an interactive source-cited chat session. Type /exit to leave."""
    try:
        service = _service()
        target = _resolve_collection(service, user, collection)
    except Exception as exc:
        _fail(exc)

    console.print(
        f"[bold cyan]Cognitive RAG[/bold cyan] — collection: [bold]{target.name}[/bold]\n"
        "Commands: [dim]/exit, /history, /clear[/dim]"
    )
    while True:
        try:
            question = console.input("\n[bold blue]You > [/bold blue]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not question:
            continue
        if question.lower() in {"/exit", "/quit"}:
            break
        try:
            if question.lower() == "/clear":
                service.clear_history(
                    user_id=user, collection_id=target.id, conversation_id=conversation
                )
                console.print("[green]Conversation memory cleared.[/green]")
                continue
            if question.lower() == "/history":
                for message in service.list_history(
                    user_id=user, collection_id=target.id, conversation_id=conversation
                ):
                    console.print(f"[dim]{message['role']}:[/dim] {message['content']}")
                continue
            result = service.answer(
                user_id=user,
                collection_id=target.id,
                conversation_id=conversation,
                question=question,
            )
            console.print(Markdown(result.answer))
            if result.sources:
                console.print("\n[dim]Sources:[/dim]")
                for source in result.sources:
                    score = f" · {source['score']:.2f}" if source["score"] is not None else ""
                    console.print(f"  [{source['label']}] {source['filename']}{score}")
        except Exception as exc:
            console.print(f"[red]{exc}[/red]")


@app.command("rss-ingest")
def rss_ingest(
    feed_url: str = typer.Argument(..., help="RSS/Atom feed URL."),
    collection: str = typer.Option(..., "--collection", "-c"),
    user: str = typer.Option("demo", "--user", "-u"),
    max_entries: int | None = typer.Option(None, min=1, max=200),
) -> None:
    """Fetch one RSS feed and index articles not seen previously."""
    try:
        service = _service()
        target = _resolve_collection(service, user, collection)
        result = RSSIngestor(get_settings(), service).ingest(
            user_id=user,
            collection_id=target.id,
            feed_url=feed_url,
            max_entries=max_entries,
        )
        console.print(
            f"[green]Indexed {result.indexed}[/green], duplicates {result.duplicates}, "
            f"discovered {result.discovered}."
        )
        for failure in result.failures:
            console.print(f"[yellow]Skipped:[/yellow] {failure}")
    except Exception as exc:
        _fail(exc)


@app.command("rss-watch")
def rss_watch(
    feed_url: str = typer.Argument(..., help="RSS/Atom feed URL."),
    collection: str = typer.Option(..., "--collection", "-c"),
    user: str = typer.Option("demo", "--user", "-u"),
    interval_minutes: int = typer.Option(15, min=1, max=1_440),
    max_entries: int | None = typer.Option(None, min=1, max=200),
) -> None:
    """Continuously poll one feed with a coalescing APScheduler worker."""
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
    except ImportError:
        _fail(RuntimeError("RSS monitoring requires APScheduler. Run: pip install '.[rss]'"))

    try:
        service = _service()
        target = _resolve_collection(service, user, collection)
        ingestor = RSSIngestor(get_settings(), service)

        def ingest_once() -> None:
            result = ingestor.ingest(
                user_id=user,
                collection_id=target.id,
                feed_url=feed_url,
                max_entries=max_entries,
            )
            console.print(
                f"[cyan]RSS cycle:[/cyan] indexed={result.indexed}, "
                f"duplicates={result.duplicates}, failures={len(result.failures)}"
            )

        ingest_once()
        scheduler = BlockingScheduler()
        scheduler.add_job(
            ingest_once,
            "interval",
            minutes=interval_minutes,
            id=f"rss-{target.id}",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=interval_minutes * 60,
        )
        console.print(
            f"[green]Watching feed every {interval_minutes} minute(s). "
            "Press Ctrl-C to stop.[/green]"
        )
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            scheduler.shutdown(wait=False)
    except Exception as exc:
        _fail(exc)


@app.command()
def capabilities() -> None:
    """Print native and optional document-loader support."""
    summary = DocumentLoader.capability_summary()
    console.print("[bold]Native loaders[/bold]")
    console.print(", ".join(summary["native"]))
    console.print("\n[bold]Optional universal/OCR fallback (install .[unstructured])[/bold]")
    console.print(", ".join(summary["unstructured_fallback"]))


if __name__ == "__main__":
    app()
