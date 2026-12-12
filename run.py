#!/usr/bin/env python3
"""Convenience launcher for source checkouts."""
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from coldlanes.__main__ import main


if __name__ == "__main__":
    main()

