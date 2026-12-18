import json
import unittest
from time import monotonic
from unittest.mock import patch
from uuid import uuid4

from dify_plugin.file.file import File

from core.adapters import readable, source_marker, upstream, validate_profile
from core.adaptive import MeteredClient, settings
from core.config import ProviderConfig
from core.enrichment import decide, run
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES
from core.mixed import plan, rank
from tests.http_fixture import LocalAPI, Reply
from tests.test_api import BASE, CREATE, DOCUMENTS, acknowledgment, dataset, page
from tests.test_config import DATASET, OTHER_DATASET, credentials

EXPORT = {"profile": "export_only"}


def file(origin, **kw):
    fields = dict(
        filename="note.txt",
        mime_type="text/plain",
        extension=".txt",
        type="document",
        size=3,
        url=f"{origin}/files/{DATASET}/file-preview?timestamp=1797334268&nonce="
        + "f" * 32
        + "&sign="
        + "a" * 43
        + "%3D",
    )
    return File(**(fields | kw))


def empty(q):
    if q.path == BASE:
        return dataset(document_count=0)
    if q.path == DOCUMENTS:
        return page([], limit=int(q.query["limit"][0]))
    if q.path == CREATE:
        return Reply(body=acknowledgment(q.body["name"]))
    return Reply(status=500)


