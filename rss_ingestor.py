import feedparser
from newspaper import Article, ArticleException
from pathlib import Path
from typing import Dict, List
from datetime import datetime
import time

from langchain.schema import Document
from vector_store_manager import VectorStoreManager
from config import CONFIG


class RSSIngestor:
    """
    RSS Ingestor for periodic article fetching and appending to datasets/vectorstores.
    Per-user, deduped by URL.
    """

    def __init__(self, user_id: str, embeddings, config: dict, vstore_manager: VectorStoreManager, verbose: bool = False):
        self.user_id = user_id
        self.embeddings = embeddings
        self.config = config
        self.vstore_manager = vstore_manager
        self.verbose = verbose
        self.rss_sites = config.get('RSS_SITES', [])
        self._log("RSSIngestor initialized")

    def _log(self, message: str):
        if self.verbose:
            print(f"[RSSIngestor][{self.user_id}] {message}")

    def _parse_article(self, url: str) -> Dict[str, str]:
        """
        Fetch full article text using newspaper3k.
        """
        try:
            article = Article(url)
            article.download()
            article.parse()
            return {
                'title': article.title or '',
                'content': article.text or '',
                'pub_date': article.publish_date.isoformat() if article.publish_date else datetime.now().isoformat(),
                'url': url
            }
        except ArticleException as e:
            self._log(f"Failed to parse {url}: {e}")
            return None

    def _create_doc_from_row(self, row: dict, dataset_name: str) -> List[Document]:
        """
        Create Document similar to VectorStoreManager._create_documents_generic.
        """
        title = row.get('title', '')
        content_parts = []
        for col, val in row.items():
            if col == 'title':
                continue
            if val:
                clean_col = col.replace('_', ' ').strip()
                content_parts.append(f"{clean_col} آن عبارت است از: {val}")

        full_content = f"این اطلاعات در مورد '{title}' است. {' '.join(content_parts)}" if title else "اطلاعات به شرح زیر است: " + " ".join(content_parts)

        metadata = {'dataset': dataset_name, 'user_id': self.user_id, 'title': title}
        return [Document(page_content=full_content, metadata=metadata)]

    def ingest_once(self) -> int:
        """
        Check all RSS sites, ingest new articles.
        Returns number of new articles added.
        """
        added_count = 0
        for site in self.rss_sites:
            try:
                self._log(f"Checking RSS: {site['name']}")
                feed = feedparser.parse(site['feed_url'])
                dataset_name = site['dataset_name']

                for entry in feed.entries:
                    pub_date_str = entry.get('published', '')
                    pub_date = datetime(*time.strptime(pub_date_str, '%a, %d %b %Y %H:%M:%S %Z')[:6]) if pub_date_str else datetime.now()
                    url = entry.link
                    title = entry.title

                    row = {'title': title, 'url': url, 'pub_date': pub_date.isoformat()}
                    # Fetch full content
                    full_row = self._parse_article(url)
                    if not full_row:
                        continue
                    row['content'] = full_row['content']

                    # Append to CSV and VS
                    if self.vstore_manager.append_csv_row(dataset_name, row):
                        docs = self._create_doc_from_row(row, dataset_name)
                        if self.vstore_manager.append_documents(dataset_name, docs):
                            added_count += 1
                            self._log(f"Added new article: {title[:50]}...")

            except Exception as e:
                self._log(f"RSS ingest error for {site['name']}: {e}")

        self._log(f"Ingest cycle complete. Added {added_count} new articles.")
        return added_count
