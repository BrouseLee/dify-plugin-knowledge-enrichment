"""A single statically bound Classic original. No search, writes or persistent cache."""

import hashlib
import re
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from gevent import Timeout

from core.archive import MAX_ARCHIVE_BYTES, read_original
from core.client import KnowledgeClient
from core.config import ProviderConfig, uuid_string
from core.errors import KnowledgeError
from core.formats import TXT_MARKDOWN, accepts, original_formats
from core.service import classic_index_settings

LIMIT = 8192
IN_PROGRESS = frozenset({"waiting", "parsing", "splitting", "indexing"})
MESSAGES = {
    "ok": "Original verified. / 已核对原件。",
    "rejected": "Check access, source and size. / 请检查权限、原件和大小。",
    "unavailable": "Original unavailable. / 原件不可用。",
    "unstable": "Original changed during reading. / 读取期间原件发生变化。",
    "index_pending": "Index not ready. / 索引尚未就绪。",
    "hash_mismatch": "Content differs from the pinned version. / 与指定版本不符。",
}


def _uuid(value):
    if not isinstance(value, str) or value != uuid_string(value):
        raise KnowledgeError("profile_invalid")
    return value


def _binding(credentials):
    if (
        credentials.get("profile") != "prompt_reader"
        or any(credentials.get(k) for k in ("api_key", "files_origin", "source_secret"))
        or credentials.get("allow_insecure_http") not in (None, "", "no")
    ):
        raise KnowledgeError("profile_invalid")
    ds = _uuid(credentials.get("allowed_dataset_ids"))
    doc = _uuid(credentials.get("reader_document_id"))
    config = ProviderConfig.from_credentials(
        {
            "api_key": credentials.get("reader_api_key"),
            "api_base_url": credentials.get("api_base_url"),
            "allowed_dataset_ids": ds,
            "request_timeout": credentials.get("request_timeout"),
        }
    )
    if config.api_key in doc:
        raise KnowledgeError("profile_invalid")
    return config, ds, doc


def _check_dataset(client, ds):
    obj = client.get_dataset(ds)
    _, form = classic_index_settings(obj)
    summary = obj.get("summary_index_setting")
    if (
        obj.get("id") != ds
        or form != "text_model"
        or obj.get("runtime_mode") != "general"
        or not isinstance(summary, dict)
        or "enable" not in summary
        or (summary["enable"] is not False and summary["enable"] is not None)
    ):
        raise KnowledgeError("unsupported_dataset")


@dataclass(frozen=True)
class Original:
    file_id: str
    name: str
    file_name: str
    size: int
    rule_id: str
    extension: str
    mime_type: str


class TransientDetail(Exception):
    """Only a transient failure of a detail GET can restart a snapshot."""


def _detail(client, ds, doc, formats):
    try:
        item = client.get_document(ds, doc)
    except KnowledgeError as err:
        if err.code == "upstream_error":
            raise TransientDetail from None
        raise
    rule = item.get("document_process_rule")
    default_rule = item.get("dataset_process_rule")
    info = item.get("data_source_info")
    file = info.get("upload_file") if isinstance(info, dict) else None
    state = item.get("indexing_status")
    if (
        item.get("id") != doc
        or item.get("data_source_type") != "upload_file"
        or item.get("doc_form") != "text_model"
        or item.get("enabled") is not True
        or item.get("archived") is not False
        or item.get("need_summary") is not False
        or item.get("error")
        or not isinstance(state, str)
        or (state != "completed" and state not in IN_PROGRESS)
        or not isinstance(default_rule, dict)
        or default_rule.get("mode") != "automatic"
        or not isinstance(rule, dict)
        or rule.get("mode") != "automatic"
        or rule.get("dataset_id") != ds
        or rule.get("id") != item.get("dataset_process_rule_id")
        or not isinstance(file, dict)
        or not accepts(file.get("extension"), file.get("mime_type"), formats)
        or not isinstance(file.get("name"), str)
        or not file["name"].strip()
        or not isinstance(item.get("name"), str)
        or not item["name"].strip()
        or type(file.get("size")) is not int
        or file["size"] <= 0
    ):
        raise KnowledgeError("original_unavailable")
    if file["size"] > LIMIT:
        raise KnowledgeError("original_too_large")
    return Original(
        _uuid(file.get("id")),
        item["name"],
        file["name"],
        file["size"],
        _uuid(rule.get("id")),
        file["extension"],
        file["mime_type"],
    ), state


