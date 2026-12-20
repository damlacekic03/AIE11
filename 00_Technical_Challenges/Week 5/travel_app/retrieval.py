"""Embed the chunks into an on-disk Qdrant collection and search it.

This is the "R" of RAG. The pattern is the same one you used in Week 2 (agent_app/index.py):
on-disk Qdrant, embed ONCE on the first run, load from disk afterwards.

    chunks (travel_app.chunking)  ->  embeddings  ->  Qdrant  ->  search(query) -> chunks

YOUR JOB: fill in the method bodies. Every method says what goes in, what comes out and
which tool to reach for. Remove the NotImplementedError as you implement each one.

Things to know before you start:
  * On-disk Qdrant locks its folder to ONE client at a time. The web server and a test
    script cannot open qdrant_storage/ simultaneously: close one before starting the other
    (this is what close() is for).
  * If you change the corpus, the chunking or the embedding model, delete qdrant_storage/
    so the next run re-embeds. The index does not notice such changes on its own.
  * Embedding calls cost money and time: never re-embed 234 chunks on every start.
"""
from pathlib import Path
import re

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi
from qdrant_client.http.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    VectorParams,
)

QDRANT_PATH = Path(__file__).resolve().parent.parent / "qdrant_storage"  # gitignored
COLLECTION = "istanbul_guide"
EMBED_MODEL = "text-embedding-3-small"  # 1536 dimensions (the smoke test showed it)


