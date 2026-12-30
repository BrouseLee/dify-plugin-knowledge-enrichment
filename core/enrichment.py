"""Ordinary enrichment. No model invocation, persistent state or automatic write retry."""

import re
from time import monotonic

from gevent import Timeout, sleep

from core.adapters import export, input_text, readable, source_marker, upstream, validate_profile
from core.adaptive import MeteredClient, inspect, settings, verify
from core.config import ProviderConfig, uuid_string
from core.errors import KnowledgeError
from core.formats import original_formats
from core.mixed import LIMIT, METHODS
from core.service import _index_status, get_indexing_status, stored_document_name, write_text

POLICIES = ("strict", "best_effort", "preview_only")

MESSAGES = {
    "duplicate_skipped": "Original matched. No new document. / 原件相同，已跳过。",
    "candidate_no_match": "No exact match observed. Check coverage. / 核验范围内未命中，请查看覆盖范围。",
    "review_required": "Review before creating or distributing. / 请人工核对后再新增或分发。",
    "created": "Creation confirmed. / 已确认创建。",
    "indexing_pending": "Document exists. Indexing pending. / 文档已存在，等待索引。",
    "indexing_failed": "Document exists. Indexing failed. / 文档已存在，索引失败。",
    "document_generated": "File generated. No knowledge write. / 已生成文件，未写入知识库。",
    "data_generated": "JSON generated. No knowledge write. / 已生成 JSON，未写入知识库。",
    "insufficient_evidence": "Verification incomplete. No write. / 证据不足，未新增。",
    "write_unknown": "Do not retry. Reconcile the operation first. / 写入未决，请先核对，勿重试。",
    "partial_success": "Creation confirmed. Check follow-up errors. / 已确认创建，后续操作异常。",
    "rejected": "Check profile, input and permissions. / 请核对档案、输入与权限。",
}


def decide(e, policy):
    if e["revision"]:
        return "review_required"
    if e["matched_ids"]:
        return "duplicate_skipped" if e["active"] else "review_required"
    if policy == "preview_only":
        return "candidate_no_match"
    if policy not in ("strict", "best_effort"):
        return "review_required"
    if e.get("scope") == "bounded_listing" and e["complete"] and e.get("checked") == e["total"]:
        return "create"
    if (
        policy == "best_effort"
        and e.get("scope") == "candidates"
        and e.get("methods") == list(METHODS)
        and e.get("checked") == LIMIT
        and len(set(e.get("shortlist", []))) == LIMIT
        and e.get("verified_ids") == e["shortlist"]
        and set(e.get("source_ids", [])) <= set(e["verified_ids"])
    ):
        return "create"
    return "review_required"


def internal(client, p, c, t, r):
    policy = p.get("policy", "strict")
    ids = client.config.allowed_dataset_ids
    target = client.config.require_dataset(p.get("dataset_id") or (ids[0] if len(ids) == 1 else None))
    identity = r["identity"]
    identity["dataset_id"] = target
    title = p.get("title") or "Knowledge note"
    marker = source_marker(c, target, p.get("source_id"))
    identity["source_marker"] = marker or None
    e = r["evidence"]
    pending = p.get("pending_operation_id")
    if pending:
        op = uuid_string(pending)
        if not op:
            raise KnowledgeError("invalid_response")
        identity["operation_id"] = op
        r["write"]["status"] = "prior_unknown"
        settings(client.get_dataset(target), lookup=True)
        rows = client.list_documents(target, op, 1).get("data")
        if not isinstance(rows, list):
            raise KnowledgeError("invalid_response")
        candidates = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                raise KnowledgeError("invalid_response")
            i = uuid_string(row.get("id"))
            if not i or i in seen or client.config.api_key in i:
                raise KnowledgeError("invalid_response")
            seen.add(i)
            if row["name"].lower().endswith(op):
                candidates.append(i)
        e["operation_candidates"] = candidates
        return "review_required"
    dataset = client.get_dataset(target)
    initial = settings(dataset)
    embedding = (dataset.get("embedding_model"), dataset.get("embedding_model_provider"))
    wait = str(p.get("wait_seconds") or "0")
    if not wait.isascii() or not wait.isdigit() or len(wait) > 2 or int(wait) > 10:
        raise KnowledgeError("invalid_timeout")
    try:
        with Timeout(12, KnowledgeError("budget")):
            inspect(client, target, t, identity["content_hash"], marker, e, initial[0])
            if type(dataset.get("document_count")) is not int or dataset["document_count"] != e["total"]:
                raise KnowledgeError("drift")
    except KnowledgeError as exc:
        r["errors"].append(exc.code)
        return "insufficient_evidence"
    decision = decide(e, policy)
    r["decision"]["intent"] = decision
    r["decision"]["basis"] = "match" if e["matched_ids"] else "candidate_no_match"
    if decision != "create":
        return decision

    def naming(name, op):
        identity["operation_id"] = op
        n = readable(name, op, identity["content_hash"], marker)
        if any(c.get(k) and c[k] in n for k in ["source_secret", "api_key"]):
            raise KnowledgeError("invalid_name")
        identity.update(title=name, stored_name=n)
        return n

    def preflight(dataset):
        if (
            settings(dataset) != initial
            or (dataset.get("embedding_model"), dataset.get("embedding_model_provider")) != embedding
            or type(dataset.get("document_count")) is not int
            or dataset["document_count"] != e["total"]
        ):
            raise KnowledgeError("drift")
        if r["usage"]["requests"] > 27 or client.deadline - monotonic() < 10:
            raise KnowledgeError("budget")
        return initial

    receipt = write_text(client, target, title, t, naming=naming, validate=preflight)
    if receipt.error_code:
        r["errors"].append(receipt.error_code)
    if receipt.status == "unknown":
        return "write_unknown"
    if receipt.status != "created":
        return "insufficient_evidence" if receipt.error_code in ("drift", "budget") else "rejected"
    if receipt.reconciled:
        ok, _, name, latest = verify(client, target, receipt.document_id, t.encode())
        receipt.indexing_status = _index_status(latest, client.config.api_key, t)
        if not ok or name != identity["stored_name"]:
            return "write_unknown"
    identity["document_id"] = receipt.document_id
    r["write"].update(status="created", batch=receipt.batch, reconciled=receipt.reconciled)
    r["knowledge_written"] = True
    status = receipt.indexing_status
    r["index"]["status"] = status or "unknown"
    until = min(client.deadline, monotonic() + int(wait))
    if int(wait) and receipt.batch:
        # A local polling window expiring is normal. Transport failures still surface.
        with Timeout(int(wait), False):
            while monotonic() < until and client.usage["requests"] < 32:
                idx = get_indexing_status(client, target, receipt.batch, receipt.document_id)
                if idx.status != "ok":
                    r["errors"].append(idx.error_code or "index_query")
                    return "partial_success"
                status = idx.indexing_status
                r["index"]["status"] = status
                if status in ("completed", "error", "failed"):
                    break
                sleep(max(0, min(0.5, until - monotonic())))
    if status in ("failed", "error"):
        return "indexing_failed"
    if status and status != "completed":
        return "indexing_pending"
    return "created"


