import hashlib
import hmac
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Set

import bcrypt

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
IMAGES_DIR = STATIC_DIR / "img"


def now() -> datetime:
    """Fecha actual en UTC, sin microsegundos (2026-10-12T21:00:00Z)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


BCRYPT_ROUNDS = int(os.environ.get("BCRYPT_ROUNDS", "12"))  # costo: cada +1 duplica el tiempo (las pruebas usan 4)
BCRYPT_MAX_BYTES = 72  # bcrypt solo usa los primeros 72 bytes


def hash_password(password: str) -> str:
    """bcrypt con sal aleatoria: "$2b$12$..." (la sal va dentro del hash)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    raw = password.encode("utf-8")
    if stored_hash.startswith("$2"):
        if len(raw) > BCRYPT_MAX_BYTES:
            return False  # nunca se pudo guardar una contraseña así
        return bcrypt.checkpw(raw, stored_hash.encode("ascii"))
    # Formato viejo (SHA-256 sin sal) de bases creadas antes de usar bcrypt
    return hmac.compare_digest(hashlib.sha256(raw).hexdigest(), stored_hash)


def needs_rehash(stored_hash: str) -> bool:
    return not stored_hash.startswith("$2")


def slugify(text: str) -> str:
    """'Mi viaje a Chiapas!' -> 'mi-viaje-a-chiapas'."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug or "post"


def generate_slug(title: str, taken: Set[str]) -> str:
    """Slug único: si 'mi-viaje' ya existe, devuelve 'mi-viaje-2', 'mi-viaje-3'..."""
    base = slugify(title)
    slug = base
    counter = 2
    while slug in taken:
        slug = f"{base}-{counter}"
        counter += 1
    return slug
