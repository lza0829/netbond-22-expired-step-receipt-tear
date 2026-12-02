from __future__ import annotations
import os
from pathlib import Path

PROJECT_NAME = "配网栓"
DB_PATH = Path(os.environ.get("NETBOND_DB", str(Path(__file__).resolve().parents[2] / "data" / "netbond.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
