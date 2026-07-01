"""加密工具模块 — AES-256-GCM + PBKDF2 密钥派生"""

import os
import hashlib
import hmac
import json
import base64
import logging
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

logger = logging.getLogger(__name__)


# --- 主密码验证 ---

def hash_password(password: str, salt: bytes = None) -> tuple[str, bytes]:
    """生成密码哈希和 salt"""
    if salt is None:
        salt = os.urandom(16)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100_000,
    )
    key = kdf.derive(password.encode())
    pw_hash = hashlib.sha256(key).hexdigest()
    return pw_hash, salt


def verify_password(password: str, stored_hash: str, salt: bytes) -> bool:
    """验证主密码"""
    pw_hash, _ = hash_password(password, salt)
    return hmac.compare_digest(pw_hash, stored_hash)


# --- 数据加密 ---

def derive_encryption_key(password: str, salt: bytes) -> bytes:
    """从主密码派生 AES-256 密钥"""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100_000,
    )
    return kdf.derive(password.encode())


def encrypt_data(plaintext: str, key: bytes) -> str:
    """AES-256-GCM 加密，返回 base64 编码的 nonce + ciphertext"""
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode(), None)
    # nonce (12 bytes) + ciphertext (含 16 bytes tag)
    combined = nonce + ciphertext
    return base64.b64encode(combined).decode()


def decrypt_data(ciphertext_b64: str, key: bytes) -> str:
    """AES-256-GCM 解密"""
    combined = base64.b64decode(ciphertext_b64)
    nonce = combined[:12]
    ciphertext = combined[12:]
    aesgcm = AESGCM(key)
    plaintext = aesgcm.decrypt(nonce, ciphertext, None)
    return plaintext.decode()


# --- 条目加密/解密 ---

SENSITIVE_FIELDS = {"api_key", "password"}


def encrypt_entry(entry: dict, key: bytes) -> dict:
    """加密条目中的敏感字段"""
    encrypted = dict(entry)
    for field in SENSITIVE_FIELDS:
        if encrypted.get(field):
            encrypted[field] = encrypt_data(encrypted[field], key)
    return encrypted


def decrypt_entry(entry: dict, key: bytes) -> dict:
    """解密条目中的敏感字段"""
    decrypted = dict(entry)
    for field in SENSITIVE_FIELDS:
        if decrypted.get(field):
            try:
                decrypted[field] = decrypt_data(decrypted[field], key)
            except Exception:
                logger.warning("解密字段 %s 失败，可能使用了不同的主密码", field)
    return decrypted
