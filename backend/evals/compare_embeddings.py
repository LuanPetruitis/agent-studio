"""Compares embedding models with questions in Portuguese whose right answer is known.

uv run python -m evals.compare_embeddings <folder with one subfolder per model>
"""

import json
import re
import resource
import sys
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
from tokenizers import Padding, Tokenizer, Truncation

from app.core.onnx import onnxruntime

Vectors = np.ndarray

# What each model expects before the text, and how it turns many vectors into one
SETTINGS = {
    "e5": ("query: ", "passage: ", "mean", 1),
    "bge-m3-full": ("", "", "first", 1),
    "bge-m3": ("", "", "first", 1),  # the same model with rounded numbers
}


def load(folder: Path, pooling: str, padding: int) -> Callable[[list[str]], Vectors]:
    tokenizer = Tokenizer.from_file(folder / "tokenizer.json")
    tokenizer.truncation = Truncation(max_length=512)
    tokenizer.padding = Padding(pad_id=padding, pad_token="<pad>")
    encoder = tokenizer.compile()
    model = onnxruntime.InferenceSession(folder / "model.onnx", providers=["CPUExecutionProvider"])
    names = {item.name for item in model.get_inputs()}

    def embed(texts: list[str]) -> Vectors:
        encoded = encoder.encode_batch(texts)
        ids = np.array([item.ids for item in encoded], dtype=np.int64)
        mask = np.array([item.attention_mask for item in encoded], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        output = model.run(None, {k: v for k, v in inputs.items() if k in names})[0]
        if pooling == "mean":
            weights = mask[:, :, None]
            vectors = (output * weights).sum(axis=1) / weights.sum(axis=1)
        else:
            vectors = output[:, 0]
        normalized: Vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        return normalized

    return embed


def common_words(questions: list[str], texts: list[str]) -> Vectors:
    """The simplest search: rare words that appear in both sides count more."""

    def words(text: str) -> set[str]:
        return set(re.findall(r"\w{3,}", text.lower()))

    sets = [words(text) for text in texts]
    everything = sorted(set().union(*sets))
    weight = {w: np.log(len(texts) / sum(w in s for s in sets)) for w in everything}
    return np.array([[sum(weight[w] for w in words(q) & s) for s in sets] for q in questions])


def report(name: str, scores: Vectors, extra: str = "") -> None:
    right = np.diag(scores)[:, None]
    # Ties count against: a search that finds nothing must not look good
    position = (scores >= right).sum(axis=1)
    print(
        f"{name:8} first {np.mean(position == 1):4.0%}  top 3 {np.mean(position <= 3):4.0%}"
        f"  top 5 {np.mean(position <= 5):4.0%}  MRR {np.mean(1 / position):.2f}  {extra}"
    )


def main() -> None:
    items = json.loads(Path(__file__).with_name("search_pt.json").read_text())["items"]
    texts, questions = [item[0] for item in items], [item[1] for item in items]
    print(f"{len(items)} questions")
    report("words", common_words(questions, texts))
    chosen = sys.argv[2:] or list(SETTINGS)
    for name in chosen:
        query, passage, pooling, padding = SETTINGS[name]
        embed = load(Path(sys.argv[1], name), pooling, padding)
        found = embed([passage + t for t in texts])
        asked = embed([query + q for q in questions])
        long_text = passage + " ".join(texts)[:1600]
        start = time.perf_counter()
        for _ in range(5):
            embed([long_text])
        chunk = (time.perf_counter() - start) / 5
        memory = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        memory //= 1024**2 if sys.platform == "darwin" else 1024
        report(
            name,
            asked @ found.T,
            f"{found.shape[1]} numbers  {chunk * 1000:.0f} ms per chunk  {memory} MB",
        )


if __name__ == "__main__":
    main()
