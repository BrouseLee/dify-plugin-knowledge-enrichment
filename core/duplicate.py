"""Bounded exact-text inspection using Dify's single-document original export."""

from dataclasses import asdict, dataclass, field
from time import monotonic
from typing import Any

from gevent import Timeout

from core.archive import MAX_ARCHIVE_BYTES as MAX_ARCHIVE_BYTES
from core.archive import read_original
from core.client import KnowledgeClient
from core.config import uuid_string
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES, NORMALIZATION_VERSION, Fingerprints, fingerprint_text, utf8_text
from core.formats import TXT_ONLY, accepts, original_formats, validate_markdown
from core.service import _index_status, classic_index_settings

PAGE_LIMIT = 4
MAX_PAGES = 3
MAX_DOCUMENTS = PAGE_LIMIT * MAX_PAGES
MAX_SECONDS = 12
_REJECTED_DATASET_ERRORS = {"unauthorized", "forbidden", "not_found"}
_DUPLICATE = "Original text matched. Check the document's current index state. / 原始正文匹配，请查看文档当前索引状态。"
_NOT_FOUND = (
    "No match among the consistently listed and verified originals. / 在两次列表一致且已核验的原件中未找到匹配。"
)


@dataclass(frozen=True)
class Candidate:
    id: str
    file_id: str | None
    size: int | None
    indexing_status: str | None
    enabled: bool | None
    archived: bool | None

    extension: str | None

    def source_identity(self) -> tuple[str, str | None, int | None, str | None]:
        # Each accepted extension maps to exactly one MIME type.
        return self.id, self.file_id, self.size, self.extension


@dataclass
class Coverage:
    scope: str = "bounded_dataset_listing"
    complete: bool = False
    consistent_observations: bool = False
    total_documents: int | None = None
    listed_documents: int = 0
    pages_read: int = 0
    verification_pages_read: int = 0
    requests_attempted: int = 0
    max_pages: int = MAX_PAGES
    max_documents: int = MAX_DOCUMENTS
    max_original_bytes: int = MAX_TEXT_BYTES
    time_limit_seconds: int = MAX_SECONDS
    elapsed_ms: int = 0
    limits: list[str] = field(default_factory=list)


@dataclass
class Match:
    document_id: str
    verified_fingerprint: str
    indexing_status: str | None
    enabled: bool | None
    archived: bool | None

    @property
    def indexed_and_enabled(self) -> bool:
        return self.indexing_status == "completed" and self.enabled is True and self.archived is False


