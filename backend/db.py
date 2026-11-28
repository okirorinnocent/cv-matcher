"""Database helpers: connection, schema, password hashing (standard library only)."""
import hashlib, hmac, os, sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "database" / "app.db"
UPLOAD_DIR = BASE / "database" / "uploads"
SCHEMA = BASE / "database" / "schema.sql"


def connect():
    # check_same_thread=False because FastAPI may use different threads per request
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row          # lets us write row["name"]
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    conn.executescript(SCHEMA.read_text())
    conn.commit()
    conn.close()


def hash_password(password):
    """PBKDF2 + random salt. Never store plain passwords!"""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return salt.hex() + "$" + dk.hex()


def verify_password(password, stored):
    salt_hex, dk_hex = stored.split("$")
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 100_000)
    return hmac.compare_digest(dk.hex(), dk_hex)
