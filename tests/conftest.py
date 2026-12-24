import os
from pathlib import Path

# Provide a safe dummy DATABASE_URL for unit tests when no .env is present.
if not Path(".env").exists():
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+psycopg://test_user:test_pass@localhost:5435/test_db",
    )
