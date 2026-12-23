"""The only place that imports onnxruntime, which sends usage data to Microsoft by default.

The variable has to exist before the library loads: turning it off later is too late.
"""

import os

os.environ["ORT_DISABLE_TELEMETRY"] = "1"

import onnxruntime

__all__ = ["onnxruntime"]
