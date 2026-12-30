"""Independent per-owner keys for authenticated storage and consent fingerprints."""
from datetime import timezone
import hmac
import json
import secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def _key(settings, owner, purpose):
    root = bytes.fromhex(settings.storage_key.get_secret_value())
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=owner.bytes,
                info=b"ConsentGuard-X/v1/" + purpose).derive(root)


def fingerprint(settings, owner, value):
    return hmac.digest(_key(settings, owner, b"approval"), value.encode(), "sha256").hex()


def _aad(table, row):
    metadata = {k: str(row.get(k)) for k in (
        "id", "owner_id", "agent_id", "recipient_id", "recipient_generation", "session_id",
        "resource_id", "classification", "key_version", "operation_id")}
    metadata["table"] = table
    metadata["expires_at"] = row["expires_at"].astimezone(timezone.utc).isoformat()
    return json.dumps(metadata, sort_keys=True).encode()


def seal(settings, table, row, text):
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(_key(settings, row["owner_id"], b"storage"))
    row["nonce"] = nonce
    row["ciphertext"] = cipher.encrypt(nonce, text.encode(), _aad(table, row))


def unseal(settings, table, row):
    if row["key_version"] != 1:
        raise ValueError("Unknown key version")
    cipher = AESGCM(_key(settings, row["owner_id"], b"storage"))
    return cipher.decrypt(bytes(row["nonce"]), bytes(row["ciphertext"]), _aad(table, row)).decode()

