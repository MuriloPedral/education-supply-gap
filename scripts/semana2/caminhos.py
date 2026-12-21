import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.environ.get("RADAR_ZIPS", ROOT / "data/raw/semana2")).resolve()
BASE = ROOT / "data/auditoria/semana2"
BASE.mkdir(parents=True, exist_ok=True)