class CityIndex:
    """A vector index over the Istanbul chunks, with metadata filters.

    Typical use (this is what the agent's `search_city_guide` tool will wrap later):

        index = CityIndex()
        index.ensure_built(MarkdownChunker().load_all())
        docs = index.search("a quiet place to walk", k=4)
    """

    def __init__(self, path: Path = QDRANT_PATH, collection: str = COLLECTION, embed_model: str = EMBED_MODEL):
        """Open (or create) the on-disk Qdrant client and the embedding model."""
        self.path = Path(path)
        self.collection = collection
        self.embed_model = embed_model

        self.embeddings = OpenAIEmbeddings(model=embed_model)
        self.client = QdrantClient(path=str(self.path))
        self.store: QdrantVectorStore | None = None  # created by ensure_built()

    # ------------------------------------------------------------------- build

    def is_empty(self) -> bool:
        """True if the collection does not exist yet, or exists but holds no points."""
        if not self.client.collection_exists(self.collection):
            return True
        return self.client.count(self.collection).count == 0

    def ensure_built(self, chunks: list[Document]) -> None:
        """Make the collection ready for searching, embedding the chunks only if needed."""
        if not self.client.collection_exists(self.collection):
            vector_size = len(self.embeddings.embed_query("test"))
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )

        self.store = QdrantVectorStore(
            client=self.client,
            collection_name=self.collection,
            embedding=self.embeddings,
        )

        if self.is_empty():
            self.store.add_documents(chunks)
            print(f"Added {len(chunks)} chunks to Qdrant collection '{self.collection}'.")
        else:
            print(f"Reusing existing Qdrant collection '{self.collection}'.")
        if self.is_empty():
            self.store.add_documents(chunks)
            print(f"Added {len(chunks)} chunks to Qdrant collection '{self.collection}'.")
        else:
            print(f"Reusing existing Qdrant collection '{self.collection}'.")

        self.build_bm25(chunks)


    # ------------------------------------------------------------------ search

    def _require_store(self) -> QdrantVectorStore:
        """Return the vector store, or fail with a clear message if ensure_built() was skipped."""
        if self.store is None:
            raise RuntimeError("Vector store not initialized; call ensure_built() first.")
        return self.store

    def search(
        self,
        query: str,
        k: int = 4,
        doc_type: str | None = None,
        category: str | None = None,
        exclude_ids: list[str] | None = None,
        neighbourhood: str | None = None,
    ) -> list[Document]:
        """Return the k chunks closest in meaning to `query`, optionally filtered."""
        store = self._require_store()

        must_conditions: list[FieldCondition] = []
        if doc_type is not None:
            must_conditions.append(
                FieldCondition(key="metadata.doc_type", match=MatchValue(value=doc_type))
            )
        if category is not None:
            must_conditions.append(
                FieldCondition(key="metadata.category", match=MatchValue(value=category))
            )
        if neighbourhood is not None:
            must_conditions.append(
                FieldCondition(key="metadata.neighbourhood", match=MatchValue(value=neighbourhood))
            )

        must_not_conditions: list[FieldCondition] = []
        if exclude_ids:
            must_not_conditions.append(
                FieldCondition(key="metadata.id", match=MatchAny(any=exclude_ids))
            )

        query_filter: Filter | None = None
        if must_conditions or must_not_conditions:
            query_filter = Filter(
                must=must_conditions or None,
                must_not=must_not_conditions or None,
            )

        # No blanket try/except: a missing match already returns [], and any real failure
        # (bad filter key, API error, quota) should be visible, not look like "no results".
        return store.similarity_search(query, k=k, filter=query_filter)

    def search_with_scores(self, query: str, k: int = 4) -> list[tuple[Document, float]]:
        """Same as search() but also returns each chunk's similarity score."""
        return self._require_store().similarity_search_with_score(query, k=k)


    # ------------------------------------------------------------------ hybrid
    #
    # Dense (above) is the BASELINE: leave search() exactly as it is so you can compare.
    # Hybrid = dense + BM25, fused with Reciprocal Rank Fusion (Week 4, retrievers.py).
    # BM25 lives in RAM, not in Qdrant, so it has to be rebuilt on EVERY start, even when
    # the Qdrant collection is reused. That is why build_bm25() takes the chunks.

    def build_bm25(self, chunks: list[Document]) -> None:
        """Build the in-memory BM25 index over the same chunks that went into Qdrant."""
        self.bm25_docs = list(chunks)
        tokenized = [self._tokenize(doc.page_content) for doc in self.bm25_docs]
        self.bm25 = BM25Okapi(tokenized)

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """Split text into lowercase word tokens for BM25."""
        return re.findall(r"[a-z0-9]+", text.lower())


    def _passes_filters(
        self,
        doc: Document,
        doc_type: str | None,
        category: str | None,
        exclude_ids: list[str] | None,
        neighbourhood: str | None = None,
    ) -> bool:
        """True if `doc` satisfies the same filters search() applies inside Qdrant."""
        meta = doc.metadata

        if doc_type is not None and meta.get("doc_type") != doc_type:
            return False

        if category is not None and meta.get("category") != category:
            return False

        if neighbourhood is not None and meta.get("neighbourhood") != neighbourhood:
            return False

        if exclude_ids:
            doc_id = meta.get("id")
            if doc_id is not None and doc_id in exclude_ids:
                return False

        return True


    def bm25_search(
    self,
    query: str,
    k: int = 4,
    doc_type: str | None = None,
    category: str | None = None,
    exclude_ids: list[str] | None = None,
    neighbourhood: str | None = None,
) -> list[Document]:
        """Top-k chunks by BM25 keyword score, after filtering."""
        if getattr(self, "bm25", None) is None or not getattr(self, "bm25_docs", None):
            raise RuntimeError("BM25 index not initialized; call build_bm25() first.")

        if k <= 0:
            return []

        tokens = self._tokenize(query)
        scores = self.bm25.get_scores(tokens)

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda idx: scores[idx],
            reverse=True,
        )

        excluded = set(exclude_ids) if exclude_ids else None
        results: list[Document] = []

        for idx in ranked_indices:
            if scores[idx] <= 0:
                break
            doc = self.bm25_docs[idx]
            if not self._passes_filters(doc, doc_type, category, excluded, neighbourhood):
                continue
            results.append(doc)
            if len(results) >= k:
                break

        return results


    def hybrid_search(
    self,
    query: str,
    k: int = 4,
    doc_type: str | None = None,
    category: str | None = None,
    exclude_ids: list[str] | None = None,
    neighbourhood: str | None = None,
    rrf_k: int = 60,
) -> list[Document]:
        """Dense + BM25 fused with Reciprocal Rank Fusion; returns the top-k chunks."""
        if k <= 0:
            return []

        fetch_k = 2 * k
        dense = self.search(
            query,
            k=fetch_k,
            doc_type=doc_type,
            category=category,
            exclude_ids=exclude_ids,
            neighbourhood=neighbourhood,
        )
        lexical = self.bm25_search(
            query,
            k=fetch_k,
            doc_type=doc_type,
            category=category,
            exclude_ids=exclude_ids,
            neighbourhood=neighbourhood,
        )

        def _chunk_key(doc: Document):
            meta = doc.metadata
            doc_id = meta.get("id")
            if doc_id is not None:
                return ("id", doc_id)
            return (
                meta.get("doc_type"),
                meta.get("neighbourhood"),
                doc.page_content,
            )

        scores: dict[object, float] = {}
        docs_by_key: dict[object, Document] = {}

        for ranking in (dense, lexical):
            for rank, doc in enumerate(ranking, start=1):
                key = _chunk_key(doc)
                scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank)
                docs_by_key.setdefault(key, doc)

        ranked_keys = sorted(scores.keys(), key=lambda key: scores[key], reverse=True)
        return [docs_by_key[key] for key in ranked_keys[:k]]


    def compare(self, query: str, k: int = 3) -> None:
        """Print dense and hybrid results for one query, side by side, for eyeballing."""
        dense_docs = self.search(query, k=k)
        hybrid_docs = self.hybrid_search(query, k=k)

        def _label(doc: Document) -> str:
            meta = doc.metadata
            doc_type = meta.get("doc_type", "unknown")
            name = meta.get("name") or meta.get("neighbourhood") or "Untitled"
            doc_id = meta.get("id")
            id_part = f" (id={doc_id})" if doc_id else ""
            return f"[{doc_type}] {name}{id_part}"

        width = max(len(query) + 12, 42)
        print(f"\nQuery: {query!r} (k={k})")
        print(f"{'DENSE':<{width}} | HYBRID")
        print("-" * (width * 2 + 3))

        rows = max(len(dense_docs), len(hybrid_docs))
        for i in range(rows):
            left = f"{i + 1}. {_label(dense_docs[i])}" if i < len(dense_docs) else ""
            right = f"{i + 1}. {_label(hybrid_docs[i])}" if i < len(hybrid_docs) else ""
            print(f"{left:<{width}} | {right}")


    # ----------------------------------------------------------------- helpers

    def format_for_llm(self, docs: list[Document]) -> str:
        """Turn chunks into one text block the agent can read."""
        if not docs:
            return "No matching results."

        entries: list[str] = []
        for doc in docs:
            meta = doc.metadata
            doc_type = meta.get("doc_type", "unknown")
            label = (
                meta.get("name")
                or meta.get("neighbourhood")
                or "Untitled"
            )
            place_id = meta.get("id")
            header_bits = [f"[{doc_type}] {label}"]
            if place_id:
                header_bits.append(f"id={place_id}")
            elif meta.get("neighbourhood") and doc_type == "neighbourhood":
                header_bits.append(f"neighbourhood={meta['neighbourhood']}")

            snippet = " ".join(doc.page_content.split())
            entries.append(f"{' | '.join(header_bits)}\n{snippet}")

        return "\n\n".join(entries)


    def close(self) -> None:
        """Release Qdrant's folder lock (client.close()). Call it when you are done."""
        if getattr(self, "client", None) is not None:
            self.client.close()
        self.store = None


if __name__ == "__main__":
    # Manual check. Run with:  uv run python -m travel_app.retrieval
    # Read the results with your own eyes: do they make sense for each query?
    from dotenv import load_dotenv

    from .chunking import MarkdownChunker

    load_dotenv()
    index = CityIndex()
    index.ensure_built(MarkdownChunker().load_all())

    for q in [
        "a quiet place to walk",
        "best street food in Kadikoy",
        "traditional Turkish bath",
        "views of the Bosphorus at sunset",
        "how do I get to the Princes' Islands",
    ]:
        print(f"\n=== {q}")
        for doc, score in index.search_with_scores(q, k=3):
            print(f"  {score:.2f}  {doc.metadata.get('name') or doc.metadata.get('neighbourhood')}")
    index.close()
