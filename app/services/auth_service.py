import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional

from ..database import get_db


def _get_secret_key() -> str:
    """Return independent HMAC signing key (never reuse APP_PASSWORD)."""
    env_secret = os.getenv("SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret
    with get_db() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'session_secret'").fetchone()
        if row and row["value"]:
            return row["value"]
        gen = secrets.token_hex(32)
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES ('session_secret', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (gen,),
        )
        return gen


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, hex_dk = stored_hash.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), hex_dk)
    except Exception:
        return False


def create_signed_token(payload: Dict[str, Any], ttl_seconds: int = 86400 * 14) -> str:
    data = {**payload, "exp": int(time.time()) + ttl_seconds}
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(_get_secret_key().encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_signed_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.rsplit(".", 1)
        expected = hmac.new(_get_secret_key().encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def verify_admin_password(input_password: str) -> bool:
    configured = os.getenv("APP_PASSWORD", "").strip()
    if not configured:
        with get_db() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = 'admin_password'").fetchone()
            configured = (row["value"] if row else "").strip()
    # Never allow a hardcoded default admin password in production!
    if not configured:
        return False
    return hmac.compare_digest(input_password.strip(), configured)