@dataclass
class DuplicateResult:
    status: str = "rejected"
    dataset_id: str | None = None
    fingerprint: str | None = None
    input_fingerprints: Fingerprints | None = None
    normalization_version: str | None = None
    match_mode: str | None = None
    matched_document_ids: list[str] = field(default_factory=list)
    matches: list[Match] = field(default_factory=list)
    has_indexed_and_enabled_match: bool = False
    evidence_type: str = "none"
    checked_documents: int = 0
    coverage: Coverage = field(default_factory=Coverage)
    message: str = ""
    error_code: str | None = None

    def as_result(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Observation:
    documents: list[Candidate] = field(default_factory=list)
    total: int | None = None
    reached_end: bool = False


def _candidate(row: object, secret: str, formats: str = TXT_ONLY) -> Candidate:
    if not isinstance(row, dict):
        raise KnowledgeError("invalid_response")
    doc_id = uuid_string(row.get("id"))
    if doc_id is None or secret in doc_id:
        raise KnowledgeError("invalid_response")
    source = row.get("data_source_info")
    details = row.get("data_source_detail_dict")
    expected_id = uuid_string(source.get("upload_file_id")) if isinstance(source, dict) else None
    file = details.get("upload_file") if isinstance(details, dict) else None
    file_id = None
    size = None
    if row.get("data_source_type") == "upload_file" and isinstance(file, dict):
        if accepts(file.get("extension"), file.get("mime_type"), formats):
            size_value = file.get("size")
            if (
                expected_id
                and uuid_string(file.get("id")) == expected_id
                and type(size_value) is int
                and size_value >= 0
            ):
                file_id, size = expected_id, size_value
    return Candidate(
        doc_id,
        file_id,
        size,
        _index_status(row.get("indexing_status"), secret),
        row["enabled"] if type(row.get("enabled")) is bool else None,
        row["archived"] if type(row.get("archived")) is bool else None,
        file["extension"] if file_id else None,
    )


def _observe(
    client: KnowledgeClient,
    dataset_id: str,
    coverage: Coverage,
    *,
    formats: str,
    verifying: bool = False,
) -> Observation:
    observation = Observation()
    seen = set()
    for page in range(1, MAX_PAGES + 1):
        result = client.scan_documents(dataset_id, page, PAGE_LIMIT)
        if verifying:
            coverage.verification_pages_read += 1
        else:
            coverage.pages_read += 1
        total, rows, has_more = result.get("total"), result.get("data"), result.get("has_more")
        offset = (page - 1) * PAGE_LIMIT
        if (
            type(total) is not int
            or total < 0
            or type(has_more) is not bool
            or type(result.get("page")) is not int
            or result["page"] != page
            or type(result.get("limit")) is not int
            or result["limit"] != PAGE_LIMIT
            or not isinstance(rows, list)
            or len(rows) != min(PAGE_LIMIT, max(0, total - offset))
            or (observation.total is not None and total != observation.total)
        ):
            raise KnowledgeError("pagination_changed")
        more_expected = offset + len(rows) < total
        # Dify 1.15.0 reports has_more on a full last page. Recheck total on the second pass.
        if (more_expected and not has_more) or (not more_expected and has_more and len(rows) != PAGE_LIMIT):
            raise KnowledgeError("pagination_changed")
        observation.total = total
        if not verifying:
            coverage.total_documents = total
        for row in rows:
            document = _candidate(row, client.config.api_key, formats)
            if document.id in seen:
                raise KnowledgeError("pagination_changed")
            seen.add(document.id)
            observation.documents.append(document)
        if not verifying:
            coverage.listed_documents = len(observation.documents)
        if not more_expected:
            observation.reached_end = True
            break
    return observation


def _record_limit(result: DuplicateResult, code: str) -> None:
    if code not in result.coverage.limits:
        result.coverage.limits.append(code)


def _compare(
    client: KnowledgeClient,
    result: DuplicateResult,
    dataset_id: str,
    match_mode: str,
    expected: str,
    formats: str,
) -> None:
    try:
        classic_index_settings(client.get_dataset(dataset_id))
    except KnowledgeError as error:
        if error.code in _REJECTED_DATASET_ERRORS or error.code == "unsupported_dataset":
            result.status = "rejected"
        raise

    first = _observe(client, dataset_id, result.coverage, formats=formats)
    if not first.reached_end:
        _record_limit(result, "scan_limit")
    matched: dict[str, str] = {}
    for candidate in first.documents:
        try:
            if candidate.file_id is None or candidate.size is None:
                raise KnowledgeError("original_unavailable")
            if candidate.size > MAX_TEXT_BYTES:
                raise KnowledgeError("original_too_large")
            archive = client.download_document_zip(dataset_id, candidate.id, MAX_ARCHIVE_BYTES)
            original = read_original(archive, candidate.size)
            if candidate.extension == "md":
                validate_markdown(original)
            verified = getattr(fingerprint_text(original), match_mode)
        except KnowledgeError as error:
            if error.code in {
                "unauthorized",
                "forbidden",
                "rate_limited",
                "scan_timeout",
                "budget",
                "drift",
                "request_timeout",
            }:
                raise
            _record_limit(result, error.code)
            continue
        except UnicodeDecodeError:
            _record_limit(result, "original_unavailable")
            continue
        result.checked_documents += 1
        if verified == expected:
            matched[candidate.id] = verified

    second = _observe(client, dataset_id, result.coverage, formats=formats, verifying=True)
    if (
        first.total != second.total
        or first.reached_end != second.reached_end
        or [doc.source_identity() for doc in first.documents] != [doc.source_identity() for doc in second.documents]
    ):
        raise KnowledgeError("pagination_changed")
    result.coverage.consistent_observations = True
    result.coverage.complete = first.reached_end and result.checked_documents == first.total
    result.matches = [
        Match(doc.id, matched[doc.id], doc.indexing_status, doc.enabled, doc.archived)
        for doc in second.documents
        if doc.id in matched
    ]
    result.matched_document_ids = [match.document_id for match in result.matches]
    result.has_indexed_and_enabled_match = any(match.indexed_and_enabled for match in result.matches)
    if result.checked_documents:
        result.evidence_type = "original_text_zip"
    if result.matches:
        result.status, result.message = "duplicate", _DUPLICATE
    elif result.coverage.complete:
        result.status, result.message = "not_found", _NOT_FOUND
    else:
        raise KnowledgeError(result.coverage.limits[0])


def check_duplicate(
    client: KnowledgeClient,
    dataset_id: object,
    text: object,
    match_mode: object = None,
    formats: object = None,
) -> DuplicateResult:
    started = monotonic()
    result = DuplicateResult()
    before = client.requests_attempted
    prior = client.scan_deadline
    try:
        selected = original_formats(formats)
        target = result.dataset_id = client.config.require_dataset(dataset_id)
        mode = "normalized" if match_mode is None else match_mode
        if mode not in ("raw", "normalized"):
            raise KnowledgeError("invalid_match_mode")
        result.match_mode = mode
        result.normalization_version = NORMALIZATION_VERSION if mode == "normalized" else "none"
        if isinstance(text, str) and client.config.api_key in text:
            raise KnowledgeError("invalid_text")
        result.input_fingerprints = fingerprint_text(utf8_text(text))
        result.fingerprint = expected = getattr(result.input_fingerprints, mode)
        result.status = "inconclusive"
        client.scan_deadline = started + MAX_SECONDS
        with Timeout(MAX_SECONDS, KnowledgeError("scan_timeout")):
            _compare(client, result, target, mode, expected, selected)
            client.check_deadline()
    except KnowledgeError as error:
        if error.code == "scan_timeout":
            result.status = "inconclusive"
            result.coverage.complete = False
            result.matches.clear()
            result.matched_document_ids.clear()
            result.has_indexed_and_enabled_match = False
        result.message, result.error_code = str(error), error.code
        if result.status == "inconclusive":
            _record_limit(result, error.code)
    finally:
        client.scan_deadline = prior
        if result.checked_documents:
            result.evidence_type = "original_text_zip"
        result.coverage.requests_attempted = client.requests_attempted - before
        result.coverage.elapsed_ms = round((monotonic() - started) * 1_000)
    return result
