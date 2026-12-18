import sys
from pathlib import Path

# make tests/ importable (fakes.py, shared fixtures in test_domain.py)
sys.path.insert(0, str(Path(__file__).parent))
