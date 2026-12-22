"""Windows Credential Manager üzerinden güvenli kimlik bilgisi yönetimi."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Optional

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

logger = logging.getLogger(__name__)

SERVICE_NAME = "GSB-WiFi-AutoLogin"
_LAST_USERNAME_KEY = "__last_username__"


@dataclass(frozen=True)
class Credentials:
    """GSB Wi-Fi kullanıcı kimlik bilgileri."""

    username: str
    password: str


def save_credentials(username: str, password: str) -> None:
    """Kullanıcı adı ve şifreyi Windows Credential Manager'a kaydeder."""
    clean_username = username.strip()
    if not clean_username or not password:
        raise ValueError("Kullanıcı adı ve şifre boş olamaz.")

    old_username = _get_stored_username()
    if old_username and old_username != clean_username:
        _delete_password_quietly(old_username)

    keyring.set_password(SERVICE_NAME, clean_username, password)
    keyring.set_password(SERVICE_NAME, _LAST_USERNAME_KEY, clean_username)
    logger.info("Kimlik bilgileri Windows Credential Manager'a güvenli şekilde kaydedildi.")


def load_credentials() -> Optional[Credentials]:
    """Kayıtlı kullanıcı adı ve şifreyi Windows Credential Manager'dan okur."""
    try:
        username = _get_stored_username()
        if not username:
            return None
        password = keyring.get_password(SERVICE_NAME, username)
        if password is None:
            return None
        return Credentials(username=username, password=password)
    except KeyringError as exc:
        logger.error("Kimlik bilgileri okunurken hata oluştu: %s", exc)
        return None


def delete_credentials() -> bool:
    """Kayıtlı kimlik bilgilerini Windows Credential Manager'dan siler."""
    deleted = False
    try:
        username = _get_stored_username()
        if username:
            deleted = _delete_password_quietly(username) or deleted
        deleted = _delete_password_quietly(_LAST_USERNAME_KEY) or deleted
    except KeyringError as exc:
        logger.error("Kimlik bilgileri silinirken hata oluştu: %s", exc)
        return False

    if deleted:
        logger.info("Kayıtlı kimlik bilgileri silindi.")
    return deleted


def _get_stored_username() -> Optional[str]:
    return keyring.get_password(SERVICE_NAME, _LAST_USERNAME_KEY)


def _delete_password_quietly(account: str) -> bool:
    try:
        keyring.delete_password(SERVICE_NAME, account)
        return True
    except PasswordDeleteError:
        return False
