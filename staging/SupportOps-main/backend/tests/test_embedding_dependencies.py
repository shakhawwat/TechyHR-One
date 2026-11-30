from __future__ import annotations

import builtins
import sys

import pytest

from app.core.config import settings
from app.services.embedding import (
    DeterministicHashEmbeddingProvider,
    OptionalEmbeddingDependencyError,
    SentenceTransformerEmbeddingProvider,
    get_embedding_provider,
)


@pytest.fixture(autouse=True)
def clear_cached_embedding_provider() -> None:
    get_embedding_provider.cache_clear()
    yield
    get_embedding_provider.cache_clear()


@pytest.mark.asyncio
async def test_deterministic_embeddings_work_without_sentence_transformers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "embedding_provider", "deterministic")
    sys.modules.pop("sentence_transformers", None)

    provider = get_embedding_provider()
    embedding = await provider.embed_text("shipping delay")

    assert isinstance(provider, DeterministicHashEmbeddingProvider)
    assert len(embedding) == settings.embedding_dimension
    assert "sentence_transformers" not in sys.modules


def test_normal_backend_embedding_import_does_not_import_sentence_transformers() -> None:
    sys.modules.pop("sentence_transformers", None)

    __import__("app.services.embedding")

    assert "sentence_transformers" not in sys.modules


def test_local_embedding_provider_missing_dependency_fails_clearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_import = builtins.__import__

    def import_without_sentence_transformers(
        name: str,
        *args: object,
        **kwargs: object,
    ) -> object:
        if name == "sentence_transformers":
            raise ModuleNotFoundError(
                "No module named 'sentence_transformers'"
            )
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_sentence_transformers)

    provider = SentenceTransformerEmbeddingProvider(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        expected_dimension=384,
        batch_size=1,
    )
    assert "sentence_transformers" not in sys.modules

    with pytest.raises(OptionalEmbeddingDependencyError) as exc:
        provider._load_model_sync()

    assert "backend/requirements-ml.txt" in str(exc.value)
    assert "EMBEDDING_PROVIDER=local" in str(exc.value)
