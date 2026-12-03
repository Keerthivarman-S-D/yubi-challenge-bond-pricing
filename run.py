#!/usr/bin/env python3
"""Zero-setup entry point: `python3 run.py [demo|verify|bench|serve]`.

Puts `src/` on the path so no install, no PYTHONPATH and no build step is
needed. Equivalent to `make run`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from bondengine.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["demo"]))
