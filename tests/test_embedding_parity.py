# ─────────────────────────────────────────────────────────────────────────────
# TEST    : tests/test_embedding_parity.py
# PROVES  : The fastembed (ONNX) backend produces the same vectors as the
#           sentence-transformers + torch backend that wrote existing memories,
#           so memories stored before 2.17 keep matching after the switch.
# RUN     : pytest tests/test_embedding_parity.py -v
# WHEN    : After changing the embedding backend, model, or fastembed version.
# NOTE    : Needs the real model in the Hugging Face cache; skipped when it is
#           not cached. Never downloads during tests (CI loads it once first).
# ─────────────────────────────────────────────────────────────────────────────
"""Parity between the old and the new embedding backends, on real vectors."""

import json
from pathlib import Path

import numpy as np
import pytest

from src.core.embeddings import EmbeddingService, model_cache_dir

REFERENCE = Path(__file__).parent / "fixtures" / "gte_base_reference_vectors.json"
MIN_COSINE = 0.999


@pytest.fixture(scope="module")
def reference():
    return json.loads(REFERENCE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def real_service():
    service = EmbeddingService(model="thenlper/gte-base")
    try:
        service._load_model()
    except Exception as error:  # model not cached and offline, or fastembed missing
        pytest.skip(f"gte-base is not cached; real-model parity was not run ({error})")
    return service


def _unit(matrix):
    matrix = np.asarray(matrix, dtype=np.float64)
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


@pytest.mark.asyncio
async def test_new_backend_matches_stored_vectors(reference, real_service):
    old = _unit(reference["vectors"])
    new = _unit(await real_service.generate_embeddings_batch(reference["texts"]))

    cosine = (old * new).sum(axis=1)

    assert old.shape == new.shape == (10, 768)
    assert cosine.min() >= MIN_COSINE, cosine.tolist()


@pytest.mark.asyncio
async def test_new_backend_keeps_every_retrieval_ranking(reference, real_service):
    old = _unit(reference["vectors"])
    new = _unit(await real_service.generate_embeddings_batch(reference["texts"]))

    old_order = np.argsort(-(old @ old.T), axis=1).tolist()
    new_order = np.argsort(-(new @ new.T), axis=1).tolist()

    assert new_order == old_order


@pytest.mark.asyncio
async def test_service_vectors_are_unit_length(reference, real_service):
    vectors = np.asarray(await real_service.generate_embeddings_batch(reference["texts"][:3]))

    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-9)


def test_reference_fixture_is_intact(reference):
    assert len(reference["texts"]) == len(reference["vectors"]) == 10
    assert all(len(vector) == 768 for vector in reference["vectors"])
    assert "sentence-transformers" in reference["source"]


def test_model_cache_resolves_to_a_directory_path():
    assert model_cache_dir().name  # never empty; layout is <hf home>/hub