def validate_reader(credentials):
    """Validate the exact target at save time, without exporting its body."""
    cfg, ds, doc = _binding(credentials)
    try:
        with Timeout(20, KnowledgeError("budget")), KnowledgeClient(cfg) as client:
            _check_dataset(client, ds)
            # Saving a binding never delivers text. Each node must still opt in.
            _detail(client, ds, doc, TXT_MARKDOWN)
    except (TransientDetail, KnowledgeError):
        raise KnowledgeError("original_unavailable") from None


def _snapshot(client, ds, doc, formats):
    _check_dataset(client, ds)
    before, _ = _detail(client, ds, doc, formats)
    archive = client.download_document_zip(ds, doc, MAX_ARCHIVE_BYTES)
    body = read_original(archive, before.size)
    if len(body) > LIMIT:
        raise KnowledgeError("original_too_large")
    text = body.decode("utf-8")
    if not text.removeprefix("\ufeff").strip() or "\x00" in text:
        raise KnowledgeError("invalid_text")
    after, state = _detail(client, ds, doc, formats)
    if before != after:
        raise KnowledgeError("drift")
    return after, state, text, body


def read_document(credentials, params):
    evidence = dict(schema_version="1.0", operation_id=str(uuid4()), attempts=0, source=None, index=None, write=None)

    def finish(status, code=None, text=""):
        return dict(evidence, status=status, error_code=code, message=MESSAGES[status]), text

    try:
        cfg, ds, doc = _binding(credentials)
        formats = original_formats(params.get("original_formats"))
        mode = params.get("readiness", "original")
        expected = params.get("expected_hash")
        if (
            set(params) - {"dataset_id", "document_id", "readiness", "expected_hash", "original_formats"}
            or params.get("dataset_id") != ds
            or params.get("document_id") != doc
            or mode not in ("original", "indexed")
            or (
                expected not in ("", None)
                and (not isinstance(expected, str) or not re.fullmatch("[0-9a-f]{64}", expected))
            )
        ):
            return finish("rejected", "invalid_binding")
        with Timeout(20, KnowledgeError("budget")), KnowledgeClient(cfg) as client:
            client.scan_deadline = monotonic() + 20
            for attempt in (1, 2):
                evidence["attempts"] = attempt
                try:
                    file, state, text, body = _snapshot(client, ds, doc, formats)
                    break
                except TransientDetail:
                    if attempt == 2:
                        return finish("unavailable", "upstream_error")
        digest = hashlib.sha256(body).hexdigest()
        if cfg.api_key in text or cfg.api_key in file.file_id:
            return finish("rejected", "sensitive_content")
        evidence.update(
            dataset_id=ds,
            document_id=doc,
            source=dict(file_id=file.file_id, raw_hash=digest, bytes=len(body), characters=len(text)),
            index=dict(status=state, ready=state == "completed"),
        )
        if expected and expected != digest:
            return finish("hash_mismatch", "hash_mismatch")
        if mode == "indexed" and state != "completed":
            return finish("index_pending", "index_pending")
        return finish("ok", text=text)
    except KnowledgeError as err:
        if err.code == "drift":
            return finish("unstable", "drift")
        if err.code in ("unauthorized", "forbidden", "not_found", "request_rejected"):
            return finish("unavailable", "unavailable")
        if err.code in (
            "invalid_formats",
            "profile_invalid",
            "invalid_allowlist",
            "invalid_key",
            "invalid_url",
            "http_disabled",
            "invalid_timeout",
            "unsupported_dataset",
            "invalid_archive",
            "original_too_large",
            "invalid_text",
            "original_size_mismatch",
            "original_unavailable",
        ):
            return finish("rejected", err.code)
        return finish("unavailable", err.code)
    except Exception:
        # Never forward transport diagnostics or unexpected upstream objects.
        return finish("unavailable", "invalid_response")
