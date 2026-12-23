"""Downloads the embedding model: python scripts/download_model.py [folder]

Uses only the standard library, so the Docker build can run it before installing anything.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

# BGE-M3 (MIT license), with the numbers rounded to 8 bits: 0.6 GB instead of 2.3 GB.
# Fixed to one version, and checked: another file would make the saved vectors useless
SOURCE = "https://huggingface.co/Xenova/bge-m3/resolve/4de13258303883538bd53b696b452bf8099f0858"
FILES = {
    "model.onnx": (
        "onnx/model_int8.onnx",
        "a206e10e995aa2a833924bcd725ba5dd6c3425cd34bac3cf2b5677cd2a1c51d6",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790",
    ),
}
DEFAULT_FOLDER = Path(__file__).resolve().parent.parent / ".models" / "bge-m3"
PIECE = 1024 * 1024


def checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    for name, (remote, expected) in FILES.items():
        path = folder / name
        if path.exists() and checksum(path) == expected:
            print(f"{name}: already here")
            continue
        print(f"{name}: downloading")
        # Another name until it is checked: an interrupted download never looks ready
        partial = path.with_suffix(".partial")
        with (
            urllib.request.urlopen(f"{SOURCE}/{remote}", timeout=60) as response,
            partial.open("wb") as file,
        ):
            while piece := response.read(PIECE):
                file.write(piece)
        if checksum(partial) != expected:
            partial.unlink()
            raise SystemExit(f"{name}: the file is not the expected one")
        partial.replace(path)


if __name__ == "__main__":
    main()
