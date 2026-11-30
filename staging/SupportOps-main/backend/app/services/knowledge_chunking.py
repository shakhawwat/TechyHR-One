import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ChunkPayload:
    chunk_index: int
    heading: str | None
    content: str
    character_count: int
    token_count: int
    content_hash: str


def sha256_text(value: str) -> str:
    normalized = value.strip().encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()


def estimate_token_count(value: str) -> int:
    words = re.findall(r"\S+", value)
    return max(1, round(len(words) * 1.3))


def normalize_content(value: str) -> str:
    value = value.replace("\r\n", "\n")
    value = value.replace("\r", "\n")

    lines = [
        line.rstrip()
        for line in value.splitlines()
    ]

    return "\n".join(lines).strip()


def split_long_text(
    text: str,
    *,
    max_characters: int,
) -> list[str]:
    if len(text) <= max_characters:
        return [text]

    sentences = re.split(
        r"(?<=[.!?])\s+",
        text,
    )

    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()

        if not sentence:
            continue

        candidate = (
            f"{current} {sentence}".strip()
            if current
            else sentence
        )

        if len(candidate) <= max_characters:
            current = candidate
            continue

        if current:
            chunks.append(current)
            current = ""

        while len(sentence) > max_characters:
            split_at = sentence.rfind(
                " ",
                0,
                max_characters,
            )

            if split_at <= 0:
                split_at = max_characters

            chunks.append(
                sentence[:split_at].strip()
            )
            sentence = sentence[split_at:].strip()

        current = sentence

    if current:
        chunks.append(current)

    return chunks


def chunk_document(
    content: str,
    *,
    max_characters: int = 1200,
) -> list[ChunkPayload]:
    normalized = normalize_content(content)

    paragraphs = [
        paragraph.strip()
        for paragraph in re.split(
            r"\n\s*\n+",
            normalized,
        )
        if paragraph.strip()
    ]

    raw_chunks: list[tuple[str | None, str]] = []
    current_heading: str | None = None

    for paragraph in paragraphs:
        lines = paragraph.splitlines()

        if (
            len(lines) == 1
            and len(paragraph) <= 120
            and (
                paragraph.startswith("#")
                or paragraph.endswith(":")
                or paragraph.isupper()
            )
        ):
            current_heading = paragraph.lstrip("#").rstrip(":").strip()
            continue

        for piece in split_long_text(
            paragraph,
            max_characters=max_characters,
        ):
            raw_chunks.append(
                (
                    current_heading,
                    piece,
                )
            )

    if not raw_chunks and normalized:
        raw_chunks = [
            (None, piece)
            for piece in split_long_text(
                normalized,
                max_characters=max_characters,
            )
        ]

    return [
        ChunkPayload(
            chunk_index=index,
            heading=heading,
            content=chunk_content,
            character_count=len(chunk_content),
            token_count=estimate_token_count(
                chunk_content,
            ),
            content_hash=sha256_text(
                chunk_content,
            ),
        )
        for index, (
            heading,
            chunk_content,
        ) in enumerate(raw_chunks)
    ]
