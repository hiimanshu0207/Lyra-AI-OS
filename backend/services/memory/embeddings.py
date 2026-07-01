"""
Lyra AI OS — Embedding Service
Local semantic embeddings using sentence-transformers. No API key required.
Includes FAISS index for fast nearest-neighbor search.
"""
from __future__ import annotations

import io
import time
from typing import Any

import numpy as np

from core.logging import get_logger

logger = get_logger(__name__)

# Lazy imports to avoid slowing startup
_model = None
_faiss = None


def _get_model(model_name: str):
    global _model
    if _model is None:
        logger.info("loading_embedding_model", model=model_name)
        t0 = time.perf_counter()
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(model_name)
        logger.info(
            "embedding_model_loaded",
            model=model_name,
            seconds=round(time.perf_counter() - t0, 2),
        )
    return _model


def _get_faiss():
    global _faiss
    if _faiss is None:
        import faiss as faiss_lib
        _faiss = faiss_lib
    return _faiss


class EmbeddingService:
    """
    Produces dense vector embeddings for text using sentence-transformers.
    Maintains an in-memory FAISS index for fast similarity search.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._dimension: int | None = None
        self._index: Any = None  # faiss.IndexFlatIP
        self._index_ids: list[str] = []  # memory_item_id at each faiss index position

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            model = _get_model(self._model_name)
            # get_sentence_embedding_dimension renamed in newer sentence-transformers
            if hasattr(model, "get_embedding_dimension"):
                self._dimension = model.get_embedding_dimension()
            else:
                self._dimension = model.get_sentence_embedding_dimension()
        return self._dimension

    def _get_index(self):
        if self._index is None:
            faiss = _get_faiss()
            # Inner product index (cosine sim when vectors are normalized)
            self._index = faiss.IndexFlatIP(self.dimension)
        return self._index

    def embed(self, text: str) -> np.ndarray:
        """Produce a normalized L2 unit-norm embedding for the text."""
        model = _get_model(self._model_name)
        embedding = model.encode(text, normalize_embeddings=True)
        return embedding.astype(np.float32)

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        """Embed a batch of texts efficiently."""
        model = _get_model(self._model_name)
        embeddings = model.encode(texts, normalize_embeddings=True, batch_size=32)
        return embeddings.astype(np.float32)

    def serialize(self, embedding: np.ndarray) -> bytes:
        """Serialize embedding to bytes for SQLite storage."""
        buf = io.BytesIO()
        np.save(buf, embedding)
        return buf.getvalue()

    def deserialize(self, data: bytes) -> np.ndarray:
        """Deserialize embedding from SQLite bytes."""
        buf = io.BytesIO(data)
        return np.load(buf)

    def add_to_index(self, item_id: str, embedding: np.ndarray) -> None:
        """Add an embedding to the FAISS index with its item ID."""
        index = self._get_index()
        index.add(embedding.reshape(1, -1))
        self._index_ids.append(item_id)

    def rebuild_index(self, items: list[tuple[str, bytes]]) -> None:
        """
        Rebuild the full FAISS index from (item_id, serialized_embedding) pairs.
        Call this on startup to reconstruct the index from the database.
        """
        faiss = _get_faiss()
        self._index = faiss.IndexFlatIP(self.dimension)
        self._index_ids = []

        if not items:
            return

        embeddings = []
        ids = []
        for item_id, serialized in items:
            try:
                emb = self.deserialize(serialized)
                embeddings.append(emb)
                ids.append(item_id)
            except Exception as exc:
                logger.warning("embedding_deserialize_failed", item_id=item_id, error=str(exc))

        if embeddings:
            matrix = np.stack(embeddings).astype(np.float32)
            self._index.add(matrix)
            self._index_ids = ids
            logger.info("faiss_index_rebuilt", count=len(ids))

    def search(
        self, query_embedding: np.ndarray, top_k: int = 10, min_score: float = 0.5
    ) -> list[tuple[str, float]]:
        """
        Find top-k most similar items.
        Returns list of (item_id, similarity_score) tuples, filtered by min_score.
        """
        index = self._get_index()
        if index.ntotal == 0:
            return []

        k = min(top_k, index.ntotal)
        scores, indices = index.search(query_embedding.reshape(1, -1), k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0 and float(score) >= min_score:
                results.append((self._index_ids[idx], float(score)))

        return sorted(results, key=lambda x: x[1], reverse=True)

    def remove_from_index(self, item_id: str) -> None:
        """
        Remove an item from the index by ID.
        FAISS FlatIP doesn't support removal; we rebuild on the next startup.
        For live removal we mark it as deleted in the ID list.
        """
        try:
            idx = self._index_ids.index(item_id)
            self._index_ids[idx] = "__deleted__"
        except ValueError:
            pass

    @property
    def index_size(self) -> int:
        return len([i for i in self._index_ids if i != "__deleted__"])
