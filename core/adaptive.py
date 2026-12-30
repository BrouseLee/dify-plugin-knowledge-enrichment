"""Bounded native recall. Only a verified original can establish equality."""

from time import monotonic

from gevent import Timeout

from core.archive import MAX_ARCHIVE_BYTES, read_original
from core.client import KnowledgeClient
from core.config import uuid_string
from core.duplicate import MAX_DOCUMENTS, _candidate, check_duplicate
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES
from core.formats import TXT_ONLY, accepts, validate_markdown
from core.mixed import LIMIT, METHODS, rank, retrieve
from core.service import classic_index_settings


class MeteredClient(KnowledgeClient):
    def __init__(self, config, usage, deadline):
        super().__init__(config)
        self.usage = usage
        self.deadline = deadline
        self.phase = "preflight"
        self.names = {}
        self.initial = {}
        self.formats = TXT_ONLY
        self.sent = False
        self.recovery = None
        self.check_until = deadline

    def check_deadline(self):
        left = min(self.deadline, self.check_until) - monotonic()
        if left <= 0:
            raise KnowledgeError("budget")
        return min(left, super().check_deadline())

    def _read(self, method, path, **kw):
        u = self.usage
        if u["requests"] >= 32:
            raise KnowledgeError("budget", before_send=True)
        if self.phase in ("candidate", "small"):
            if u["check_requests"] >= 24:
                raise KnowledgeError("budget")
            available = (8 if self.phase == "candidate" else 20) * MAX_TEXT_BYTES - u["check_bytes"]
            if self.phase == "candidate" and kw.get("is_zip"):
                available = min(available, 4 * MAX_TEXT_BYTES - u["check_zip"])
            if available <= 0:
                raise KnowledgeError("budget")
            kw["max_bytes"] = min(kw.get("max_bytes", 2 * MAX_TEXT_BYTES), available)
        self.check_deadline()
        creating = path.endswith("/document/create-by-text")
        if creating:
            if self.sent:
                raise KnowledgeError("budget")
            self.sent = True
        if self.phase in ("candidate", "small"):
            u["check_requests"] += 1
        u["requests"] += 1
        try:
            with Timeout(
                min(self.check_deadline(), 5) if creating else self.check_deadline(), KnowledgeError("request_timeout")
            ):
                response = super()._read(method, path, **kw)
                self.check_deadline()
                return response
        except KnowledgeError as exc:
            if (
                self.phase in ("candidate", "small")
                and exc.code in ("invalid_response", "original_too_large")
                and available < (MAX_ARCHIVE_BYTES if kw.get("is_zip") else 2 * MAX_TEXT_BYTES)
            ):
                raise KnowledgeError("budget") from None
            if creating and exc.before_send:
                self.sent = False
            raise

    def account_bytes(self, size, is_zip):
        u = self.usage
        u["response_bytes"] += size
        if is_zip:
            u["zip_bytes"] += size
        if self.phase in ("candidate", "small"):
            u["check_bytes"] += size
            if is_zip:
                u["check_zip"] += size
            if self.phase == "candidate" and (
                u["check_bytes"] > 8 * MAX_TEXT_BYTES or u["check_zip"] > 4 * MAX_TEXT_BYTES
            ):
                raise KnowledgeError("budget")
            if self.phase == "small" and u["check_bytes"] > 20 * MAX_TEXT_BYTES:
                raise KnowledgeError("budget")

    def get_document(self, dataset_id, document_id):
        doc = super().get_document(dataset_id, document_id)
        if self.sent:
            self.recovery = doc
        return doc

    def scan_documents(self, dataset_id, page, limit):
        response = super().scan_documents(dataset_id, page, limit)
        for row in response.get("data", []):
            candidate = _candidate(row, self.config.api_key, self.formats)
            i = candidate.id
            name = row.get("name")
            if (
                not isinstance(name, str)
                or self.names.setdefault(i, name) != name
                or (
                    self.initial.get(i)
                    != (
                        *candidate.source_identity()[1:],
                        name,
                        row.get("enabled"),
                        row.get("archived"),
                    )
                )
            ):
                raise KnowledgeError("drift")
        return response


def settings(d, *, lookup=False):
    technique, form = classic_index_settings(d)
    if form == "qa_model" or (d.get("summary_index_setting") or {}).get("enable"):
        raise KnowledgeError("unsupported_dataset")
    if (
        not lookup
        and technique == "high_quality"
        and (
            d.get("embedding_available") is not True
            or not d.get("embedding_model")
            or not d.get("embedding_model_provider")
        )
    ):
        raise KnowledgeError("unsupported_retrieval")
    return technique, form


