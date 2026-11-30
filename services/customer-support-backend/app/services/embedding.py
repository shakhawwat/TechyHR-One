import asyncio
import hashlib
import math
import re
from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any

from app.core.config import settings


class OptionalEmbeddingDependencyError(RuntimeError):
    """Raised when an optional embedding provider dependency is missing."""


class EmbeddingProvider(ABC):
    model_name: str
    dimension: int

    @abstractmethod
    async def embed_text(
        self,
        text: str,
    ) -> list[float]:
        raise NotImplementedError

    @abstractmethod
    async def embed_many(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        raise NotImplementedError


class DeterministicHashEmbeddingProvider(
    EmbeddingProvider,
):
    def __init__(
        self,
        *,
        dimension: int,
        model_name: str,
    ) -> None:
        self.dimension = dimension
        self.model_name = model_name

    @staticmethod
    def tokenize(
        text: str,
    ) -> list[str]:
        return re.findall(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]+",
            text.lower(),
        )

    async def embed_text(
        self,
        text: str,
    ) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = self.tokenize(text)

        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.sha256(
                token.encode("utf-8")
            ).digest()

            index = int.from_bytes(
                digest[:8],
                byteorder="big",
            ) % self.dimension

            sign = (
                1.0
                if digest[8] % 2 == 0
                else -1.0
            )

            weight = 1.0 + (
                digest[9] / 255.0
            )

            vector[index] += sign * weight

        magnitude = math.sqrt(
            sum(value * value for value in vector)
        )

        if magnitude == 0:
            return vector

        return [
            value / magnitude
            for value in vector
        ]

    async def embed_many(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        return [
            await self.embed_text(text)
            for text in texts
        ]


class SentenceTransformerEmbeddingProvider(
    EmbeddingProvider,
):
    def __init__(
        self,
        *,
        model_name: str,
        device: str,
        expected_dimension: int,
        batch_size: int,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.dimension = expected_dimension
        self.batch_size = batch_size
        self._model: Any | None = None
        self._load_lock = asyncio.Lock()

    def _load_model_sync(self) -> Any:
        try:
            from sentence_transformers import (
                SentenceTransformer,
            )
        except ModuleNotFoundError as exc:
            raise OptionalEmbeddingDependencyError(
                "The local sentence-transformer embedding provider requires "
                "optional ML dependencies. Install "
                "backend/requirements-ml.txt before using "
                "EMBEDDING_PROVIDER=local or "
                "EMBEDDING_PROVIDER=sentence-transformers."
            ) from exc

        model = SentenceTransformer(
            self.model_name,
            device=self.device,
        )

        actual_dimension = (
            model.get_sentence_embedding_dimension()
        )

        if actual_dimension != self.dimension:
            raise ValueError(
                "Embedding dimension mismatch: "
                f"configured={self.dimension}, "
                f"model={actual_dimension}, "
                f"model_name={self.model_name}"
            )

        return model

    async def _get_model(self) -> Any:
        if self._model is not None:
            return self._model

        async with self._load_lock:
            if self._model is None:
                self._model = await asyncio.to_thread(
                    self._load_model_sync,
                )

        return self._model

    def _encode_sync(
        self,
        model: Any,
        texts: list[str],
    ) -> list[list[float]]:
        embeddings = model.encode(
            texts,
            batch_size=self.batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )

        return [
            [
                float(value)
                for value in embedding.tolist()
            ]
            for embedding in embeddings
        ]

    async def embed_many(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        if not texts:
            return []

        model = await self._get_model()

        embeddings = await asyncio.to_thread(
            self._encode_sync,
            model,
            texts,
        )

        for embedding in embeddings:
            if len(embedding) != self.dimension:
                raise ValueError(
                    "Generated embedding has incorrect "
                    f"dimension: {len(embedding)}"
                )

        return embeddings

    async def embed_text(
        self,
        text: str,
    ) -> list[float]:
        embeddings = await self.embed_many([text])
        return embeddings[0]


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    provider_name = (
        settings.embedding_provider
        .strip()
        .lower()
    )

    if provider_name == "deterministic":
        return DeterministicHashEmbeddingProvider(
            dimension=settings.embedding_dimension,
            model_name=settings.embedding_model,
        )

    if provider_name in {
        "sentence_transformers",
        "sentence-transformers",
        "local",
    }:
        return SentenceTransformerEmbeddingProvider(
            model_name=settings.local_embedding_model,
            device=settings.local_embedding_device,
            expected_dimension=(
                settings.embedding_dimension
            ),
            batch_size=(
                settings.local_embedding_batch_size
            ),
        )

    raise ValueError(
        "Unsupported embedding provider: "
        f"{settings.embedding_provider}"
    )
