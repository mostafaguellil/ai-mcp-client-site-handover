import hashlib
import hmac
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

HASH_PREFIX = "scrypt"
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
ENV_HASH = "SITE_HANDOVER_OWNER_PASSWORD_HASH"
ENV_DATA = "SITE_HANDOVER_DATA"
ENV_NOTES = "SITE_HANDOVER_NOTES"
ENV_OAUTH_STATE = "SITE_HANDOVER_OAUTH_STATE"


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_local_env() -> None:
    load_dotenv(project_root() / ".env", override=False)
    load_dotenv(Path.cwd() / ".env", override=False)


def generate_owner_password() -> str:
    return secrets.token_urlsafe(18)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"{HASH_PREFIX}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        prefix, salt_hex, digest_hex = stored_hash.split("$", 2)
        if prefix != HASH_PREFIX:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def owner_password_hash() -> str | None:
    value = os.environ.get(ENV_HASH, "").strip()
    return value or None


def default_oauth_state_path() -> Path:
    override = os.environ.get(ENV_OAUTH_STATE)
    if override:
        return Path(override)
    return Path.cwd() / "var" / "oauth.json"


def write_env_file(path: Path, password_hash: str) -> None:
    path.write_text(
        (
            "# Local secrets for this machine. Never commit this file.\n"
            f"{ENV_HASH}={password_hash}\n"
        ),
        encoding="utf-8",
    )
    path.chmod(0o600)