def verify(client, target, i, expected, listed=None, *, formats=TXT_ONLY):
    def snapshot(first=None):
        d = first if first is not None else client.get_document(target, i)
        f = (d.get("data_source_info") or {}).get("upload_file") or {}
        if (
            uuid_string(d.get("id")) != i
            or d.get("data_source_type") != "upload_file"
            or not uuid_string(f.get("id"))
            or not accepts(f.get("extension"), f.get("mime_type"), formats)
            or type(f.get("size")) is not int
            or not 0 <= f["size"] <= MAX_TEXT_BYTES
        ):
            raise KnowledgeError("original_unavailable")
        if (
            not isinstance(d.get("name"), str)
            or type(d.get("enabled")) is not bool
            or type(d.get("archived")) is not bool
            or not isinstance(d.get("indexing_status"), str)
            or not d["indexing_status"]
        ):
            raise KnowledgeError("invalid_response")
        return (
            uuid_string(f["id"]),
            f["size"],
            f["extension"],
            d["name"],
            d["enabled"],
            d["archived"],
            d["indexing_status"],
        )

    before = snapshot(client.recovery if client.sent else None)
    if listed and before[:6] != listed:
        raise KnowledgeError("drift")
    body = read_original(client.download_document_zip(target, i, MAX_ARCHIVE_BYTES), before[1])
    if before[2] == "md":
        validate_markdown(body)
    after = snapshot()
    # An active worker can advance the index during the download.
    if before[:6] != after[:6]:
        raise KnowledgeError("drift")
    return body == expected, after[4] and not after[5] and after[6] == "completed", after[3], after[6]


def inspect(client, target, text, digest, marker, e, technique):
    client.phase = "candidate"
    client.check_until = min(monotonic() + 12, client.deadline)
    base = client._dataset_path(target)
    raw = text.encode()
    listing = {}
    total = None

    def page(keyword=""):
        d = client._request("GET", base + "/documents", params={"limit": 12, "page": 1, "keyword": keyword})
        n = d.get("total")
        rows = d.get("data")
        if (
            type(n) is not int
            or n < 0
            or type(d.get("page")) is not int
            or d.get("page") != 1
            or d.get("limit") != 12
            or not isinstance(rows, list)
            or len(rows) != min(n, 12)
            or type(d.get("has_more")) is not bool
            or (n > 12 and not d["has_more"])
            or (n < 12 and d["has_more"])
        ):
            raise KnowledgeError("pagination_changed")
        ids = []
        for r in rows:
            c = _candidate(r, client.config.api_key, client.formats)
            name = r.get("name")
            if not isinstance(name, str) or keyword not in name or c.id in ids:
                raise KnowledgeError("invalid_response")
            if c.enabled is None or c.archived is None or not c.indexing_status or not name.strip():
                raise KnowledgeError("invalid_response")
            entry = (*c.source_identity()[1:], name, c.enabled, c.archived)
            if listing.setdefault(c.id, entry) != entry:
                raise KnowledgeError("drift")
            ids.append(c.id)
        if keyword and (n > total or len(listing) > total):
            raise KnowledgeError("drift")
        if keyword and n > len(ids):
            raise KnowledgeError("budget")
        return n, ids, rows

    try:
        total, recent, rows = page()
        e["total"] = total
        if total <= MAX_DOCUMENTS:
            client.phase = "small"
            client.initial = listing
            e["scope"] = "bounded_listing"
            res = check_duplicate(client, target, text, "raw", client.formats)
            if res.error_code in ("budget", "request_timeout", "scan_timeout", "drift"):
                raise KnowledgeError(res.error_code)
            if (
                res.coverage.total_documents != total
                or set(recent) != set(client.names)
                or any(client.names[i] != listing[i][3] for i in recent)
            ):
                raise KnowledgeError("drift")
            e.update(
                complete=res.coverage.complete,
                matched_ids=res.matched_document_ids,
                active=res.has_indexed_and_enabled_match,
                checked=res.checked_documents,
            )
            if marker:
                e["source_ids"] = [i for i, n in client.names.items() if marker in n]
                e["revision"] = any(i not in e["matched_ids"] for i in e["source_ids"])
            client.check_deadline()
            if res.status not in ("not_found", "duplicate") or res.error_code or not res.coverage.complete:
                raise KnowledgeError(res.error_code or "original_unavailable")
            return
        e["scope"] = "candidates"
        if technique != "high_quality":
            raise KnowledgeError("unsupported_retrieval")
        token = "h" + digest[:24]
        finger = page(token)[1]
        sources = page(marker)[1] if marker else []

        def check_locator(i, name):
            if (token in name) != (i in finger) or (marker and (marker in name) != (i in sources)):
                raise KnowledgeError("drift")

        for i, (_, _, _, name, _, _) in listing.items():
            check_locator(i, name)
        e["source_ids"] = sources
        pending = [uuid_string(r["id"]) for r in rows if r.get("indexing_status") != "completed"]
        groups, scores = retrieve(client, target, text)
        pool, overflow = rank(finger, sources, pending, groups, recent, scores)
        e.update(
            candidates=pool,
            shortlist=pool[:LIMIT],
            methods=list(METHODS),
            channels=dict(fingerprint=finger, source=sources, native=groups, recent=recent),
        )
        if len(pool) > total:
            raise KnowledgeError("drift")
        if overflow:
            raise KnowledgeError("budget")
        for i in pool[:LIMIT]:
            same, active, name, _ = verify(client, target, i, raw, listing.get(i), formats=client.formats)
            e["checked"] += 1
            e.setdefault("verified_ids", []).append(i)
            check_locator(i, name)
            if same:
                e["matched_ids"].append(i)
                e["active"] |= active
            elif marker and marker in name:
                e["revision"] = True
        client.check_deadline()
    finally:
        client.phase = "output"
        client.check_until = client.deadline
