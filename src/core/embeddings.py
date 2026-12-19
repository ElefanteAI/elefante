# ─────────────────────────────────────────────────────────────────────────────
# MODULE  : src/core/embeddings.py
# PURPOSE : Local embedding service (fastembed / ONNX); no external API calls.
# ROLE    : Core infrastructure — called by vector_store for all embedding ops.
# TOUCHED : When changing the embedding model, batch size, model cache location,
#           or concurrency rules.
#           CRITICAL: model MUST be pre-loaded in server.py __main__ BEFORE
#           asyncio.run() — loading in a worker thread DEADLOCKED on Windows/
#           Python 3.11 with the previous torch backend (BUG-010). The ONNX
#           backend has not been tested for that failure on Windows, so the
#           rule stays. See CONCURRENCY RULE docstring inside.
# ─────────────────────────────────────────────────────────────────────────────
"""Embedding service for Elefante memory system.

ARCHITECTURE RULE:
Elefante must not make external AI API calls. Embeddings are generated locally
with fastembed (ONNX Runtime). The model is ``thenlper/gte-base``, the same model
the previous sentence-transformers backend used; the two backends agree to a
cosine similarity of at least 0.999 (tests/test_embedding_parity.py), so
existing memories keep matching.

PROVIDER NAMES:
``fastembed`` is the provider. ``sentence-transformers`` is accepted as a legacy
alias, because configuration written before 2.17 still contains it. Both names
select the same backend.

MODEL CACHE:
The model lives in the Hugging Face hub cache. ``ELEFANTE_MODEL_CACHE_DIR``,
``HF_HUB_CACHE``, ``HUGGINGFACE_HUB_CACHE`` and ``HF_HOME`` are honoured, in that
order. The first load downloads the model; later loads, including with
``HF_HUB_OFFLINE=1``, read it from disk.

CONCURRENCY RULE (BUG-010):
_load_model() imports the backend and loads the model — heavy, blocking
operations that DEADLOCKED when executed in a worker thread under an active
anyio event loop with piped stdio on Windows + Python 3.11 (torch backend).
The model MUST be pre-loaded synchronously in server.py __main__ BEFORE
asyncio.run() is called.  _load_model() becomes a no-op during normal runtime
because self._model is already set.  Do NOT rely on asyncio.to_thread() here.
See workspace/postmortems/ai-behavior.md Issue #9.
"""

import asyncio
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import List, Optional

import numpy as np

from src.utils.config import get_config
from src.utils.logger import get_logger

logger = get_logger(__name__)

SUPPORTED_PROVIDERS = ("fastembed", "sentence-transformers")


