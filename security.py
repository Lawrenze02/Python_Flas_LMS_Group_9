"""Password hashing (bcrypt) and field encryption (AES-256-GCM).

HASHING vs ENCRYPTION
- bcrypt is ONE-WAY. We can never get the password back from the hash.
  To log in, bcrypt.checkpw() hashes the typed password again and compares.
- AES-GCM is TWO-WAY. We encrypt the phone number and address before saving,
  and decrypt them when an authorized person views the profile.
"""
import os

import bcrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import config

SALT_ROUNDS = 12  # bcrypt work factor


# ---------- Passwords (bcrypt) ----------

def hash_password(password):
    salt = bcrypt.gensalt(rounds=SALT_ROUNDS)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def check_password(password, password_hash):
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


# ---------- Field encryption (AES-256-GCM) ----------
#   key        - 32 bytes from ENCRYPTION_KEY in .env (never in the code or GitHub)
#   IV / nonce - 12 random bytes, new for every encryption
#   auth tag   - 16 bytes; decryption fails if the data was changed
#   stored as  - "iv:tag:ciphertext" (hex)

def get_key():
    key_hex = config.ENCRYPTION_KEY or ""
    if len(key_hex) != 64:
        raise ValueError("ENCRYPTION_KEY must be 64 hex characters (32 bytes).")
    return bytes.fromhex(key_hex)


def encrypt(text):
    if not text:
        return ""
    iv = os.urandom(12)
    # AESGCM returns the ciphertext with the 16-byte auth tag at the end
    result = AESGCM(get_key()).encrypt(iv, text.encode("utf-8"), None)
    ciphertext = result[:-16]
    tag = result[-16:]
    return iv.hex() + ":" + tag.hex() + ":" + ciphertext.hex()


def decrypt(stored):
    if not stored:
        return ""
    try:
        iv_hex, tag_hex, ciphertext_hex = stored.split(":")
        iv = bytes.fromhex(iv_hex)
        data = bytes.fromhex(ciphertext_hex) + bytes.fromhex(tag_hex)
        return AESGCM(get_key()).decrypt(iv, data, None).decode("utf-8")
    except Exception:
        # Wrong key or the data was tampered with
        return "[unable to decrypt]"
