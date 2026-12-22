#!/usr/bin/env python3
"""Stage the pure-Python wheel and static 80x25 canvas page for browser deployment."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "build" / "wasm"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", str(OUT_DIR)], check=True)
    shutil.copy2(ROOT / "web" / "index.html", OUT_DIR / "index.html")
    shutil.copy2(ROOT / "emu8086_linux.py", OUT_DIR / "emu8086_linux.py")
    print(f"Staged browser build in {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

