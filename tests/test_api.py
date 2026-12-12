import json
import shutil
import ssl
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import httpcore

from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.service import get_indexing_status, stored_document_name, write_text
from tests.http_fixture import LocalAPI, Reply
from tests.test_config import DATASET, OTHER_DATASET, SECRET, credentials

DOCUMENT = "ac4c5dfb-9d6c-4c44-a9b3-0f2f86532335"
SECOND_DOCUMENT = "9b605ffa-53ad-4bd8-a421-328721611209"
BATCH = "202612111700000123"
TEXT = "Synthetic body only. 私有测试正文"
BASE = f"/v1/datasets/{DATASET}"
CREATE = f"{BASE}/document/create-by-text"
DOCUMENTS = f"{BASE}/documents"
STATUS = f"{DOCUMENTS}/{BATCH}/indexing-status"


def dataset(**extra):
    return Reply(
        body={"id": DATASET, "provider": "vendor", "indexing_technique": "economy", "doc_form": "text_model"} | extra
    )


def acknowledgment(name, **extra):
    return {"document": {"id": DOCUMENT, "name": name, "indexing_status": "waiting"}, "batch": BATCH} | extra


def row(document_id=DOCUMENT, status="waiting", **extra):
    return {
        "id": document_id,
        "indexing_status": status,
        "completed_segments": 1,
        "total_segments": 2,
        "error": None,
    } | extra


def page(items, *, number=1, total=None, more=False, **extra):
    return Reply(
        body={
            "data": items,
            "page": number,
            "limit": 50,
            "total": len(items) if total is None else total,
            "has_more": more,
        }
        | extra
    )


def candidate(name, document_id=DOCUMENT, **extra):
    return {
        "id": document_id,
        "name": name,
        "data_source_type": "upload_file",
        "created_from": "api",
        "indexing_status": "completed",
    } | extra


def client_for(api):
    return KnowledgeClient(ProviderConfig.from_credentials(credentials(api.url)))


