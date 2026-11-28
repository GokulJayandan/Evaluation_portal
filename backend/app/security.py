import hashlib
import hmac
import secrets
import base64
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
import pyotp

from .config import get_settings

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def keyed_hash(value: str) -> bytes:
    key = get_settings().session_secret.get_secret_value().encode()
    return hmac.new(key, value.encode(), hashlib.sha256).digest()


def new_session_secret() -> str:
    return secrets.token_urlsafe(32)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


_WORDS = "amber anchor apple april atlas autumn bamboo beacon birch blue breeze brook canyon cedar cherry cloud cobalt comet coral cricket crystal dawn delta dune ember fern field finch flint forest frost garden ginger glade gold harbor hazel island ivory juniper kite lagoon lantern lemon lilac maple meadow mercury mint mist moon moss mountain nectar nickel north ocean olive orbit orchid otter pebble pepper pine planet plum quartz quiet river robin saffron sage satin silver sky slate solar sparrow spruce star stone summit sunset thyme timber topaz tulip velvet violet walnut willow winter wren yellow zenith".split()


def new_temporary_passphrase() -> str:
    # Six independent words (~38 bits) plus a 12-character random suffix (>70 more bits).
    phrase = "-".join(secrets.choice(_WORDS) for _ in range(6))
    suffix = secrets.token_urlsafe(9)[:12].replace("-", "A")
    return f"{phrase}-{suffix}"


def session_expiries() -> tuple[datetime, datetime]:
    now = datetime.now(UTC)
    cfg = get_settings()
    return now + timedelta(minutes=cfg.session_idle_minutes), now + timedelta(hours=cfg.session_absolute_hours)


def credential_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(hours=get_settings().temporary_credential_hours)


def _mfa_cipher() -> Fernet:
    raw = get_settings().mfa_encryption_secret.get_secret_value().encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw).digest()))


def encrypt_mfa_secret(secret: str) -> bytes:
    return _mfa_cipher().encrypt(secret.encode())


def decrypt_mfa_secret(ciphertext: bytes) -> str:
    return _mfa_cipher().decrypt(ciphertext).decode()


def new_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp(secret: str, code: str, last_used_step: int | None) -> int | None:
    totp = pyotp.TOTP(secret)
    now_step = int(datetime.now(UTC).timestamp() // totp.interval)
    for step in (now_step - 1, now_step, now_step + 1):
        if step > (last_used_step or -1) and hmac.compare_digest(totp.at(step * totp.interval), code):
            return step
    return None
