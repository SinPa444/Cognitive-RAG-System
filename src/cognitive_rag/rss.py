"""RSS ingestion with article extraction, provenance, and duplicate protection."""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from langchain_core.documents import Document

from cognitive_rag.config import Settings
from cognitive_rag.exceptions import IngestionError, OptionalDependencyError, UnsafeRemoteURLError
from cognitive_rag.rag import RAGService
from cognitive_rag.utils import safe_filename


@dataclass(slots=True)
class RSSIngestResult:
    feed_url: str
    discovered: int = 0
    indexed: int = 0
    duplicates: int = 0
    failures: list[str] = field(default_factory=list)


class RSSIngestor:
    """Fetch an RSS feed once and append new entries to a collection.

    The component is deliberately job-runner agnostic: call it from the CLI,
    APScheduler/Celery/cron, or the API. This prevents a web process from hiding an
    uncontrolled daemon scheduler in production.
    """

    def __init__(self, settings: Settings, service: RAGService):
        self.settings = settings
        self.service = service

    def ingest(
        self,
        *,
        user_id: str,
        collection_id: str,
        feed_url: str,
        max_entries: int | None = None,
    ) -> RSSIngestResult:
        self._assert_safe_remote_url(feed_url)
        try:
            import feedparser
        except ImportError as exc:
            raise OptionalDependencyError(
                "RSS support requires feedparser. Run: pip install '.[rss]'"
            ) from exc

        result = RSSIngestResult(feed_url=feed_url)
        payload, final_feed_url = self._fetch(feed_url)
        parsed = feedparser.parse(payload)
        if getattr(parsed, "bozo", False) and not parsed.entries:
            raise IngestionError(
                f"Could not parse RSS feed: {getattr(parsed, 'bozo_exception', 'unknown error')}"
            )

        entries = list(parsed.entries)[: max_entries or self.settings.rss_max_entries]
        result.discovered = len(entries)
        for entry in entries:
            title = str(entry.get("title", "Untitled article")).strip() or "Untitled article"
            entry_link = str(entry.get("link", "")).strip()
            if not entry_link:
                result.failures.append(f"{title}: entry does not include a link")
                continue
            url = urljoin(final_feed_url, entry_link)
            try:
                self._assert_safe_remote_url(url)
                article_html, article_url = self._fetch(url)
                content = self._extract_article(article_html, fallback=self._entry_fallback(entry))
                if not content:
                    raise IngestionError("No readable article text was found")
                source_key = self.canonicalize_url(article_url)
                document = Document(
                    page_content=f"# {title}\n\n{content}",
                    metadata={
                        "title": title,
                        "published_at": str(entry.get("published", entry.get("updated", ""))),
                        "feed_url": final_feed_url,
                        "source_url": article_url,
                    },
                )
                outcome = self.service.ingest_external_documents(
                    user_id=user_id,
                    collection_id=collection_id,
                    filename=safe_filename(f"rss_{title}.html"),
                    source_url=article_url,
                    source_key=source_key,
                    documents=[document],
                )
                if outcome.duplicate:
                    result.duplicates += 1
                else:
                    result.indexed += 1
            except Exception as exc:
                result.failures.append(f"{title}: {exc}")
        return result

    def _fetch(self, url: str) -> tuple[bytes, str]:
        """Fetch a remote resource while checking every redirect before following it."""
        try:
            import httpx
        except ImportError as exc:
            raise OptionalDependencyError(
                "RSS fetching requires httpx. Run: pip install '.[rss]'"
            ) from exc

        current_url = url
        with httpx.Client(
            timeout=self.settings.rss_request_timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": self.settings.rss_user_agent},
        ) as client:
            for _ in range(6):  # original request + five explicitly checked redirects
                self._assert_safe_remote_url(current_url)
                response = client.get(current_url)
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise IngestionError(
                            "Remote server returned a redirect without a Location header."
                        )
                    current_url = urljoin(current_url, location)
                    continue

                response.raise_for_status()
                if len(response.content) > self.settings.max_upload_bytes:
                    raise IngestionError(
                        "Remote feed/article exceeds the configured content-size limit."
                    )
                return response.content, str(response.url)
        raise IngestionError("Remote feed/article exceeded the redirect limit.")

    @staticmethod
    def _entry_fallback(entry: object) -> str:
        getter = getattr(entry, "get", lambda *_: "")
        return str(getter("summary", getter("description", "")) or "")

    @staticmethod
    def _extract_article(html: bytes, *, fallback: str) -> str:
        try:
            from bs4 import BeautifulSoup
        except ImportError as exc:
            raise OptionalDependencyError(
                "RSS article extraction requires beautifulsoup4. Run: pip install '.[rss]'"
            ) from exc
        soup = BeautifulSoup(html, "html.parser")
        for element in soup(["script", "style", "noscript", "svg", "nav", "footer", "aside"]):
            element.decompose()
        root = soup.find("article") or soup.find("main") or soup.body or soup
        text = root.get_text("\n", strip=True)
        # A navigation-only page is less useful than the feed's summary.
        return (
            text
            if len(text) >= 120
            else BeautifulSoup(fallback, "html.parser").get_text(" ", strip=True)
        )

    def _assert_safe_remote_url(self, url: str) -> None:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise UnsafeRemoteURLError("Only absolute http(s) RSS URLs are allowed.")
        if self.settings.rss_allow_private_hosts:
            return
        hostname = parsed.hostname.rstrip(".")
        if hostname.lower() == "localhost":
            raise UnsafeRemoteURLError("Localhost URLs are not allowed for RSS ingestion.")
        try:
            addresses = {
                result[4][0]
                for result in socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
            }
        except socket.gaierror as exc:
            raise UnsafeRemoteURLError(f"Could not resolve RSS host '{hostname}'.") from exc
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                raise UnsafeRemoteURLError(
                    "RSS URLs resolving to private or reserved networks are not allowed."
                )

    @staticmethod
    def canonicalize_url(url: str) -> str:
        """Deduplicate equivalent article URLs while retaining meaningful query params."""
        parsed = urlsplit(url)
        query = [
            (key, value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.lower().startswith("utm_")
            and key.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}
        ]
        return urlunsplit(
            (
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                parsed.path.rstrip("/") or "/",
                urlencode(sorted(query)),
                "",
            )
        )