class WriteTests(unittest.TestCase):
    def test_name_handles_unicode_extensions_and_unsafe_characters(self):
        operation_id = "0402aae1-52e6-43b3-9224-79f5e20b8dad"
        name = stored_document_name(" 中文/e\u0301📘\\报告.txt ", operation_id)
        self.assertEqual(name, f"ke-{operation_id}--中文-é📘-报告.txt")
        long_name = stored_document_name("文" * 300, operation_id)
        self.assertEqual(len(long_name), 200)
        self.assertTrue(long_name.startswith(f"ke-{operation_id}--"))

    def test_blank_or_invalid_inputs_do_not_send_requests(self):
        with LocalAPI(lambda _: self.fail("no HTTP request expected")) as api, client_for(api) as client:
            for dataset_id, name, body, code in (
                ("invalid", "title", TEXT, "invalid_dataset_id"),
                (OTHER_DATASET, "title", TEXT, "dataset_not_allowed"),
                (DATASET, "  ", TEXT, "invalid_name"),
                (DATASET, "bad\ud800title", TEXT, "invalid_name"),
                (DATASET, f"title-{SECRET}", TEXT, "invalid_name"),
                (DATASET, "/\\?*\x00", TEXT, "invalid_name"),
                (DATASET, "title", " \n", "invalid_text"),
                (DATASET, "title", "\ud800", "invalid_text"),
                (DATASET, "title", "文" * 400000, "invalid_text"),
            ):
                with self.subTest(code=code):
                    result = write_text(client, dataset_id, name, body)
                    self.assertEqual((result.status, result.error_code), ("rejected", code))
            self.assertEqual(api.requests, [])

    def test_canonical_create_preserves_target_configuration_and_posts_once_per_call(self):
        def route(request):
            if request.path == BASE:
                return dataset(indexing_technique="high_quality", doc_form="hierarchical_model")
            self.assertEqual((request.method, request.path), ("POST", CREATE))
            return Reply(body=acknowledgment(request.body["name"]))

        with LocalAPI(route) as api, client_for(api) as client:
            first = write_text(client, DATASET.upper(), "报告.txt", TEXT)
            second = write_text(client, DATASET, "报告.txt", TEXT)
        self.assertEqual([request.path for request in api.requests], [BASE, CREATE, BASE, CREATE])
        self.assertEqual(Counter(request.method for request in api.requests), {"GET": 2, "POST": 2})
        for receipt, request in zip((first, second), api.requests[1::2], strict=True):
            self.assertEqual(receipt.status, "created")
            self.assertEqual(
                (receipt.document_id, receipt.batch, receipt.indexing_status), (DOCUMENT, BATCH, "waiting")
            )
            self.assertEqual(UUID(receipt.operation_id).version, 4)
            self.assertEqual((receipt.name, receipt.dataset_id), ("报告.txt", DATASET))
            self.assertEqual(request.authorization, f"Bearer {SECRET}")
            self.assertEqual(
                request.body,
                {
                    "name": receipt.stored_name,
                    "text": TEXT,
                    "indexing_technique": "high_quality",
                    "doc_form": "hierarchical_model",
                },
            )
        self.assertNotEqual(first.stored_name, second.stored_name)

    def test_target_api_rejection_is_definitive_before_post(self):
        for code, expected in ((401, "unauthorized"), (403, "forbidden"), (404, "not_found")):
            with self.subTest(code=code):
                with LocalAPI(lambda _: Reply(code, {"message": SECRET + TEXT})) as api, client_for(api) as client:
                    receipt = write_text(client, DATASET, "title", TEXT)
                self.assertEqual((receipt.status, receipt.error_code), ("rejected", expected))
                self.assertEqual([(r.method, r.path) for r in api.requests], [("GET", BASE)])
                self.assertNotIn(SECRET, str(receipt))
                self.assertNotIn(TEXT, str(receipt))

    def test_unsupported_target_never_posts(self):
        for fields in (
            {"provider": "external"},
            {"indexing_technique": None},
            {"doc_form": None},
            {"doc_form": ["bogus"]},
            {"runtime_mode": "rag_pipeline"},
            {"pipeline_id": DOCUMENT},
        ):
            with self.subTest(fields=fields):
                with LocalAPI(lambda _: dataset(**fields)) as api, client_for(api) as client:
                    result = write_text(client, DATASET, "title", TEXT)
                self.assertEqual((result.status, result.error_code), ("rejected", "unsupported_dataset"))
                self.assertEqual([request.method for request in api.requests], ["GET"])

    def test_preflight_response_must_match_requested_dataset(self):
        with LocalAPI(lambda _: dataset(id=OTHER_DATASET)) as api, client_for(api) as client:
            result = write_text(client, DATASET, "title", TEXT)
        self.assertEqual((result.status, result.error_code), ("rejected", "invalid_response"))
        self.assertEqual([request.method for request in api.requests], ["GET"])

    def test_connect_timeout_after_preflight_has_no_post_on_wire(self):
        original_connect = httpcore.SyncBackend.connect_tcp
        connects = []

        def connect(backend, *args, **kwargs):
            connects.append(1)
            if len(connects) == 2:
                raise httpcore.ConnectTimeout("synthetic TCP handshake timeout")
            return original_connect(backend, *args, **kwargs)

        reply = dataset()
        reply.headers["Connection"] = "close"
        with patch.object(httpcore.SyncBackend, "connect_tcp", connect):
            with LocalAPI(lambda _: reply) as api, client_for(api) as client:
                result = write_text(client, DATASET, "title", TEXT)
        self.assertEqual((result.status, result.error_code), ("rejected", "connect_timeout"))
        self.assertEqual([request.method for request in api.requests], ["GET"])
        self.assertEqual(len(connects), 2)

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required to generate the synthetic TLS certificate")
    def test_tls_verification_rejects_untrusted_certificate(self):
        with tempfile.TemporaryDirectory() as directory:
            cert, key = Path(directory) / "cert.pem", Path(directory) / "key.pem"
            subprocess.run(
                [
                    "openssl",
                    "req",
                    "-x509",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-days",
                    "1",
                    "-subj",
                    "/CN=127.0.0.1",
                    "-keyout",
                    str(key),
                    "-out",
                    str(cert),
                ],
                check=True,
                capture_output=True,
            )
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            with LocalAPI(lambda _: self.fail("TLS should fail before HTTP"), tls) as api, client_for(api) as client:
                result = write_text(client, DATASET, "title", TEXT)
        self.assertEqual((result.status, result.error_code), ("rejected", "connect_failed"))
        self.assertEqual(api.requests, [])

    def test_write_timeout_non_json_http_errors_and_broken_receipt_remain_unknown(self):
        cases = (
            ("read_timeout", lambda _: Reply(delay=1.15), "request_timeout"),
            ("disconnect", lambda _: Reply(disconnect=True), "transport_error"),
            ("opaque_400", lambda _: Reply(400, {"message": SECRET + TEXT}), "request_rejected"),
            ("post_401", lambda _: Reply(401), "unauthorized"),
            ("post_403", lambda _: Reply(403), "forbidden"),
            ("post_404", lambda _: Reply(404), "not_found"),
            ("post_429", lambda _: Reply(429), "rate_limited"),
            ("proxy_503", lambda _: Reply(503, (SECRET + TEXT).encode()), "upstream_error"),
            ("successful_non_json", lambda _: Reply(body=b"<html>not JSON</html>"), "invalid_response"),
            ("successful_missing_document", lambda _: Reply(body={"batch": BATCH}), "invalid_response"),
            ("successful_missing_batch", lambda name: Reply(body=acknowledgment(name, batch=None)), "invalid_response"),
            ("successful_wrong_name", lambda _: Reply(body=acknowledgment("wrong title")), "invalid_response"),
        )
        for case, reply, code in cases:
            with self.subTest(case=case):

                def route(request):
                    if request.path == BASE:
                        return dataset()
                    if request.path == CREATE:
                        return reply(request.body["name"])
                    self.assertEqual(request.path, DOCUMENTS)
                    return page([])

                with LocalAPI(route) as api, client_for(api) as client:
                    result = write_text(client, DATASET, "title", TEXT)
                self.assertEqual((result.status, result.error_code), ("unknown", code))
                self.assertIn(result.operation_id, result.stored_name)
                self.assertIsNone(result.document_id)
                self.assertIsNone(result.batch)
                self.assertEqual([request.method for request in api.requests], ["GET", "POST", "GET"])
                self.assertNotIn(SECRET, str(result))
                self.assertNotIn(TEXT, str(result))

    def test_upstream_batch_and_status_cannot_reflect_key_or_full_body(self):
        body = "short-private-body"
        for reflected in (SECRET, body):
            for field in ("batch", "indexing_status"):
                with self.subTest(reflected=reflected, field=field):

                    def route(request):
                        if request.path == BASE:
                            return dataset()
                        if request.path == DOCUMENTS:
                            return page([])
                        self.assertEqual(request.path, CREATE)
                        result = acknowledgment(request.body["name"])
                        target = result if field == "batch" else result["document"]
                        target[field] = reflected
                        return Reply(body=result)

                    with LocalAPI(route) as api, client_for(api) as client:
                        result = write_text(client, DATASET, "title", body)
                    self.assertNotIn(reflected, json.dumps(result.as_result()))
                    self.assertEqual(result.status, "unknown" if field == "batch" else "created")
                    self.assertEqual(Counter(r.method for r in api.requests)["POST"], 1)

    def test_reconciliation_stops_at_three_pages(self):
        stored = ""

        def route(request):
            nonlocal stored
            if request.path == BASE:
                return dataset()
            if request.path == CREATE:
                stored = request.body["name"]
                return Reply(503)
            self.assertEqual(request.path, DOCUMENTS)
            number = int(request.query["page"][0])
            current = [candidate(f"other-{number}-{index}", str(UUID(int=number * 100 + index))) for index in range(50)]
            if number == 1:
                current[0] = candidate(stored)
            return page(current, number=number, total=151, more=True)

        with LocalAPI(route) as api, client_for(api) as client:
            result = write_text(client, DATASET, "title", TEXT)
        self.assertEqual(result.status, "unknown")
        self.assertEqual([r.method for r in api.requests], ["GET", "POST", "GET", "GET", "GET"])

    def test_same_and_cross_origin_redirects_do_not_receive_a_second_request(self):
        with LocalAPI(lambda _: self.fail("redirect destination must stay untouched")) as other:
            for target in ("/should-not-call", f"{other.url}/should-not-call"):
                with self.subTest(target=target):

                    def route(request):
                        if request.path == BASE:
                            return dataset()
                        if request.path == CREATE:
                            return Reply(307, headers={"Location": target})
                        self.assertEqual(request.path, DOCUMENTS)
                        return page([])

                    with LocalAPI(route) as api, client_for(api) as client:
                        result = write_text(client, DATASET, "title", TEXT)
                    self.assertEqual((result.status, result.error_code), ("unknown", "redirect_blocked"))
                    self.assertEqual([request.path for request in api.requests], [BASE, CREATE, DOCUMENTS])
            self.assertEqual(other.requests, [])

    def test_unknown_recovers_an_exact_match_after_fetching_all_pages_and_detail(self):
        stored = ""
        fillers = [candidate(f"other-{i}", str(UUID(int=i + 1))) for i in range(49)]

        def route(request):
            nonlocal stored
            if request.path == BASE:
                return dataset()
            if request.path == CREATE:
                stored = request.body["name"]
                return Reply(502)
            if request.path == DOCUMENTS:
                self.assertEqual(request.query["keyword"], [stored[3:39]])
                if request.query["page"] == ["1"]:
                    return page([candidate(stored)] + fillers, total=50, more=True)
                self.assertEqual(request.query["page"], ["2"])
                return page([], number=2, total=50)
            self.assertEqual(request.path, f"{DOCUMENTS}/{DOCUMENT}")
            self.assertEqual(request.query, {"metadata": ["without"]})
            return Reply(body=candidate(stored))

        with LocalAPI(route) as api, client_for(api) as client:
            result = write_text(client, DATASET, "title", TEXT)
        self.assertEqual(
            (result.status, result.document_id, result.indexing_status), ("created", DOCUMENT, "completed")
        )
        self.assertTrue(result.reconciled)
        self.assertIsNone(result.batch)
        self.assertEqual([request.method for request in api.requests], ["GET", "POST", "GET", "GET", "GET"])

    def test_unknown_cannot_be_confirmed_using_fuzzy_duplicate_or_incomplete_results(self):
        fillers = [candidate(f"other-{i}", str(UUID(int=i + 1))) for i in range(49)]
        cases = (
            ("fuzzy_only", lambda name: page([candidate(name + "-fuzzy")])),
            ("two_exact_matches", lambda name: page([candidate(name), candidate(name, SECOND_DOCUMENT)])),
            ("incomplete_page", lambda name: page([candidate(name)], total=52, more=True)),
            ("incorrect_page", lambda name: page([candidate(name)], number=2)),
            ("missing_pagination", lambda name: Reply(body={"data": [candidate(name)]})),
            ("contradictory_total", lambda name: page([candidate(name)] + fillers, total=70, more=False)),
            ("lookup_error", lambda _: Reply(503)),
        )
        for case, lookup in cases:
            with self.subTest(case=case):
                stored = ""

                def route(request):
                    nonlocal stored
                    if request.path == BASE:
                        return dataset()
                    if request.path == CREATE:
                        stored = request.body["name"]
                        return Reply(503)
                    self.assertEqual(request.path, DOCUMENTS)
                    return lookup(stored)

                with LocalAPI(route) as api, client_for(api) as client:
                    result = write_text(client, DATASET, "title", TEXT)
                self.assertEqual((result.status, result.reconciled), ("unknown", False))
                self.assertEqual([request.method for request in api.requests], ["GET", "POST", "GET"])

    def test_exact_candidate_requires_detail_name_type_source_and_id(self):
        for override in (
            {"name": "mismatch"},
            {"data_source_type": "website"},
            {"created_from": "web"},
            {"id": SECOND_DOCUMENT},
        ):
            with self.subTest(override=override):
                stored = ""

                def route(request):
                    nonlocal stored
                    if request.path == BASE:
                        return dataset()
                    if request.path == CREATE:
                        stored = request.body["name"]
                        return Reply(503)
                    if request.path == DOCUMENTS:
                        return page([candidate(stored)])
                    self.assertEqual(request.path, f"{DOCUMENTS}/{DOCUMENT}")
                    return Reply(body=candidate(stored) | override)

                with LocalAPI(route) as api, client_for(api) as client:
                    result = write_text(client, DATASET, "title", TEXT)
                self.assertEqual((result.status, result.document_id), ("unknown", None))
                self.assertEqual([request.method for request in api.requests], ["GET", "POST", "GET", "GET"])


