#!/usr/bin/env python3
"""Lab entry for the OpenFGA install that ships in the image."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gateway.install_auth import main

if __name__ == "__main__":
    main()