class Unified(unittest.TestCase):
    def test_profile_isolation(self):
        self.assertEqual(validate_profile(EXPORT), "export_only")
        with self.assertRaises(KnowledgeError):
            validate_profile(EXPORT | dict(api_key="old"))
        with self.assertRaises(KnowledgeError):
            ProviderConfig.from_credentials(credentials("https://dify.test") | EXPORT)

    def test_no_network_before_authorization(self):
        with LocalAPI(empty) as api:
            for c in [EXPORT, credentials(api.url)]:
                r = run(
                    c | dict(files_origin=api.url, allow_insecure_http="yes"),
                    dict(attachment=file(api.url), dataset_id=OTHER_DATASET),
                )[0]
                self.assertEqual(r["status"], "rejected")
            self.assertFalse(api.requests)

    def test_strict_single(self):
        with LocalAPI(empty) as api:
            r = run(credentials(api.url), dict(content="body"))[0]
            self.assertTrue(r["knowledge_written"])
            self.assertTrue(r["evidence"]["complete"])
            self.assertEqual(sum(q.path == CREATE for q in api.requests), 1)
            self.assertTrue(r["identity"]["stored_name"].endswith(r["identity"]["operation_id"]))

    def test_multiple_requires_id(self):
        with LocalAPI(empty) as api:
            self.assertEqual(
                run(credentials(api.url, allowed_dataset_ids=DATASET + "," + OTHER_DATASET), dict(content="x"))[0][
                    "status"
                ],
                "rejected",
            )
            self.assertFalse(api.requests)

    def test_preview(self):
        with LocalAPI(empty) as api:
            r = run(credentials(api.url), dict(content="x", policy="preview_only"))[0]
            self.assertEqual(r["status"], "candidate_no_match")
            self.assertFalse(any(q.path == CREATE for q in api.requests))

    def test_unknown_no_retry(self):
        with LocalAPI(lambda q: Reply(disconnect=True) if q.path == CREATE else empty(q)) as api:
            r = run(credentials(api.url), dict(content="x"))[0]
            self.assertEqual(r["status"], "write_unknown")
            self.assertIsNone(r["knowledge_written"])
            self.assertEqual(sum(q.path == CREATE for q in api.requests), 1)

    def test_index_failure_keeps_receipt(self):
        with LocalAPI(empty) as api:
            r = run(credentials(api.url), dict(content="x", wait_seconds="1"))[0]
            self.assertEqual(r["status"], "partial_success")
            self.assertEqual(r["write"]["status"], "created")

    def test_preexisting_unknown(self):
        with LocalAPI(empty) as api:
            r = run(credentials(api.url), dict(content="x", pending_operation_id=str(uuid4())))[0]
            self.assertEqual(r["status"], "review_required")
            self.assertFalse(any(q.path == CREATE for q in api.requests))

    def test_deadline_with_complete_flag(self):
        from core.duplicate import Coverage, DuplicateResult

        res = DuplicateResult(
            status="not_found", coverage=Coverage(complete=True, total_documents=0), error_code="budget"
        )
        with LocalAPI(empty) as api, patch("core.adaptive.check_duplicate", return_value=res):
            r = run(credentials(api.url), dict(content="x"))[0]
            self.assertEqual(r["status"], "insufficient_evidence")
            self.assertNotIn(CREATE, [q.path for q in api.requests])

    def test_invalid_falsey(self):
        for k in ["pending_operation_id", "source_id", "dataset_id", "title"]:
            r = run(credentials("https://test.invalid"), {"content": "x", k: False})[0]
            self.assertEqual((r["status"], r["usage"]["requests"]), ("rejected", 0))

    def test_title_redaction(self):
        key = "s" * 32
        r = run(credentials("https://test.invalid", source_secret=key), dict(content="text", title="y" * 240 + key))[0]
        self.assertNotIn(key, json.dumps(r))
        self.assertEqual(r["status"], "rejected")

    def test_windows(self):
        for text in [" " * 400 + "字" + " " * 900, "示例" * 700, "0123"]:
            q = plan(text).queries
            self.assertTrue(1 <= len(q) <= 3)
            self.assertTrue(all(0 < len(i) <= 200 for i in q))

    def test_policy(self):
        e = dict(complete=False, matched_ids=[], active=False, revision=False)
        self.assertEqual(decide(e, "strict"), "review_required")
        self.assertEqual(decide(e, "candidate_based"), "review_required")
        self.assertEqual(decide(e | dict(revision=True), "candidate_based"), "review_required")
        self.assertEqual(decide(e | dict(matched_ids=["a"]), "candidate_based"), "review_required")
        self.assertEqual(decide(e | dict(matched_ids=["a"], active=True), "strict"), "duplicate_skipped")

    def test_competing(self):
        pool, over = rank(["f"], ["s", "f"], ["p"], [["a", "b", "c", "d"], ["b", "e"]], ["w"])
        self.assertEqual(pool[:4], ["f", "s", "p", "b"])
        self.assertFalse(over)
        self.assertTrue(rank([], list(range(7)), [], [], [])[1])

    def test_naming(self):
        op = str(uuid4())
        secret = dict(source_secret="q" * 32)
        marker = source_marker(secret, DATASET, "low")
        self.assertNotEqual(marker, source_marker(secret, OTHER_DATASET, "low"))
        n = readable("🧭指南" * 100, op, "b" * 64, marker)
        self.assertEqual(len(n), 200)
        self.assertTrue(n.startswith("🧭指南") and n.endswith(op))
        self.assertNotIn("low", n)
        self.assertEqual(source_marker({}, DATASET, None), "")
        with self.assertRaises(KnowledgeError):
            source_marker({}, DATASET, "low")

    def test_limits(self):
        with LocalAPI(empty) as api:
            for key, n in [
                ("requests", 32),
                ("check_requests", 24),
                ("check_bytes", 8 * MAX_TEXT_BYTES),
                ("check_zip", 4 * MAX_TEXT_BYTES),
            ]:
                u = dict(requests=0, check_requests=0, check_bytes=0, check_zip=0)
                u[key] = n
                with MeteredClient(ProviderConfig.from_credentials(credentials(api.url)), u, monotonic() + 10) as m:
                    m.phase = "candidate"
                    with self.assertRaises(KnowledgeError):
                        m.download_document_zip(DATASET, DATASET, 1000)
            self.assertFalse(api.requests)

    def test_normal_only(self):
        for attrs in [dict(doc_form="qa_model"), dict(summary_index_setting=dict(enable=True))]:
            with self.assertRaises(KnowledgeError):
                settings(dataset(**attrs).body)

    def test_upstream(self):
        self.assertEqual(upstream([]), "incomplete")
        self.assertEqual(upstream(None), "not_provided")
        self.assertEqual(upstream([], trusted="failed"), "failed")
        self.assertEqual(upstream([], trusted="success"), "empty")
        self.assertEqual(upstream([{"success": True}]), "incomplete")

    def test_gap_no_signal(self):
        r, data, b = run(
            EXPORT,
            dict(content="success", output="export_data", export_policy="gap_only", evidence=[], trusted="success"),
        )
        self.assertEqual(r["status"], "review_required")
        self.assertFalse(data or b)

    def test_json(self):
        r, data, b = run(EXPORT, dict(content="正文", output="export_data"))
        self.assertEqual(r["status"], "data_generated")
        self.assertEqual(json.loads(b[0]), data)
        self.assertFalse(r["knowledge_written"])
        self.assertNotIn("正文", str(r))
        self.assertIsNone(run(EXPORT, dict(content="x" * MAX_TEXT_BYTES, output="export_data"))[2])

    def test_signed_file_no_auth(self):
        with LocalAPI(lambda q: Reply(body=b"abc", headers={"Content-Type": "application/octet-stream"})) as api:
            c = EXPORT | dict(files_origin=api.url, allow_insecure_http="yes")
            r, _, b = run(c, dict(attachment=file(api.url), output="export_document"))
            self.assertEqual(b[0], b"abc")
            self.assertIsNone(api.requests[0].authorization)
            self.assertNotIn("sign=", str(r))

    def test_bad_files(self):
        with LocalAPI(lambda q: Reply(body=b"abcd", headers={"Content-Type": "text/plain"})) as api:
            c = EXPORT | dict(files_origin=api.url, allow_insecure_http="yes")
            for f in [
                file(api.url, size=MAX_TEXT_BYTES + 1),
                file(api.url, filename="x.md"),
                file(api.url, url=file(api.url).url + "&sign=a"),
                file("https://untrusted.invalid"),
                file(api.url),
            ]:
                self.assertEqual(run(c, dict(attachment=f, output="export_document"))[0]["status"], "rejected")
            self.assertEqual(len(api.requests), 1)

    def test_confirmed_creation_with_failed_index(self):
        def failed(q):
            if q.path == CREATE:
                body = acknowledgment(q.body["name"])
                body["document"]["indexing_status"] = "error"
                return Reply(body=body)
            return empty(q)

        with LocalAPI(failed) as api:
            r = run(credentials(api.url), dict(content="test"))[0]
            self.assertEqual(r["status"], "indexing_failed")
            self.assertTrue(r["knowledge_written"])
            self.assertEqual(r["write"]["status"], "created")
            self.assertEqual(sum(q.path == CREATE for q in api.requests), 1)

    def test_preflight_drift(self):
        calls = 0

        def changed(q):
            nonlocal calls
            if q.path == BASE:
                calls += 1
                return dataset(document_count=calls - 1)
            return empty(q)

        with LocalAPI(changed) as api:
            r = run(credentials(api.url), dict(content="test", policy="strict"))[0]
            self.assertEqual((r["status"], r["errors"]), ("insufficient_evidence", ["drift"]))
            self.assertNotIn(CREATE, [q.path for q in api.requests])

    def test_preflight_reserves_reconciliation(self):
        def depleted(client, target, text, digest, marker, evidence, technique):
            evidence.update(total=0, complete=True, scope="bounded_listing")
            client.usage["requests"] = 27

        with LocalAPI(empty) as api, patch("core.enrichment.inspect", side_effect=depleted):
            r = run(credentials(api.url), dict(content="test"))[0]
            self.assertEqual((r["status"], r["errors"]), ("insufficient_evidence", ["budget"]))
            self.assertNotIn(CREATE, [q.path for q in api.requests])

    def test_utf8_budgets(self):
        for t in ["字" * (MAX_TEXT_BYTES // 3 + 1), "bad\0text", "   "]:
            r, data, blob = run(EXPORT, dict(content=t, output="export_document"))
            self.assertEqual(r["status"], "rejected")
            self.assertFalse(data or blob)
        r, _, blob = run(EXPORT, dict(content="x" * MAX_TEXT_BYTES, output="export_document", format="md"))
        self.assertEqual(len(blob[0]), MAX_TEXT_BYTES)
        self.assertEqual(r["usage"]["requests"], 0)

    def test_retired_candidate_policy_denied_before_network(self):
        with LocalAPI(empty) as api:
            r = run(credentials(api.url), dict(content="test", policy="candidate_based"))[0]
            self.assertEqual(r["status"], "rejected")
            self.assertFalse(api.requests)

    def test_small_budget_and_deadline_stop_before_send(self):
        with LocalAPI(empty) as api:
            for kwargs, expired in [
                ({"check_bytes": 20 * MAX_TEXT_BYTES}, False),
                ({}, True),
                ({"check_bytes": 20 * MAX_TEXT_BYTES - 1}, False),
            ]:
                usage = dict(requests=0, check_requests=0, check_bytes=0, check_zip=0) | kwargs
                with MeteredClient(
                    ProviderConfig.from_credentials(credentials(api.url)), usage, monotonic() + 10
                ) as client:
                    client.phase = "small"
                    if expired:
                        client.check_until = monotonic() - 1
                    with self.assertRaises(KnowledgeError) as ctx:
                        client.get_dataset(DATASET)
                    self.assertEqual(ctx.exception.code, "budget")
                    self.assertEqual(usage["requests"], len(api.requests))
                    self.assertEqual(usage["check_requests"], len(api.requests))
            self.assertEqual(len(api.requests), 1)

    def test_pending_malformed_response_is_read_only(self):
        op = str(uuid4())
        for data in [None, {}, [None], [{}], [dict(id=DATASET, name=None)], [dict(id="bad", name=op)]]:
            with (
                self.subTest(data=data),
                LocalAPI(lambda q: empty(q) if q.path == BASE else Reply(body=dict(data=data))) as api,
            ):
                r = run(credentials(api.url), dict(content="prior", pending_operation_id=op))[0]
                self.assertEqual(
                    (r["status"], r["write"]["status"], r["errors"]),
                    ("insufficient_evidence", "prior_unknown", ["invalid_response"]),
                )
                self.assertEqual(r["identity"]["operation_id"], op)
                self.assertTrue(all(q.method == "GET" for q in api.requests))

    def test_poll_reaches_completed(self):
        from tests.test_api import STATUS, row

        statuses = iter(["waiting", "completed"])

        def route(q):
            if q.path == STATUS:
                return Reply(body=dict(data=[row(status=next(statuses))]))
            return empty(q)

        with LocalAPI(route) as api:
            r = run(credentials(api.url), dict(content="poll", wait_seconds="3"))[0]
            self.assertEqual((r["status"], r["index"]["status"]), ("created", "completed"))
            self.assertEqual(sum(q.path == STATUS for q in api.requests), 2)