class IndexStatusTests(unittest.TestCase):
    def test_known_and_new_index_states_and_progress(self):
        for status in ("waiting", "indexing", "completed", "error", "paused", "future_state"):
            with self.subTest(status=status):
                with (
                    LocalAPI(
                        lambda _: Reply(
                            body={"data": [row(status=status, error=SECRET + TEXT if status == "error" else None)]}
                        )
                    ) as api,
                    client_for(api) as client,
                ):
                    result = get_indexing_status(client, DATASET, BATCH)
                self.assertEqual((result.status, result.indexing_status, result.document_id), ("ok", status, DOCUMENT))
                self.assertEqual((result.completed_segments, result.total_segments), (1, 2))
                self.assertEqual(bool(result.documents[0].error), status == "error")
                self.assertNotIn(SECRET, json.dumps(result.as_result()))
                self.assertNotIn(TEXT, json.dumps(result.as_result(), ensure_ascii=False))
                self.assertEqual([(request.method, request.path) for request in api.requests], [("GET", STATUS)])

    def test_multiple_documents_and_optional_filter(self):
        payload = {"data": [row(), row(SECOND_DOCUMENT, "completed", completed_segments=None)]}
        with LocalAPI(lambda _: Reply(body=payload)) as api, client_for(api) as client:
            all_rows = get_indexing_status(client, DATASET, BATCH)
            selected = get_indexing_status(client, DATASET, BATCH, SECOND_DOCUMENT.upper())
            missing = get_indexing_status(client, DATASET, BATCH, OTHER_DATASET)
        self.assertEqual(len(all_rows.documents), 2)
        self.assertIsNone(all_rows.indexing_status)
        self.assertEqual((selected.document_id, selected.indexing_status), (SECOND_DOCUMENT, "completed"))
        self.assertIsNone(selected.completed_segments)
        self.assertEqual((missing.status, missing.error_code), ("not_found", "not_found"))
        self.assertEqual([request.path for request in api.requests], [STATUS] * 3)

    def test_invalid_index_parameters_do_not_use_network(self):
        with LocalAPI(lambda _: self.fail("invalid inputs should not send HTTP")) as api, client_for(api) as client:
            for target, batch, doc, expected in (
                (DATASET, "../v1", None, "invalid_batch"),
                (DATASET, BATCH, "bad-uuid", "invalid_document_id"),
                (OTHER_DATASET, BATCH, None, "dataset_not_allowed"),
            ):
                with self.subTest(expected=expected):
                    result = get_indexing_status(client, target, batch, doc)
                    self.assertEqual((result.status, result.error_code), ("error", expected))
        self.assertEqual(api.requests, [])

    def test_error_not_found_and_invalid_progress(self):
        for reply, status, code in (
            (Reply(404), "not_found", "not_found"),
            (Reply(429), "error", "rate_limited"),
            (Reply(503), "error", "upstream_error"),
            (Reply(body=b"not JSON"), "error", "invalid_response"),
            (Reply(body={"data": [row(total_segments=-1)]}), "error", "invalid_response"),
            (Reply(body={"data": [row(status=SECRET)]}), "error", "invalid_response"),
            (Reply(body={"data": [row(), row()]}), "error", "invalid_response"),
        ):
            with self.subTest(status=status, code=code):
                with LocalAPI(lambda _: reply) as api, client_for(api) as client:
                    result = get_indexing_status(client, DATASET, BATCH)
                self.assertEqual((result.status, result.error_code), (status, code))
                self.assertEqual([request.method for request in api.requests], ["GET"])
