import hashlib
import secrets


def hash_api_key(raw_key: str) -> str:
    """Return the SHA-256 hex digest of an API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new Tomato API key and return (raw_key, prefix, sha256_hash)."""
    token = secrets.token_urlsafe(24)
    raw_key = f"tomato_sk_{token}"
    key_prefix = raw_key[:16]
    return raw_key, key_prefix, hash_api_key(raw_key)
