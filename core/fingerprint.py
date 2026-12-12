"""SHA-256 fingerprints for literal and normalized UTF-8 text."""

from dataclasses import dataclass
from hashlib import sha256
from unicodedata import normalize

from core.errors import KnowledgeError

MAX_TEXT_BYTES = 1024 * 1024
NORMALIZATION_VERSION = "nfc-lf-v1"


@dataclass(frozen=True)
class Fingerprints:
    raw: str
    normalized: str


def utf8_text(value: object) -> bytes:
    if not isinstance(value, str) or len(value) > MAX_TEXT_BYTES or not value.strip():
        raise KnowledgeError("invalid_text")
    try:
        data = value.encode("utf-8")
    except UnicodeEncodeError:
        raise KnowledgeError("invalid_text") from None
    if len(data) > MAX_TEXT_BYTES:
        raise KnowledgeError("invalid_text")
    return data


def normalize_text(value: str) -> str:
    return normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))


def fingerprint_text(data: bytes) -> Fingerprints:
    text = data.decode("utf-8", errors="strict")
    return Fingerprints(sha256(data).hexdigest(), sha256(normalize_text(text).encode("utf-8")).hexdigest())
