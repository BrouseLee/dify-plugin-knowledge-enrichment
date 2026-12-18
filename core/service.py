"""Workflow-facing write receipts, reconciliation, and indexing results."""

import re
from dataclasses import asdict, dataclass, field
from typing import Any
from unicodedata import category, normalize
from uuid import uuid4

from core.client import PAGE_SIZE, KnowledgeClient
from core.config import batch_string, uuid_string
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES

MAX_STORED_NAME = 200
MAX_RECONCILIATION_PAGES = 3
_INVALID_NAME_CHARS = frozenset('<>:"/\\|?*')
_INDEX_STATUS = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_CREATED = "Dify confirmed the document. Indexing is separate. / Dify 已确认文档，索引状态需另行查询。"
_RECOVERED = "Confirmed via document lookup. The batch is unavailable. / 已通过文档查询确认，批次不可恢复。"
_UNKNOWN = "Dify may have created the document. Check the stored name before another write. / Dify 可能已创建文档，再次写入前请按实际文档名核对。"
_INDEX_ERROR = (
    "Dify reported an indexing error. Check the document in Dify. / Dify 报告索引错误，请在 Dify 中查看文档。"
)


@dataclass
class WriteReceipt:
    status: str = "rejected"
    operation_id: str | None = None
    dataset_id: str | None = None
    name: str | None = None
    stored_name: str | None = None
    document_id: str | None = None
    batch: str | None = None
    indexing_status: str | None = None
    message: str = ""
    error_code: str | None = None
    reconciled: bool = False

    def as_result(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IndexDocument:
    document_id: str
    indexing_status: str
    completed_segments: int | None
    total_segments: int | None
    error: str | None


@dataclass
class IndexResult:
    status: str = "error"
    dataset_id: str | None = None
    batch: str | None = None
    document_id: str | None = None
    indexing_status: str | None = None
    completed_segments: int | None = None
    total_segments: int | None = None
    documents: list[IndexDocument] = field(default_factory=list)
    message: str = ""
    error_code: str | None = None

    def as_result(self) -> dict[str, Any]:
        return asdict(self)


def stored_document_name(name: object, operation_id: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise KnowledgeError("invalid_name")
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        raise KnowledgeError("invalid_name") from None
    title = "".join(
        "-" if char in _INVALID_NAME_CHARS or category(char) in {"Cc", "Cf"} else char
        for char in normalize("NFC", name)
    ).strip(" .-")
    if not title:
        raise KnowledgeError("invalid_name")
    prefix = f"ke-{operation_id}--"
    return prefix + title[: MAX_STORED_NAME - len(prefix)].rstrip(" .")


def _validated_text(value: object) -> str:
    if isinstance(value, str) and len(value) <= MAX_TEXT_BYTES and value.strip():
        try:
            if len(value.encode("utf-8")) <= MAX_TEXT_BYTES:
                return value
        except UnicodeEncodeError:
            pass
    raise KnowledgeError("invalid_text")


def _safe_value(value: str | None, secret: str, text: str | None = None) -> str | None:
    return (
        value
        if value and secret not in value and (not text or (value != text and (len(text) < 8 or text not in value)))
        else None
    )


def _index_status(value: object, secret: str, text: str | None = None) -> str | None:
    if isinstance(value, str) and _INDEX_STATUS.fullmatch(value):
        return _safe_value(value, secret, text)
    return None


def classic_index_settings(dataset: dict[str, Any]) -> tuple[str, str]:
    technique = dataset.get("indexing_technique")
    form = dataset.get("doc_form")
    if (
        dataset.get("provider") != "vendor"
        or dataset.get("runtime_mode") == "rag_pipeline"
        or dataset.get("pipeline_id")
        or technique not in ("high_quality", "economy")
        or form not in ("text_model", "hierarchical_model", "qa_model")
    ):
        raise KnowledgeError("unsupported_dataset")
    return technique, form


def write_text(
    client: KnowledgeClient,
    dataset_id: object,
    name: object,
    text: object,
    *,
    naming=stored_document_name,
    validate=classic_index_settings,
) -> WriteReceipt:
    receipt = WriteReceipt()
    secret = client.config.api_key
    try:
        target = receipt.dataset_id = client.config.require_dataset(dataset_id)
        operation_id = receipt.operation_id = str(uuid4())
        if not isinstance(name, str) or secret in name:
            raise KnowledgeError("invalid_name")
        stored_name = naming(name, operation_id)
        if secret in stored_name:
            raise KnowledgeError("invalid_name")
        body = _validated_text(text)
        if secret in body:
            raise KnowledgeError("invalid_text")
        receipt.stored_name = stored_name
        receipt.name = name
        technique, form = validate(client.get_dataset(target))
    except KnowledgeError as error:
        receipt.error_code, receipt.message = error.code, str(error)
        return receipt

    try:
        response = client.create_text(
            target,
            {"name": stored_name, "text": body, "indexing_technique": technique, "doc_form": form},
        )
        document = response.get("document")
        if not isinstance(document, dict) or document.get("name") != stored_name:
            raise KnowledgeError("invalid_response")
        document_id = _safe_value(uuid_string(document.get("id")), secret, body)
        batch = _safe_value(batch_string(response.get("batch")), secret, body)
        if document_id is None or batch is None:
            raise KnowledgeError("invalid_response")
    except KnowledgeError as error:
        receipt.error_code = error.code
        if error.before_send:
            receipt.message = str(error)
        else:
            receipt.status, receipt.message = "unknown", _UNKNOWN
            try:
                document = _reconcile(client, target, operation_id, stored_name)
            except KnowledgeError:
                document = None
            if document is not None:
                recovered_id = _safe_value(uuid_string(document.get("id")), secret, body)
                if recovered_id is not None:
                    receipt.status, receipt.message = "created", _RECOVERED
                    receipt.document_id = recovered_id
                    receipt.indexing_status = _index_status(document.get("indexing_status"), secret, body)
                    receipt.reconciled = True
        return receipt

    receipt.status, receipt.message = "created", _CREATED
    receipt.document_id, receipt.batch = document_id, batch
    receipt.indexing_status = _index_status(document.get("indexing_status"), secret, body)
    return receipt


def _reconcile(client: KnowledgeClient, dataset_id: str, operation_id: str, stored_name: str) -> dict[str, Any] | None:
    match = None
    total = None
    seen_ids = set()
    for page in range(1, MAX_RECONCILIATION_PAGES + 1):
        response = client.list_documents(dataset_id, operation_id, page)
        items, has_more = response.get("data"), response.get("has_more")
        page_total, page_number, limit = response.get("total"), response.get("page"), response.get("limit")
        if (
            not isinstance(items, list)
            or type(has_more) is not bool
            or type(page_number) is not int
            or page_number != page
            or type(limit) is not int
            or limit != PAGE_SIZE
            or type(page_total) is not int
            or page_total < 0
            or (total is not None and total != page_total)
            or len(items) != min(PAGE_SIZE, max(0, page_total - (page - 1) * PAGE_SIZE))
        ):
            return None
        total = page_total
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                return None
            document_id = uuid_string(item.get("id"))
            if document_id is None or document_id in seen_ids:
                return None
            seen_ids.add(document_id)
            if item["name"] == stored_name:
                if match is not None:
                    return None
                match = document_id

        if not has_more:
            if len(seen_ids) != total:
                return None
            break
    else:
        return None

    if match is None:
        return None
    document = client.get_document(dataset_id, match)
    if (
        uuid_string(document.get("id")) == match
        and document.get("name") == stored_name
        and document.get("data_source_type") == "upload_file"
        and document.get("created_from") == "api"
    ):
        return document
    return None


def get_indexing_status(
    client: KnowledgeClient, dataset_id: object, batch: object, document_id: object = None
) -> IndexResult:
    result = IndexResult()
    secret = client.config.api_key
    try:
        result.dataset_id = client.config.require_dataset(dataset_id)
        result.batch = _safe_value(batch_string(batch), secret)
        if result.batch is None:
            raise KnowledgeError("invalid_batch")
        if document_id is not None and document_id != "":
            result.document_id = _safe_value(uuid_string(document_id), secret)
            if result.document_id is None:
                raise KnowledgeError("invalid_document_id")

        response = client.get_batch_status(result.dataset_id, result.batch)
        entries = response.get("data")
        if not isinstance(entries, list):
            raise KnowledgeError("invalid_response")
        documents = [_index_document(item, secret) for item in entries]
        if len({item.document_id for item in documents}) != len(documents):
            raise KnowledgeError("invalid_response")
        if result.document_id:
            documents = [item for item in documents if item.document_id == result.document_id]
        if not documents:
            raise KnowledgeError("not_found")
    except KnowledgeError as error:
        if error.code == "not_found":
            result.status = "not_found"
        result.error_code, result.message = error.code, str(error)
        return result

    result.status = "ok"
    result.message = "Index status retrieved. / 已获取索引状态。"
    result.documents = documents
    if len(documents) == 1:
        item = documents[0]
        result.document_id, result.indexing_status = item.document_id, item.indexing_status
        result.completed_segments, result.total_segments = item.completed_segments, item.total_segments
    return result


def _index_document(value: object, secret: str) -> IndexDocument:
    if not isinstance(value, dict):
        raise KnowledgeError("invalid_response")
    document_id = _safe_value(uuid_string(value.get("id")), secret)
    status = _index_status(value.get("indexing_status"), secret)
    if document_id is None or status is None:
        raise KnowledgeError("invalid_response")
    completed, total = value.get("completed_segments"), value.get("total_segments")
    if any(count is not None and (type(count) is not int or count < 0) for count in (completed, total)):
        raise KnowledgeError("invalid_response")
    error = _INDEX_ERROR if status == "error" or value.get("error") else None
    return IndexDocument(document_id, status, completed, total, error)