def model_cache_dir() -> Path:
    """Return the directory that holds downloaded embedding models.

    Order: ELEFANTE_MODEL_CACHE_DIR, HF_HUB_CACHE, HUGGINGFACE_HUB_CACHE,
    ``$HF_HOME/hub``, then ``~/.cache/huggingface/hub``. This is the layout the
    Hugging Face tools use, so a model already downloaded there is reused.
    """
    for name in ("ELEFANTE_MODEL_CACHE_DIR", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        value = os.environ.get(name, "").strip()
        if value:
            return Path(value).expanduser()
    hf_home = os.environ.get("HF_HOME", "").strip()
    base = Path(hf_home).expanduser() if hf_home else Path.home() / ".cache" / "huggingface"
    return base / "hub"


class EmbeddingService:
    """
    Service for generating text embeddings

    Supports:
    - fastembed / ONNX (local)
    """
    
    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None):
        """
        Initialize embedding service
        
        Args:
            provider: "fastembed" (or the legacy alias "sentence-transformers")
            model: Model name (provider-specific)
        """
        self.config = get_config()
        self.provider = provider or self.config.elefante.embeddings.provider
        self.model_name = model or self.config.elefante.embeddings.model
        self.device = self.config.elefante.embeddings.device
        self.batch_size = self.config.elefante.embeddings.batch_size
        self.normalize = self.config.elefante.embeddings.normalize
        
        self._model = None
        self._dimension = None
        
        logger.info(
            "initializing_embedding_service",
            provider=self.provider,
            model=self.model_name,
            device=self.device
        )
    
    def _check_provider(self) -> None:
        if self.provider not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unsupported embedding provider: {self.provider}. "
                "Elefante is local-only; use provider='fastembed'."
            )

    def _load_model(self):
        """Load the embedding model (lazy loading)"""
        if self._model is not None:
            return

        self._check_provider()
        self._load_fastembed()

    def _load_fastembed(self):
        """Load the fastembed (ONNX) model from the Hugging Face hub cache."""
        try:
            from fastembed import TextEmbedding
        except ImportError:
            logger.error("fastembed_not_installed")
            raise ImportError(
                "fastembed not installed. Install with: pip install fastembed"
            )

        if self.device != "cpu":
            logger.warning(
                "embedding_device_ignored", requested=self.device, used="cpu"
            )

        cache_dir = model_cache_dir()
        try:
            logger.info(
                "loading_embedding_model",
                model=self.model_name,
                cache_dir=str(cache_dir),
            )
            # LAW #6: STDOUT PURITY - Redirect 3rd party library prints to stderr
            with redirect_stdout(sys.stderr):
                self._model = TextEmbedding(
                    model_name=self.model_name, cache_dir=str(cache_dir)
                )
            self._dimension = int(self._model.embedding_size)

            logger.info(
                "embedding_model_loaded",
                model=self.model_name,
                dimension=self._dimension,
            )
        except Exception as e:
            self._model = None
            logger.error("failed_to_load_model", error=str(e))
            raise

    async def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for a single text
        
        Args:
            text: Text to embed
            
        Returns:
            Embedding vector as list of floats
        """
        embeddings = await self.generate_embeddings_batch([text])
        return embeddings[0]
    
    async def generate_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embedding vectors
        """
        if not texts:
            return []
        
        # BUG-010: model MUST be pre-loaded in server.py __main__ before
        # asyncio.run().  Reaching this branch at runtime means the pre-load
        # was bypassed — log a critical warning so the failure is not silent.
        # asyncio.to_thread() does NOT fix the deadlock; it only moves it.
        if self._model is None:
            logger.critical(
                "embedding_model_not_preloaded",
                warning="BUG-010: _load_model() was not called before asyncio.run(). "
                        "This path is deadlock-prone under anyio+piped stdio on Windows. "
                        "Ensure server.py __main__ calls _load_model() before asyncio.run().",
            )
            await asyncio.to_thread(self._load_model)
        
        logger.debug("generating_embeddings", count=len(texts))
        
        self._check_provider()

        embeddings = await self._generate_fastembed_batch(texts)
        
        logger.debug("embeddings_generated", count=len(embeddings))
        return embeddings
    
    async def _generate_fastembed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings with fastembed; vectors are L2-normalised when configured."""

        def _encode():
            vectors: List[List[float]] = []
            for raw in self._model.embed(texts, batch_size=self.batch_size):
                vector = np.asarray(raw, dtype=np.float64)
                if self.normalize:
                    norm = np.linalg.norm(vector)
                    if norm > 0:
                        vector = vector / norm
                vectors.append(vector.tolist())
            return vectors

        # Run in thread pool to avoid blocking the event loop (BUG-010).
        return await asyncio.to_thread(_encode)
    
    def get_embedding_dimension(self) -> int:
        """
        Get the dimension of embeddings produced by this service
        
        Returns:
            Embedding dimension
        """
        if self._dimension is None:
            self._load_model()
        return self._dimension
    
    async def compute_similarity(
        self, embedding1: List[float], embedding2: List[float]
    ) -> float:
        """
        Compute cosine similarity between two embeddings
        
        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector
            
        Returns:
            Cosine similarity score (0-1)
        """
        vec1 = np.array(embedding1)
        vec2 = np.array(embedding2)
        
        # Cosine similarity
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        similarity = dot_product / (norm1 * norm2)
        return float(similarity)
    
    def __repr__(self) -> str:
        return f"EmbeddingService(provider={self.provider}, model={self.model_name})"


# Global embedding service instance
_embedding_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """
    Get global embedding service instance
    
    Returns:
        EmbeddingService: Global embedding service
    """
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service


def reset_embedding_service():
    """Reset global embedding service (useful for testing)"""
    global _embedding_service
    _embedding_service = None
