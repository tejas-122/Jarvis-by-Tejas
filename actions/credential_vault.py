"""
credential_vault.py — encrypted local storage for site login credentials.

Used by web_automation.py's `login` action so the user can say "log into
gmail" without repeating their password every time, without storing it in
plain text.

Encryption key lives at config/secret.key (auto-generated on first use,
0600-equivalent — keep this file private, back it up separately from the
vault itself, and never commit either to source control).
"""

import json
from pathlib import Path

from cryptography.fernet import Fernet

BASE_DIR    = Path(__file__).resolve().parent.parent
KEY_PATH    = BASE_DIR / "config" / "secret.key"
VAULT_PATH  = BASE_DIR / "config" / "credentials.enc"


def _get_key() -> bytes:
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if KEY_PATH.exists():
        return KEY_PATH.read_bytes()
    key = Fernet.generate_key()
    KEY_PATH.write_bytes(key)
    return key


def _load_vault() -> dict:
    if not VAULT_PATH.exists():
        return {}
    fernet = Fernet(_get_key())
    try:
        decrypted = fernet.decrypt(VAULT_PATH.read_bytes())
        return json.loads(decrypted.decode("utf-8"))
    except Exception:
        return {}


def _save_vault(data: dict) -> None:
    fernet = Fernet(_get_key())
    encrypted = fernet.encrypt(json.dumps(data).encode("utf-8"))
    VAULT_PATH.write_bytes(encrypted)


def save_credentials(site: str, username: str, password: str) -> None:
    vault = _load_vault()
    vault[site.lower().strip()] = {"username": username, "password": password}
    _save_vault(vault)


def get_credentials(site: str):
    """Returns (username, password) or None if not saved."""
    vault = _load_vault()
    entry = vault.get(site.lower().strip())
    if not entry:
        return None
    return entry["username"], entry["password"]


def delete_credentials(site: str) -> bool:
    vault = _load_vault()
    key = site.lower().strip()
    if key in vault:
        del vault[key]
        _save_vault(vault)
        return True
    return False


def list_saved_sites() -> list:
    return list(_load_vault().keys())
