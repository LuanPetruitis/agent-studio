"""Turns text into numbers that represent its meaning. Runs on this computer: no key, no cost.

See docs/decisoes/009 for the comparison that chose the model.
"""

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Protocol

import numpy as np
from anyio import CapacityLimiter, to_thread
from fastapi import Depends, Request
from tokenizers import CompiledTokenizer, Tokenizer, Truncation

from app.core.onnx import onnxruntime
from app.services.chunking import Chunk

# Fixed by the model, and also by the column in the database
DIMENSIONS = 1024
# Far above the largest chunk, so the end of a text is never ignored in silence
MAX_TOKENS = 2_048

Vector = list[float]


class Embedder(Protocol):
    async def embed(self, texts: Sequence[str]) -> list[Vector]: ...


class LocalEmbedder:
    """BGE-M3. The model takes over 1 GB of memory, so it is loaded only when first used."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._loaded: tuple[CompiledTokenizer, onnxruntime.InferenceSession] | None = None
        self._turn = CapacityLimiter(1)

    async def embed(self, texts: Sequence[str]) -> list[Vector]:
        # One text at a time. Together they are not faster, and this model gives slightly
        # different numbers depending on the neighbors. It also lets a question go in the
        # middle of a big document
        return [
            await to_thread.run_sync(self._embed_one, text, limiter=self._turn) for text in texts
        ]

    def _load(self) -> tuple[CompiledTokenizer, onnxruntime.InferenceSession]:
        tokenizer = Tokenizer.from_file(self._folder / "tokenizer.json")
        tokenizer.truncation = Truncation(max_length=MAX_TOKENS)
        options = onnxruntime.SessionOptions()
        # Leave half of the processor for everything else
        options.intra_op_num_threads = max(1, (os.cpu_count() or 2) // 2)
        # Keeping the memory of the largest text for the next ones would only waste it
        options.enable_cpu_mem_arena = False
        model = onnxruntime.InferenceSession(
            self._folder / "model.onnx", options, providers=["CPUExecutionProvider"]
        )
        return tokenizer.compile(), model

    def _embed_one(self, text: str) -> Vector:
        if self._loaded is None:
            self._loaded = self._load()
        tokenizer, model = self._loaded
        encoding = tokenizer.encode(text)
        [tokens] = model.run(
            ["last_hidden_state"],
            {
                "input_ids": np.array([encoding.ids], dtype=np.int64),
                "attention_mask": np.array([encoding.attention_mask], dtype=np.int64),
            },
        )
        # This model was trained to put the meaning of the whole text in the first token
        vector = tokens[0, 0]
        # Same length for all: comparing two of them becomes a simple multiplication
        return [float(number) for number in vector / np.linalg.norm(vector)]


def text_to_embed(chunk: Chunk) -> str:
    """The headings tell what "It costs R$ 40" is about."""
    return "\n".join([" > ".join(chunk.headings), chunk.text]) if chunk.headings else chunk.text


def get_embedder(request: Request) -> Embedder:
    embedder: Embedder = request.app.state.embedder
    return embedder


EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
