from app.security import decrypt_value, encrypt_value, hash_password, verify_password


def test_encrypt_decrypt_round_trip():
    secret = "super-secret-api-key-value"
    token = encrypt_value(secret)
    assert token != secret
    assert decrypt_value(token) == secret


def test_password_hash_and_verify():
    hashed = hash_password("correct-horse")
    assert verify_password("correct-horse", hashed)
    assert not verify_password("wrong-password", hashed)
