"""Bounded native file, upstream evidence and export boundaries."""

import hmac
import json
import re
from hashlib import sha256
from urllib.parse import parse_qsl, urlsplit

import httpx
from dify_plugin.file.file import File
from gevent import Timeout

from core.config import normalize_url, uuid_string
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES, utf8_text
from core.formats import TXT_ONLY, accepts, original_formats, validate_markdown
from core.service import stored_document_name


def validate_profile(c):
    profile = c.get("profile", "knowledge")
    if (
        c.get("reader_document_id")
        or c.get("reader_api_key")
        or profile not in ("export_only", "knowledge")
        or (
            profile == "export_only"
            and any(c.get(k) for k in ("api_key", "api_base_url", "allowed_dataset_ids", "source_secret"))
        )
    ):
        raise KnowledgeError("profile_invalid")
    files_origin(c)
    key = c.get("source_secret")
    if key is not None and (not isinstance(key, str) or (key and (not key.strip() or len(key) < 32))):
        raise KnowledgeError("profile_invalid")
    return profile


def files_origin(c):
    value = c.get("files_origin")
    if value is None or value == "":
        return ""
    url = normalize_url(value, allow_http=c.get("allow_insecure_http") == "yes")
    if urlsplit(value.strip()).path not in ("", "/"):
        raise KnowledgeError("invalid_url")
    return url.removesuffix("/v1")


def source_marker(c, target, source):
    if not source:
        return ""
    key = c.get("source_secret")
    if not isinstance(source, str) or not source.strip() or len(source) > 256 or not key or len(key) < 32:
        raise KnowledgeError("profile_invalid")
    return "s" + hmac.new(key.encode(), (target + "\0" + source).encode(), sha256).hexdigest()[:24]


def readable(title, operation, digest, marker):
    clean = stored_document_name(title, operation).split("--", 1)[1]
    suffix = " h" + digest[:24] + (" " + marker if marker else "") + " ke-" + operation
    return clean[: 200 - len(suffix)].rstrip(" .") + suffix


def read_file(file, credentials, usage, formats=TXT_ONLY):
    bad = KnowledgeError("file_invalid")
    origin = files_origin(credentials)
    if not origin or not isinstance(file, File) or not file.url.startswith(origin + "/files/") or len(file.url) > 2048:
        raise bad
    ext = (file.extension or "").lower().removeprefix(".")
    if (
        not accepts(ext, file.mime_type, formats)
        or not (file.filename or "").lower().endswith("." + ext)
        or not file.size
        or not 0 < file.size <= MAX_TEXT_BYTES
    ):
        raise bad
    u = urlsplit(file.url)
    m = re.fullmatch(r"/files/([a-f0-9-]{36})/file-preview", u.path)
    pairs = parse_qsl(u.query, keep_blank_values=True, max_num_fields=4)
    fields = dict(pairs)
    if (
        not m
        or not uuid_string(m[1])
        or u.fragment
        or len(pairs) != 3
        or not all(
            re.fullmatch(pattern, fields.get(k, ""))
            for k, pattern in [
                ("timestamp", r"[0-9]{10,13}"),
                ("nonce", r"[a-fA-F0-9]{32}"),
                ("sign", r"[A-Za-z0-9_-]{43}=?"),
            ]
        )
    ):
        raise bad
    body = bytearray()
    usage["requests"] += 1
    with Timeout(5, bad), httpx.Client(trust_env=False, follow_redirects=False, timeout=5) as http:
        with http.stream("GET", file.url, headers={"Accept-Encoding": "identity"}) as r:
            if (
                r.status_code != 200
                or r.headers.get("content-encoding", "identity").strip().lower() != "identity"
                or r.headers.get("content-type", "").split(";")[0].strip().lower()
                not in (file.mime_type, "application/octet-stream")
                or int(r.headers.get("content-length", file.size)) != file.size
            ):
                raise bad
            for part in r.iter_raw(16384):
                if len(body) + len(part) > file.size:
                    raise bad
                body.extend(part)
                usage["file_bytes"] = len(body)
    if len(body) != file.size:
        raise bad
    if ext == "md":
        return validate_markdown(bytes(body))
    return body.decode("utf-8-sig")


def input_text(p, c, usage):
    formats = original_formats(p.get("original_formats"))
    f = p.get("attachment")
    t = p.get("content")
    if f is not None and f != "":
        if t:
            raise KnowledgeError("invalid_text")
        try:
            t = read_file(f, c, usage, formats)
        except Exception:
            raise KnowledgeError("file_invalid") from None
    raw = utf8_text(t)
    if "\x00" in t or any(c.get(k) and c[k] in t for k in ("api_key", "source_secret")):
        raise KnowledgeError("invalid_text")
    return t, sha256(raw).hexdigest()


def upstream(rows, *, trusted=None):
    if trusted == "failed":
        return "failed"
    if rows is None:
        return "not_provided"
    if not isinstance(rows, list) or len(rows) > 16:
        return "incomplete"
    if not rows:
        return "empty" if trusted == "success" else "incomplete"
    for r in rows:
        if (
            not isinstance(r, dict)
            or not isinstance(r.get("metadata"), dict)
            or r["metadata"].get("data_source_type") != "external"
            or not isinstance(r.get("content"), str)
            or not r["content"].strip()
        ):
            return "incomplete"
    return "hit"


def export(p, t, result):
    state = result["evidence"]["upstream"]
    mode = p.get("export_policy", "always_export")
    if mode not in ("always_export", "gap_only", "review_draft"):
        raise KnowledgeError("invalid_response")
    if mode == "gap_only" and state != "empty":
        return "review_required", {}, None
    draft = mode == "review_draft"
    fmt = "json" if p["output"] == "export_data" else p.get("format", "txt")
    data = {}
    if fmt == "json" and p["output"] == "export_data":
        data = dict(content=t, evidence=state, review_draft=draft, knowledge_written=False)
        payload = json.dumps(data, ensure_ascii=False).encode()
        if len(payload) > MAX_TEXT_BYTES:
            raise KnowledgeError("budget")
    elif fmt in ("txt", "md"):
        payload = t.encode()
    else:
        raise KnowledgeError("invalid_response")
    if len(payload) > MAX_TEXT_BYTES:
        raise KnowledgeError("budget")
    filename = ("review-draft" if draft else "supplement") + "." + fmt
    meta = dict(
        filename=filename, mime_type={"md": "text/markdown", "txt": "text/plain", "json": "application/json"}[fmt]
    )
    result["export"] = dict(status="review_draft" if draft else "generated", bytes=len(payload), **meta)
    return ("review_required" if draft else "data_generated" if data else "document_generated"), data, (payload, meta)
