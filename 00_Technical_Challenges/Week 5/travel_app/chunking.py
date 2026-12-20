"""Turn the two markdown corpus files into LangChain Documents, ready to embed.

Two files, two strategies (decided in PROJECT.md, Task 3):

* data/places.md           - one chunk per place. A place is short and meaningful on its own,
                             so we split on headers only and never cut a place in half.
* data/neighbourhoods.md   - long overviews. Split on headers first (one section per
                             neighbourhood), then into ~700-char paragraph chunks with overlap.

Nothing here calls an LLM or needs an API key.

YOUR JOB: fill in the method bodies. Every method says what goes in, what comes out and
which tool to reach for. Remove the NotImplementedError as you implement each one.
"""
import random
import re
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from . import catalog

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class MarkdownChunker:
    """Loads the corpus files and produces Documents with metadata.

    Every Document it returns has `page_content` (the text that will be embedded) and a
    `metadata` dict. The metadata is what lets us filter later without asking the LLM:

        doc_type      "place" or "neighbourhood"
        neighbourhood e.g. "Galata / Karakoy"
        name          the place name (places only)
        category      see | do | eat | drink | buy (places only)
        id            places only: catalog.place_id(neighbourhood, name). This MUST equal the
                      `place_id` the visit log stores, so a visited place can be excluded.
    """

    def __init__(self, data_dir: Path = DATA_DIR, chunk_size: int = 700, chunk_overlap: int = 120):
        self.data_dir = Path(data_dir)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        # Reuse the neighbourhood splitter across calls.
        self.neighbourhood_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    # ------------------------------------------------------------------ places

    def load_places(self) -> list[Document]:
        """Read places.md and return ONE Document per place (expected: 203).

        Steps:
          1. Read the file text.
          2. Split on headers with langchain_text_splitters.MarkdownHeaderTextSplitter,
             headers_to_split_on = [("##", "neighbourhood"), ("###", "name")].
             Pass strip_headers=False so the place name stays inside page_content and is
             therefore part of what gets embedded.
          3. The file starts with "# Istanbul places" and a "Source:" line, which becomes a
             chunk with no "name" in its metadata. Drop every chunk that has no "name".
          4. For each remaining chunk, call _extract_category() and put the result in
             metadata["category"]. Also set metadata["doc_type"] = "place" and
             metadata["id"] using catalog.place_id(neighbourhood, name).

        Do NOT run a size-based splitter here: a place must stay in one piece.
        """
        text = (self.data_dir / "places.md").read_text(encoding="utf-8")

        splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[("##", "neighbourhood"), ("###", "name")],
            strip_headers=False,
        )
        docs = splitter.split_text(text)

        places: list[Document] = []
        for doc in docs:
            name = doc.metadata.get("name")
            if not name:
                continue

            # The splitter glues the "## Neighbourhood" heading onto the first place of each
            # neighbourhood. Drop it so every place chunk has the same shape (the
            # "Neighbourhood:" line inside the block already carries that information).
            doc.page_content = re.sub(r"^## .*\n?", "", doc.page_content, flags=re.MULTILINE).lstrip()

            neighbourhood = doc.metadata.get("neighbourhood", "")
            doc.metadata["category"] = self._extract_category(doc.page_content)
            doc.metadata["doc_type"] = "place"
            doc.metadata["id"] = catalog.place_id(neighbourhood, name)
            places.append(doc)

        return places

    def _extract_category(self, text: str) -> str:
        """Pull the value of the "Category: ..." line out of one place block."""
        prefix = "Category:"
        for line in text.splitlines():
            if line.startswith(prefix):
                return line[len(prefix):].strip()
        return ""

    # ---------------------------------------------------------- neighbourhoods

    def load_neighbourhoods(self) -> list[Document]:
        """Read neighbourhoods.md and return paragraph chunks (expected: about 35-40)."""
        text = (self.data_dir / "neighbourhoods.md").read_text(encoding="utf-8")

        header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[("##", "neighbourhood")],
            strip_headers=False,
        )
        sections = [
            doc for doc in header_splitter.split_text(text)
            if doc.metadata.get("neighbourhood")
        ]

        chunks = self.neighbourhood_splitter.split_documents(sections)

        for chunk in chunks:
            neighbourhood = chunk.metadata["neighbourhood"]
            chunk.metadata["doc_type"] = "neighbourhood"
            header = f"## {neighbourhood}"
            if not chunk.page_content.lstrip().startswith(header):
                chunk.page_content = f"{header}\n{chunk.page_content}"

        return chunks

    # ---------------------------------------------------------------- combined

    def load_all(self) -> list[Document]:
        """Return places and neighbourhood chunks in a single list."""
        return [*self.load_places(), *self.load_neighbourhoods()]

    # ------------------------------------------------------------------- check

    def describe(self, chunks: list[Document]) -> None:
        """Print a short report so you can SEE that the chunking worked."""
        if not chunks:
            print("No chunks to describe.")
            return

        by_type = Counter(doc.metadata.get("doc_type", "<missing>") for doc in chunks)
        lengths = [len(doc.page_content) for doc in chunks]
        empty_categories = sum(
            1
            for doc in chunks
            if doc.metadata.get("doc_type") == "place"
            and not doc.metadata.get("category")
        )

        print(f"Total chunks: {len(chunks)}")
        print("By doc_type:", dict(by_type))
        print(f"Shortest chunk: {min(lengths)} chars | Longest chunk: {max(lengths)} chars")
        print(f"Places with empty category: {empty_categories}")

        sample_size = min(5, len(chunks))
        print(f"\nSample ({sample_size} random chunks):")
        for i, doc in enumerate(random.sample(chunks, sample_size), start=1):
            preview = " ".join(doc.page_content[:200].splitlines())
            print(f"  [{i}] metadata={doc.metadata}")
            print(f"      preview={preview!r}")


if __name__ == "__main__":
    # Run with:  uv run python -m travel_app.chunking
    chunker = MarkdownChunker()
    chunker.describe(chunker.load_all())