def run(c, p):
    start = monotonic()
    deadline = start + 30
    usage = dict(requests=0, response_bytes=0, file_bytes=0, zip_bytes=0, check_requests=0, check_bytes=0, check_zip=0)
    r = dict(
        schema_version="1.1",
        knowledge_written=False,
        identity=dict(
            title=None,
            dataset_id=None,
            document_id=None,
            operation_id=None,
            content_hash=None,
            source_marker=None,
            stored_name=None,
        ),
        evidence=dict(
            scope="none",
            complete=False,
            matched_ids=[],
            active=False,
            checked=0,
            revision=False,
            source_ids=[],
            upstream="not_provided",
        ),
        decision={},
        write=dict(status="not_attempted"),
        index=dict(status="not_requested"),
        export=dict(status="not_requested"),
        usage=usage,
        errors=[],
    )
    client = None
    data = {}
    blob = None
    try:
        with Timeout(30, KnowledgeError("budget")):
            validate_profile(c)
            if p.get("mode", "normal") != "normal":
                raise KnowledgeError("invalid_response")
            output = p.get("output", "internal")
            if output not in ("internal", "export_document", "export_data"):
                raise KnowledgeError("invalid_response")
            if p.get("policy", "strict") not in POLICIES:
                raise KnowledgeError("invalid_policy")
            if output == "internal":
                config = ProviderConfig.from_credentials(c)
                for key in ("dataset_id", "source_id", "pending_operation_id", "title"):
                    if p.get(key) is not None and not isinstance(p[key], str):
                        raise KnowledgeError("invalid_response")
                ids = config.allowed_dataset_ids
                ds = config.require_dataset(p.get("dataset_id") or (ids[0] if len(ids) == 1 else None))
                source_marker(c, ds, p.get("source_id"))
                if p.get("pending_operation_id") and not uuid_string(p["pending_operation_id"]):
                    raise KnowledgeError("invalid_response")
                title = p.get("title") or "Knowledge note"
                stored_document_name(title, "")
                if (
                    len(title.encode()) > 1024
                    or any(c.get(k) and c[k] in title for k in ("source_secret", "api_key"))
                    or re.search(r"(?<!\w)sign=", title, re.IGNORECASE)
                ):
                    raise KnowledgeError("invalid_name")
                r["identity"]["title"] = title
            t, digest = input_text(p, c, usage)
            r["identity"]["content_hash"] = digest
            r["evidence"]["upstream"] = upstream(p.get("evidence"))
            if output in ("export_document", "export_data"):
                status, data, blob = export(p, t, r)
            elif output == "internal":
                r["decision"]["policy"] = p.get("policy", "strict")
                with MeteredClient(config, usage, deadline) as client:
                    client.formats = original_formats(p.get("original_formats"))
                    status = internal(client, p, c, t, r)
            else:
                raise KnowledgeError("invalid_response")
    except Exception as err:
        r["errors"].append(err.code if isinstance(err, KnowledgeError) else "invalid_response")
        if r["knowledge_written"]:
            status = "partial_success"
        elif client and client.sent:
            status = "write_unknown"
        elif r["write"]["status"] == "prior_unknown" or (client and usage["check_requests"]):
            status = "insufficient_evidence"
        else:
            status = "rejected"
    if status == "write_unknown":
        r["write"]["status"] = "unknown"
        r["knowledge_written"] = None
    r["decision"]["action"] = r["decision"].get("intent", status)
    r.update(status=status, message=MESSAGES[status])
    usage["elapsed_ms"] = round((monotonic() - start) * 1000)
    return r, data, blob
