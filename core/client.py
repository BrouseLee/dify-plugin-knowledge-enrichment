"""Fixed-origin Classic Knowledge API requests and response decoding."""

import json
from contextlib import contextmanager
from time import monotonic
from types import TracebackType
from typing import Any, Self

import httpx

from core.config import ProviderConfig, batch_string, uuid_string
from core.errors import KnowledgeError

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
PAGE_SIZE = 50


def _http_options(config: ProviderConfig) -> dict[str, Any]:
    return {
        "headers": {
            "Authorization": f"Bearer {config.api_key}",
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
        "timeout": httpx.Timeout(config.timeout, connect=min(config.timeout, 3)),
        "follow_redirects": False,
        "trust_env": False,
    }


def _check_response(response: httpx.Response) -> None:
    status = response.status_code
    if status != 200:
        if 300 <= status < 400:
            code = "redirect_blocked"
        elif status >= 500:
            code = "upstream_error"
        else:
            code = {
                401: "unauthorized",
                403: "forbidden",
                404: "not_found",
                429: "rate_limited",
            }.get(status, "request_rejected")
        raise KnowledgeError(code)
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise KnowledgeError("invalid_response")


@contextmanager
def _handle_transport_errors():
    try:
        yield
    except httpx.ConnectTimeout:
        raise KnowledgeError("connect_timeout", before_send=True) from None
    except (httpx.ConnectError, httpx.PoolTimeout):
        raise KnowledgeError("connect_failed", before_send=True) from None
    except httpx.TimeoutException:
        raise KnowledgeError("request_timeout") from None
    except httpx.RequestError:
        raise KnowledgeError("transport_error") from None


def _decode_object(body: bytes | bytearray) -> dict[str, Any]:
    try:
        result = json.loads(body)
    except (ValueError, RecursionError):
        raise KnowledgeError("invalid_response") from None
    if not isinstance(result, dict):
        raise KnowledgeError("invalid_response")
    return result


class KnowledgeClient:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.requests_attempted = 0
        self.scan_deadline: float | None = None
        self._http = httpx.Client(
            transport=httpx.HTTPTransport(retries=0, verify=True, trust_env=False),
            **_http_options(config),
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: type[BaseException] | BaseException | TracebackType | None) -> None:
        self._http.close()

    def get_dataset(self, dataset_id: str) -> dict[str, Any]:
        response = self._request("GET", self._dataset_path(dataset_id))
        if uuid_string(response.get("id")) != dataset_id:
            raise KnowledgeError("invalid_response")
        return response

    def create_text(self, dataset_id: str, payload: dict[str, str]) -> dict[str, Any]:
        return self._request("POST", f"{self._dataset_path(dataset_id)}/document/create-by-text", payload=payload)

    def list_documents(self, dataset_id: str, keyword: str, page: int) -> dict[str, Any]:
        return self._request(
            "GET",
            f"{self._dataset_path(dataset_id)}/documents",
            params={"keyword": keyword, "page": page, "limit": PAGE_SIZE},
        )

    def get_document(self, dataset_id: str, document_id: str) -> dict[str, Any]:
        document_id = uuid_string(document_id)
        if document_id is None:
            raise KnowledgeError("invalid_document_id")
        return self._request(
            "GET", f"{self._dataset_path(dataset_id)}/documents/{document_id}", params={"metadata": "without"}
        )

    def get_batch_status(self, dataset_id: str, batch: str) -> dict[str, Any]:
        batch = batch_string(batch)
        if batch is None:
            raise KnowledgeError("invalid_batch")
        return self._request("GET", f"{self._dataset_path(dataset_id)}/documents/{batch}/indexing-status")

    def _dataset_path(self, dataset_id: str) -> str:
        return f"/datasets/{self.config.require_dataset(dataset_id)}"

    def scan_documents(self, dataset_id: str, page: int, limit: int) -> dict[str, Any]:
        return self._request(
            "GET", f"{self._dataset_path(dataset_id)}/documents", params={"page": page, "limit": limit}
        )

    def download_document_zip(self, dataset_id: str, document_id: str, max_bytes: int) -> bytearray:
        document_id = uuid_string(document_id)
        if document_id is None:
            raise KnowledgeError("invalid_document_id")
        # Dify's POST is a read-only single-document export.
        return self._read(
            "POST",
            f"{self._dataset_path(dataset_id)}/documents/download-zip",
            payload={"document_ids": [document_id]},
            max_bytes=max_bytes,
            is_zip=True,
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, str] | None = None,
        params: dict[str, str | int] | None = None,
    ) -> dict[str, Any]:
        return _decode_object(self._read(method, path, payload=payload, params=params))

    def check_deadline(self) -> float:
        if self.scan_deadline is None:
            return self.config.timeout
        remaining = self.scan_deadline - monotonic()
        if remaining <= 0:
            raise KnowledgeError("scan_timeout")
        return min(self.config.timeout, remaining)

    def account_bytes(self, size: int, is_zip: bool) -> None:
        """Hook for unified node budgets."""

    def _read(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        params: dict[str, str | int] | None = None,
        max_bytes: int = MAX_RESPONSE_BYTES,
        is_zip: bool = False,
    ) -> bytearray:
        headers = {"Accept": "application/zip"} if is_zip else None
        timeout = self.check_deadline()
        self.requests_attempted += 1
        with _handle_transport_errors():
            with self._http.stream(
                method,
                self.config.base_url + path,
                json=payload,
                params=params,
                headers=headers,
                timeout=httpx.Timeout(timeout, connect=min(3, timeout)),
            ) as response:
                _check_response(response)
                if (
                    is_zip
                    and response.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/zip"
                ):
                    raise KnowledgeError("invalid_archive")
                length = response.headers.get("content-length")
                if length is not None:
                    if not length.isdecimal() or len(length) > 16:
                        raise KnowledgeError("invalid_response")
                    if int(length) > max_bytes:
                        raise KnowledgeError("original_too_large" if is_zip else "invalid_response")
                body = bytearray()
                for chunk in response.iter_raw():
                    self.check_deadline()
                    if len(body) + len(chunk) > max_bytes:
                        raise KnowledgeError("original_too_large" if is_zip else "invalid_response")
                    self.account_bytes(len(chunk), is_zip)
                    body.extend(chunk)
        return body
