import pyotp

from app.security import (
    decrypt_mfa_secret, encrypt_mfa_secret, hash_password, new_temporary_passphrase,
    new_totp_secret, verify_password, verify_totp,
)


def test_argon2_password_verification():
    encoded = hash_password("Very-strong-local-password-7!")
    assert encoded.startswith("$argon2id$")
    assert verify_password(encoded, "Very-strong-local-password-7!")
    assert not verify_password(encoded, "incorrect")


def test_temporary_passphrase_has_six_words_and_random_suffix():
    phrase = new_temporary_passphrase()
    assert len(phrase.split("-")) == 7
    assert len(phrase) >= 40
    assert phrase != new_temporary_passphrase()


def test_totp_encryption_and_replay_protection():
    secret = new_totp_secret()
    recovered = decrypt_mfa_secret(encrypt_mfa_secret(secret))
    code = pyotp.TOTP(recovered).now()
    step = verify_totp(recovered, code, None)
    assert step is not None
    assert verify_totp(recovered, code, step) is None
