import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("TIMEKEEPING_DB_PATH", str(BASE_DIR / "timekeeping.db")))
JWT_SECRET = os.getenv("TIMEKEEPING_JWT_SECRET", "timekeeping-dev-secret-change-in-prod-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24
QR_ROTATION_SECONDS = 30
