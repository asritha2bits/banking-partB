"""Convenience entry point so `python evaluate.py --model ... --prompt-version ...` works from the repo root."""
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).parent / "eval" / "evaluate.py"), run_name="__main__")
