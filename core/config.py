"""Validated configuration from Dify's provider credentials."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import httpx

from core.errors import KnowledgeError


def uuid_string(value: object) -> str | None:
    if isinstance(value, str):
        try:
            return str(UUID(value.strip()))
        except ValueError:
            pass
    return None


def batch_string(value: object) -> str | None:
    return value if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value) else None


def normalize_url(value: object, *, allow_http: bool = False) -> str:
    if not isinstance(value, str):
        raise KnowledgeError("invalid_url")
    value = value.strip()
    if re.search(r"[\\?#\s\x00-\x1f\x7f]", value):
        raise KnowledgeError("invalid_url")
    try:
        parsed = urlsplit(value)
        path = parsed.path.rstrip("/")
        valid = (
            parsed.scheme in {"http", "https"}
            and parsed.hostname
            and "%" not in parsed.netloc
            and parsed.username is None
            and parsed.password is None
            and (parsed.port is None or 1 <= parsed.port <= 65535)
            and re.fullmatch(r"(?:/[a-zA-Z0-9_.~-]+)*", path)
            and not {".", ".."}.intersection(path.split("/"))
        )
        if not valid:
            raise KnowledgeError("invalid_url")
        if parsed.scheme == "http" and not allow_http:
            raise KnowledgeError("http_disabled")
        if not path.endswith("/v1"):
            path += "/v1"
        return str(httpx.URL(urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))))
    except (ValueError, httpx.InvalidURL):
        raise KnowledgeError("invalid_url") from None


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    api_key: str = field(repr=False)
    allowed_dataset_ids: tuple[str, ...]
    timeout: int

    @classmethod
    def from_credentials(cls, credentials: Mapping[str, object]) -> "ProviderConfig":
        if (
            credentials.get("profile", "knowledge") != "knowledge"
            or credentials.get("reader_document_id")
            or credentials.get("reader_api_key")
        ):
            raise KnowledgeError("invalid_key")
        url = normalize_url(
            credentials.get("api_base_url"),
            allow_http=credentials.get("allow_insecure_http") == "yes",
        )
        key = credentials.get("api_key")
        if not isinstance(key, str) or not re.fullmatch(r"[\x21-\x7e]{1,512}", key):
            raise KnowledgeError("invalid_key")
        if key in url or key in str(credentials.get("api_base_url")):
            raise KnowledgeError("invalid_url")
        raw_ids = credentials.get("allowed_dataset_ids")
        if not isinstance(raw_ids, str):
            raise KnowledgeError("invalid_allowlist")
        ids = [uuid_string(item) for item in re.split(r"[,\s]+", raw_ids) if item]
        if not ids or None in ids:
            raise KnowledgeError("invalid_allowlist")
        allowed = tuple(dict.fromkeys(dataset_id for dataset_id in ids if dataset_id is not None))
        if any(key in identifier for identifier in allowed):
            raise KnowledgeError("invalid_key")
        raw_timeout = credentials.get("request_timeout")
        timeout = 8
        if raw_timeout is not None and raw_timeout != "":
            if not re.fullmatch(r"(?:[1-9]|10)", str(raw_timeout).strip()):
                raise KnowledgeError("invalid_timeout")
            timeout = int(str(raw_timeout).strip())
        return cls(url, key, allowed, timeout)

    def require_dataset(self, value: object) -> str:
        dataset_id = uuid_string(value)
        if dataset_id is None:
            raise KnowledgeError("invalid_dataset_id")
        if dataset_id not in self.allowed_dataset_ids:
            raise KnowledgeError("dataset_not_allowed")
        return dataset_id
