"""Pytest configuration for ncap_brain tests."""

import sys
from pathlib import Path

# Add the parent directory (containing ncap_p0) to Python path
parent_dir = Path(__file__).parent.parent
if str(parent_dir) not in sys.path:
    sys.path.insert(0, str(parent_dir))

# Also add ncap_brain src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))