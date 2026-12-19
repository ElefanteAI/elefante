"""Regression coverage for the local embedding-runtime contract."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from src.core.embeddings import EmbeddingService, model_cache_dir


class FakeTextEmbedding:
    """Stands in for fastembed.TextEmbedding; records how it was constructed."""

    instances = []

    def __init__(self, model_name, cache_dir=None, **kwargs):
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.kwargs = kwargs
        self.embedding_size = 768
        FakeTextEmbedding.instances.append(self)

    def embed(self, texts, batch_size=256, **kwargs):
        # Deliberately not unit length, to prove the service normalises.
        for index, _ in enumerate(texts):
            vector = np.zeros(768)
            vector[index % 768] = 3.0
            yield vector


@pytest.fixture
def fake_fastembed(monkeypatch):
    FakeTextEmbedding.instances = []
    monkeypatch.setitem(
        sys.modules, "fastembed", SimpleNamespace(TextEmbedding=FakeTextEmbedding)
    )
    return FakeTextEmbedding


def test_loader_reports_dimension_and_uses_configured_model(fake_fastembed):
    service = EmbeddingService(model="thenlper/gte-base")

    service._load_model()

    assert service.get_embedding_dimension() == 768
    assert service._model.model_name == "thenlper/gte-base"


def test_loader_reads_the_hugging_face_cache(fake_fastembed, monkeypatch, tmp_path):
    for name in ("ELEFANTE_MODEL_CACHE_DIR", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    service = EmbeddingService(model="thenlper/gte-base")

    service._load_model()

    assert Path(service._model.cache_dir) == tmp_path / "hf" / "hub"


@pytest.mark.parametrize(
    ("variable", "expected"),
    [
        ("ELEFANTE_MODEL_CACHE_DIR", "elefante-cache"),
        ("HF_HUB_CACHE", "hub-cache"),
    ],
)
def test_model_cache_dir_override_order(monkeypatch, tmp_path, variable, expected):
    for name in ("ELEFANTE_MODEL_CACHE_DIR", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "HF_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(variable, str(tmp_path / expected))

    assert model_cache_dir() == tmp_path / expected


def test_elefante_override_beats_hf_hub_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    monkeypatch.setenv("ELEFANTE_MODEL_CACHE_DIR", str(tmp_path / "mine"))

    assert model_cache_dir() == tmp_path / "mine"


@pytest.mark.asyncio
async def test_vectors_are_unit_length(fake_fastembed):
    service = EmbeddingService(model="thenlper/gte-base")
    service._load_model()

    vectors = await service.generate_embeddings_batch(["a", "b", "c"])

    assert len(vectors) == 3
    for vector in vectors:
        assert len(vector) == 768
        assert abs(float(np.linalg.norm(vector)) - 1.0) < 1e-9


@pytest.mark.asyncio
async def test_empty_batch_returns_nothing(fake_fastembed):
    service = EmbeddingService(model="thenlper/gte-base")

    assert await service.generate_embeddings_batch([]) == []


@pytest.mark.parametrize("provider", ["fastembed", "sentence-transformers"])
def test_both_provider_names_select_the_same_backend(fake_fastembed, provider):
    service = EmbeddingService(provider=provider, model="thenlper/gte-base")

    service._load_model()

    assert isinstance(service._model, FakeTextEmbedding)


def test_unknown_provider_is_refused(fake_fastembed):
    service = EmbeddingService(provider="openai", model="thenlper/gte-base")

    with pytest.raises(ValueError, match="Unsupported embedding provider"):
        service._load_model()


def test_missing_package_gives_an_actionable_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "fastembed", None)
    service = EmbeddingService(model="thenlper/gte-base")

    with pytest.raises(ImportError, match="pip install fastembed"):
        service._load_model()
    assert service._model is None


def test_failed_load_leaves_service_retryable(monkeypatch):
    class Broken:
        def __init__(self, *args, **kwargs):
            raise OSError("model files missing")

    monkeypatch.setitem(sys.modules, "fastembed", SimpleNamespace(TextEmbedding=Broken))
    service = EmbeddingService(model="thenlper/gte-base")

    with pytest.raises(OSError):
        service._load_model()
    assert service._model is None
