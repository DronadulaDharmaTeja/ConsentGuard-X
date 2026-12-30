"""Single Railway web replica. Keep the short-lived rate counters on loopback."""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.config import Settings
from app.database import database


def migrate():
    settings = Settings()
    if not settings.cg_direct_only:
        raise RuntimeError("This image supports direct action requests only")
    engine = database(settings)
    try:
        for attempt in range(40):
            try:
                with engine.connect() as connection:
                    connection.execute(text("SELECT 1"))
                break
            except (SQLAlchemyError, OSError):
                if attempt == 39:
                    raise RuntimeError("Database did not become ready") from None
                time.sleep(3)
    finally:
        engine.dispose()
    subprocess.run([sys.executable, "-m", "alembic", "-c", "backend/alembic.ini",
                    "upgrade", "head"], check=True)


if __name__ == "__main__":
    migrate()
    cache = subprocess.Popen(["redis-server", "--bind", "127.0.0.1", "--save", "",
                              "--appendonly", "no", "--dir", "/tmp", "--maxmemory", "24mb",
                              "--maxmemory-policy", "noeviction"], env={"PATH": os.environ["PATH"]})
    try:
        import uvicorn
        from fastapi.staticfiles import StaticFiles
        from app.main import app

        app.mount("/", StaticFiles(directory="public", html=True), name="console")
        uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")),
                    access_log=False, proxy_headers=False)
    finally:
        cache.terminate()
        cache.wait(timeout=8)

