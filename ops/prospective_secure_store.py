"""Encrypted erasable payload store for prospective evidence validation.

The store separates participant-bearing plaintext from the append-only event
ledger. Event entries carry only random payload references and ciphertext
commitments. Content keys are random per payload, wrapped with an externally
supplied master key, and stored in a separate wrapped-key file so deleting the
key file is a best-effort cryptographic erasure boundary. The master key is
never written by this module.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

STORE_SCHEMA = "prospective-secure-payload-store-v1"
PAYLOAD_DIR = "payload_ciphertexts"
KEY_DIR = "wrapped_payload_keys"
CERT_DIR = "deletion_certificates"
PAYLOAD_FORMAT = "canonical-json"
ENCRYPTION_ALGORITHM = "AES-256-GCM"
KEY_WRAPPING_ALGORITHM = "AES-256-GCM wrapped random content key"


class SecurePayloadError(RuntimeError):
    """Raised when a secure payload cannot be stored, verified or decrypted."""


def generate_master_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def key_fingerprint(master_key: bytes) -> str:
    if len(master_key) != 32:
        raise ValueError("master key must be 32 bytes")
    return hashlib.sha256(b"aean-prospective-master-key\x00" + master_key).hexdigest()


def canonical_payload_bytes(payload: dict) -> bytes:
    try:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise SecurePayloadError("payload is not canonical JSON serializable") from exc


def _atomic_write_private(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _best_effort_overwrite_and_unlink(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        size = path.stat().st_size
        with open(path, "r+b") as fh:
            fh.write(secrets.token_bytes(max(size, 1)))
            fh.flush()
            os.fsync(fh.fileno())
    except OSError:
        pass
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


class SecurePayloadStore:
    """File-backed encrypted payload store using an external master key."""

    def __init__(self, root: str | os.PathLike, master_key: bytes):
        if not isinstance(master_key, bytes) or len(master_key) != 32:
            raise ValueError("master key must be 32 bytes")
        self.root = Path(root)
        self.master_key = master_key
        self.payload_dir = self.root / PAYLOAD_DIR
        self.key_dir = self.root / KEY_DIR
        self.cert_dir = self.root / CERT_DIR

    def fingerprint(self) -> str:
        return key_fingerprint(self.master_key)

    def ensure_directories(self) -> None:
        for directory in (self.payload_dir, self.key_dir, self.cert_dir):
            directory.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(directory, 0o700)
            except OSError:
                pass

    def payload_path(self, payload_ref: str) -> Path:
        return self.payload_dir / f"{payload_ref}.json"

    def key_path(self, payload_ref: str) -> Path:
        return self.key_dir / f"{payload_ref}.json"

    def derive_ref(self, namespace: str, value: str) -> str:
        if not namespace or not value:
            raise ValueError("namespace and value are required")
        key = hashlib.sha256(b"aean-prospective-pseudonymous-refs\x00" + self.master_key).digest()
        msg = f"{namespace}\x00{value}".encode("utf-8")
        return hmac.new(key, msg, hashlib.sha256).hexdigest()

    def store_payload(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise SecurePayloadError("payload must be an object")
        self.ensure_directories()
        payload_ref = "pyl_" + secrets.token_hex(16)
        plaintext = canonical_payload_bytes(payload)
        content_key = generate_master_key()
        payload_nonce = secrets.token_bytes(12)
        aad = payload_ref.encode("ascii")
        ciphertext = AESGCM(content_key).encrypt(payload_nonce, plaintext, aad)
        wrap_nonce = secrets.token_bytes(12)
        wrapped_key = AESGCM(self.master_key).encrypt(wrap_nonce, content_key, aad)
        ciphertext_sha256 = hashlib.sha256(ciphertext).hexdigest()
        payload_record = {
            "schema": STORE_SCHEMA,
            "record_type": "payload_ciphertext",
            "payload_ref": payload_ref,
            "payload_format": PAYLOAD_FORMAT,
            "encryption": ENCRYPTION_ALGORITHM,
            "nonce": payload_nonce.hex(),
            "ciphertext": ciphertext.hex(),
            "ciphertext_sha256": ciphertext_sha256,
        }
        key_record = {
            "schema": STORE_SCHEMA,
            "record_type": "wrapped_content_key",
            "payload_ref": payload_ref,
            "key_wrapping": KEY_WRAPPING_ALGORITHM,
            "wrap_nonce": wrap_nonce.hex(),
            "wrapped_key": wrapped_key.hex(),
        }
        payload_bytes = json.dumps(payload_record, sort_keys=True).encode("utf-8") + b"\n"
        key_bytes = json.dumps(key_record, sort_keys=True).encode("utf-8") + b"\n"
        _atomic_write_private(self.payload_path(payload_ref), payload_bytes)
        try:
            _atomic_write_private(self.key_path(payload_ref), key_bytes)
        except Exception:
            _best_effort_overwrite_and_unlink(self.payload_path(payload_ref))
            raise
        return {
            "payload_ref": payload_ref,
            "payload_store_schema": STORE_SCHEMA,
            "payload_format": PAYLOAD_FORMAT,
            "encryption": ENCRYPTION_ALGORITHM,
            "content_key_wrapping": KEY_WRAPPING_ALGORITHM,
            "payload_ciphertext_sha256": ciphertext_sha256,
        }

    def _read_record(self, path: Path, payload_ref: str, record_type: str) -> dict:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SecurePayloadError(f"{record_type} record unavailable for {payload_ref}") from exc
        if record.get("schema") != STORE_SCHEMA or record.get("record_type") != record_type:
            raise SecurePayloadError(f"{record_type} record schema mismatch for {payload_ref}")
        if record.get("payload_ref") != payload_ref:
            raise SecurePayloadError(f"{record_type} payload_ref mismatch for {payload_ref}")
        return record

    def verify_commitment(self, commitment: dict) -> bool:
        try:
            payload_ref = commitment["payload_ref"]
            payload_path = self.payload_path(payload_ref)
            key_path = self.key_path(payload_ref)
            if not payload_path.exists() or not key_path.exists():
                return False
            record = self._read_record(payload_path, payload_ref, "payload_ciphertext")
            ciphertext = bytes.fromhex(record["ciphertext"])
            expected = hashlib.sha256(ciphertext).hexdigest()
            return (record.get("ciphertext_sha256") == expected and
                    commitment.get("payload_ciphertext_sha256") == expected)
        except (KeyError, TypeError, ValueError, SecurePayloadError):
            return False

    def payload_exists(self, payload_ref: str) -> bool:
        return self.payload_path(payload_ref).exists() and self.key_path(payload_ref).exists()

    def load_payload(self, payload_ref: str, expected_ciphertext_sha256: str | None = None) -> dict:
        payload_record = self._read_record(
            self.payload_path(payload_ref), payload_ref, "payload_ciphertext")
        key_record = self._read_record(
            self.key_path(payload_ref), payload_ref, "wrapped_content_key")
        try:
            ciphertext = bytes.fromhex(payload_record["ciphertext"])
            nonce = bytes.fromhex(payload_record["nonce"])
            wrap_nonce = bytes.fromhex(key_record["wrap_nonce"])
            wrapped_key = bytes.fromhex(key_record["wrapped_key"])
        except (KeyError, ValueError) as exc:
            raise SecurePayloadError(f"malformed encrypted payload record {payload_ref}") from exc
        digest = hashlib.sha256(ciphertext).hexdigest()
        if payload_record.get("ciphertext_sha256") != digest:
            raise SecurePayloadError(f"ciphertext digest mismatch for {payload_ref}")
        if expected_ciphertext_sha256 and digest != expected_ciphertext_sha256:
            raise SecurePayloadError(f"ledger ciphertext commitment mismatch for {payload_ref}")
        aad = payload_ref.encode("ascii")
        try:
            content_key = AESGCM(self.master_key).decrypt(wrap_nonce, wrapped_key, aad)
            plaintext = AESGCM(content_key).decrypt(nonce, ciphertext, aad)
        except InvalidTag as exc:
            raise SecurePayloadError(f"encrypted payload authentication failed for {payload_ref}") from exc
        try:
            payload = json.loads(plaintext.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SecurePayloadError(f"decrypted payload is malformed for {payload_ref}") from exc
        if not isinstance(payload, dict):
            raise SecurePayloadError(f"decrypted payload is not an object for {payload_ref}")
        return payload

    def delete_payload(self, payload_ref: str) -> dict:
        key_removed = _best_effort_overwrite_and_unlink(self.key_path(payload_ref))
        ciphertext_removed = _best_effort_overwrite_and_unlink(self.payload_path(payload_ref))
        return {
            "payload_ref": payload_ref,
            "wrapped_key_file_removed": key_removed,
            "ciphertext_file_removed": ciphertext_removed,
            "cryptographic_erasure": "best effort; content key and ciphertext are unlinked, but backups, filesystem copies and derived artifacts require separate propagation",
            "physical_deletion_guaranteed": False,
        }
