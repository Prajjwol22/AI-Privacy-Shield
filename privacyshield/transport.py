"""Local v2 wire format. Each bridge restart issues a fresh 256-bit key."""

import base64
import re
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def cipher(token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise ValueError("Invalid pairing token")
    key = base64.urlsafe_b64decode(token + "=")
    if base64.urlsafe_b64encode(key).decode().rstrip("=") != token:
        raise ValueError("Noncanonical pairing token")
    return AESGCM(key)


def seal(aead, path, payload, request_iv=b""):
    iv = secrets.token_bytes(12)
    purpose = "reply" if request_iv else "request"
    aad = f"ps2:{purpose}:{path}".encode() + request_iv
    return iv + aead.encrypt(iv, payload, aad)


def open_packet(aead, path, packet, request_iv=b""):
    purpose = "reply" if request_iv else "request"
    aad = f"ps2:{purpose}:{path}".encode() + request_iv
    return aead.decrypt(packet[:12], packet[12:], aad)
