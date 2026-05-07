import hashlib
import hmac
import secrets

_ALGO = "pbkdf2_sha256"
_ITERATIONS = 390000


def hash_password(raw_password: str) -> str:
    """Return salted PBKDF2 hash string for storage."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        raw_password.encode("utf-8"),
        salt.encode("utf-8"),
        _ITERATIONS,
    ).hex()
    return f"{_ALGO}${_ITERATIONS}${salt}${digest}"


def is_password_hashed(value: str) -> bool:
    parts = value.split("$")
    if len(parts) != 4:
        return False
    algo, iterations, salt, digest = parts
    return (
        algo == _ALGO
        and iterations.isdigit()
        and len(salt) >= 16
        and len(digest) == 64
    )


def verify_password(raw_password: str, stored_hash: str) -> bool:
    if not is_password_hashed(stored_hash):
        return False
    _algo, iterations, salt, expected_digest = stored_hash.split("$")
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        raw_password.encode("utf-8"),
        salt.encode("utf-8"),
        int(iterations),
    ).hex()
    return hmac.compare_digest(digest, expected_digest)
