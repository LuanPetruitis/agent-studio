import os
import re
from pathlib import Path

import app.core.onnx  # noqa: F401

BACKEND = Path(__file__).resolve().parents[2]


def test_nothing_is_sent_to_the_maker_of_the_library() -> None:
    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"


def test_the_library_is_only_imported_with_the_telemetry_off() -> None:
    importing = {
        str(path.relative_to(BACKEND))
        for folder in ("app", "evals", "scripts")
        for path in (BACKEND / folder).rglob("*.py")
        if re.search(r"^\s*(import|from) onnxruntime", path.read_text(), re.MULTILINE)
    }
    assert importing == {"app/core/onnx.py"}
