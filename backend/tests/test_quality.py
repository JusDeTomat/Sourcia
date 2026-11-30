"""Answer quality guard: the evaluation sets in backend/eval must keep their scores.

Each set runs in its own process and data folder (see eval/run.py). Raise the thresholds when quality improves;
never lower them to make a change pass.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(("option", "minimum"), [("", 0.90), ("--holdout", 0.90), ("--typos", 0.95)])
def test_evaluation_score(option, minimum):
    args = [sys.executable, "-m", "eval.run"] + ([option] if option else [])
    out = subprocess.run(args, cwd=BACKEND, capture_output=True, text=True, timeout=120).stdout
    score = float(re.search(r"SCORE=([0-9.]+)", out).group(1))
    assert score >= minimum, out
