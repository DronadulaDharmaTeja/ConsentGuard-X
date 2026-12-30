"""Create independent signing and storage keys once, preserving existing settings."""
from pathlib import Path
import secrets
from dotenv import dotenv_values, set_key

env = Path(__file__).resolve().parents[1] / ".env"
if not env.exists():
    raise SystemExit("Start scripts/services.py first to create .env")
if not dotenv_values(env).get("JWT_SECRET"):
    set_key(str(env), "JWT_SECRET", secrets.token_urlsafe(48))
if not dotenv_values(env).get("STORAGE_KEY"):
    set_key(str(env), "STORAGE_KEY", secrets.token_hex(32))
