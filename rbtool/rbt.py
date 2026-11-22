#!/usr/bin/env python3
"""RB Toolkit — point d'entrée. python3 rbt.py -h"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rbt.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
