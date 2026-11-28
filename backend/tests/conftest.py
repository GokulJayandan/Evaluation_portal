import sys
from pathlib import Path

# Helps workspace-local embedded Python locate this backend package in isolated mode.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
