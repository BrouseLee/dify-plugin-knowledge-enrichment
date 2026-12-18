"""Regression tests adapted from the independent release review."""

import io
import json
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from dify_plugin.file.file import File
from jsonschema import Draft202012Validator, FormatChecker

from core.adapters import read_file, validate_profile
from core.adaptive import MeteredClient
from core.enrichment import decide, run
from core.errors import KnowledgeError
from core.mixed import METHODS
from tests.http_fixture import LocalAPI, Reply

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "docs" / "result.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())

DATASET = "11111111-1111-4111-8111-111111111111"
KEY = "dataset-audit-secret-key-1234567890"


def make_zip(text: bytes, name: str = "doc.txt") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(name, text)
    return buf.getvalue()


def doc_row(doc_id: str, file_id: str, name: str, size: int, status: str = "completed", updated_at: int = 1000):
    return {
        "id": doc_id,
        "name": name,
        "data_source_type": "upload_file",
        "created_from": "api",
        "data_source_info": {"upload_file_id": file_id},
        "data_source_detail_dict": {
            "upload_file": {"id": file_id, "extension": "txt", "mime_type": "text/plain", "size": size}
        },
        "indexing_status": status,
        "enabled": True,
        "archived": False,
        "updated_at": updated_at,
    }


def doc_detail(doc_id: str, file_id: str, name: str, size: int, status: str = "completed", updated_at: int = 1000):
    return {
        "id": doc_id,
        "name": name,
        "data_source_type": "upload_file",
        "created_from": "api",
        "data_source_info": {
            "upload_file": {"id": file_id, "extension": "txt", "mime_type": "text/plain", "size": size}
        },
        "indexing_status": status,
        "enabled": True,
        "archived": False,
        "updated_at": updated_at,
    }


def dataset_obj(count: int, technique: str = "high_quality"):
    return {
        "id": DATASET,
        "provider": "vendor",
        "indexing_technique": technique,
        "doc_form": "text_model",
        "embedding_available": True,
        "embedding_model": "bge-small",
        "embedding_model_provider": "local",
        "document_count": count,
    }


def creds(base_url: str) -> dict:
    return {
        "profile": "knowledge",
        "api_base_url": base_url,
        "api_key": KEY,
        "allowed_dataset_ids": DATASET,
        "allow_insecure_http": "yes",
        "request_timeout": "8",
    }


class CounterExampleTests(unittest.TestCase):
    def test_ce1_recover_latest_status(self):
        created_doc_id = "22222222-2222-4222-8222-222222222222"
        created_file_id = "33333333-3333-4333-8333-333333333333"
        body_text = "Independent audit body for live reconciliation race."
        body_bytes = body_text.encode("utf-8")
        created_name = {}
        detail_calls = 0

        def route(req):
            nonlocal detail_calls
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(0))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                kw = req.query.get("keyword", [""])[0]
                limit = int(req.query["limit"][0])
                if kw and created_name.get("name") and kw in created_name["name"]:
                    row = doc_row(
                        created_doc_id, created_file_id, created_name["name"], len(body_bytes), "waiting", 1000
                    )
                    return Reply(200, {"data": [row], "total": 1, "page": 1, "limit": limit, "has_more": False})
                return Reply(200, {"data": [], "total": 0, "page": 1, "limit": limit, "has_more": False})
            if req.path == f"/v1/datasets/{DATASET}/document/create-by-text" and req.method == "POST":
                created_name["name"] = req.body["name"]
                return Reply(502, {"code": "bad_gateway"})
            if req.path == f"/v1/datasets/{DATASET}/documents/{created_doc_id}" and req.method == "GET":
                detail_calls += 1
                status = "waiting" if detail_calls == 1 else "indexing"
                updated = 1000 if detail_calls == 1 else 1001
                return Reply(
                    200,
                    doc_detail(created_doc_id, created_file_id, created_name["name"], len(body_bytes), status, updated),
                )
            if req.path == f"/v1/datasets/{DATASET}/documents/download-zip" and req.method == "POST":
                return Reply(200, make_zip(body_bytes), {"Content-Type": "application/zip"})
            return Reply(404, {"code": "not_found"})

        with LocalAPI(route) as api:
            result, _, _ = run(creds(api.url), {"content": body_text, "policy": "strict"})

        VALIDATOR.validate(result)
        self.assertEqual(result["status"], "indexing_pending")
        self.assertTrue(result["knowledge_written"])
        self.assertTrue(result["write"]["reconciled"])
        self.assertEqual(result["index"]["status"], "indexing")
        self.assertNotIn("drift", result["errors"])
        self.assertEqual(sum(q.path.endswith("create-by-text") for q in api.requests), 1)
        self.assertEqual(detail_calls, 2)

    def test_ce2_pending_progress(self):
        docs = [
            (
                f"abcdef00-0000-4000-8000-{i:012d}",
                f"abc00000-0000-4000-8000-{i:012d}",
                f"Doc {i}",
                f"Content {i}".encode(),
            )
            for i in range(1, 14)
        ]
        detail_counts = {}

        def route(req):
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(13))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                kw = req.query.get("keyword", [""])[0]
                if kw:
                    return Reply(200, {"data": [], "total": 0, "page": 1, "limit": 12, "has_more": False})
                rows = [
                    doc_row(did.upper(), fid, name, len(b), "waiting" if idx == 0 else "completed")
                    for idx, (did, fid, name, b) in enumerate(docs[:12])
                ]
                return Reply(200, {"data": rows, "total": 13, "page": 1, "limit": 12, "has_more": True})
            if req.path == f"/v1/datasets/{DATASET}/retrieve" and req.method == "POST":
                return Reply(200, {"records": []})
            if req.path.startswith(f"/v1/datasets/{DATASET}/documents/") and req.method == "GET":
                did = req.path.rsplit("/", 1)[1]
                _, fid, name, b = next(d for d in docs if d[0] == did)
                detail_counts[did] = detail_counts.get(did, 0) + 1
                status = ("waiting" if detail_counts[did] == 1 else "completed") if did == docs[0][0] else "completed"
                return Reply(200, doc_detail(did.upper(), fid.upper(), name, len(b), status))
            if req.path == f"/v1/datasets/{DATASET}/documents/download-zip" and req.method == "POST":
                did = req.body["document_ids"][0]
                _, _, _, b = next(d for d in docs if d[0] == did)
                return Reply(200, make_zip(b), {"Content-Type": "application/zip"})
            return Reply(404, {"code": "not_found"})

        with LocalAPI(route) as api:
            result, _, _ = run(creds(api.url), {"content": "Content 1", "policy": "best_effort"})

        VALIDATOR.validate(result)
        self.assertEqual(result["status"], "duplicate_skipped")
        self.assertEqual(result["evidence"]["matched_ids"], [docs[0][0]])
        self.assertTrue(result["evidence"]["active"])
        self.assertEqual(result["evidence"]["checked"], 6)

    def test_ce3_stop_at_budget(self):
        docs = [
            (f"abcdef00-0000-4000-8000-{i:012d}", f"abc00000-0000-4000-8000-{i:012d}", f"Doc {i}", f"Body {i}".encode())
            for i in range(1, 6)
        ]
        zip_calls = 0

        def route(req):
            nonlocal zip_calls
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(5))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                limit = int(req.query["limit"][0])
                page = int(req.query["page"][0])
                start = (page - 1) * limit
                chunk = docs[start : start + limit]
                rows = [doc_row(did, fid, name, len(b)) for did, fid, name, b in chunk]
                return Reply(
                    200, {"data": rows, "total": 5, "page": page, "limit": limit, "has_more": start + len(chunk) < 5}
                )
            if req.path == f"/v1/datasets/{DATASET}/documents/download-zip" and req.method == "POST":
                zip_calls += 1
                did = req.body["document_ids"][0]
                _, _, _, b = next(d for d in docs if d[0] == did)
                return Reply(200, make_zip(b), {"Content-Type": "application/zip"})
            return Reply(404, {"code": "not_found"})

        orig_account = MeteredClient.account_bytes
        zip_seen = 0

        def patched_account(self, size, is_zip):
            nonlocal zip_seen
            orig_account(self, size, is_zip)
            if self.phase == "small" and is_zip:
                zip_seen += 1
                if zip_seen >= 2:
                    raise KnowledgeError("budget")

        with patch.object(MeteredClient, "account_bytes", patched_account):
            with LocalAPI(route) as api:
                result, _, _ = run(creds(api.url), {"content": "Unique text", "policy": "strict"})

        VALIDATOR.validate(result)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(zip_calls, 2)
        self.assertEqual(result["errors"], ["budget"])
        self.assertEqual(result["usage"]["requests"], len(api.requests))

    def test_ce4_poll_expiry(self):
        created_doc_id = "22222222-2222-4222-8222-222222222222"

        def route(req):
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(0))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                return Reply(
                    200, {"data": [], "total": 0, "page": 1, "limit": int(req.query["limit"][0]), "has_more": False}
                )
            if req.path == f"/v1/datasets/{DATASET}/document/create-by-text" and req.method == "POST":
                return Reply(
                    200,
                    {
                        "document": {"id": created_doc_id, "name": req.body["name"], "indexing_status": "waiting"},
                        "batch": "batch-20261217-01",
                    },
                )
            if req.path.endswith("/indexing-status") and req.method == "GET":
                return Reply(
                    200,
                    {
                        "data": [
                            {
                                "id": created_doc_id,
                                "indexing_status": "waiting",
                                "completed_segments": 0,
                                "total_segments": 1,
                            }
                        ]
                    },
                    delay=0.35,
                )
            return Reply(404, {"code": "not_found"})

        with LocalAPI(route) as api:
            result, _, _ = run(
                creds(api.url), {"content": "Slow indexing doc", "policy": "strict", "wait_seconds": "1"}
            )

        VALIDATOR.validate(result)
        self.assertEqual(result["status"], "indexing_pending")
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["knowledge_written"])
        self.assertTrue(any(q.path.endswith("/indexing-status") for q in api.requests))

    def test_ce5_canonical_uuid(self):
        upper_id = "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"
        file_id = "10000000-0000-4000-8000-000000000001"
        body = b"hello world"

        def route(req):
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(1))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                row = doc_row(upper_id, file_id, "Doc 1", len(body))
                return Reply(
                    200, {"data": [row], "total": 1, "page": 1, "limit": int(req.query["limit"][0]), "has_more": False}
                )
            if req.path == f"/v1/datasets/{DATASET}/documents/download-zip" and req.method == "POST":
                return Reply(200, make_zip(body), {"Content-Type": "application/zip"})
            return Reply(404, {"code": "not_found"})

        with LocalAPI(route) as api:
            result, _, _ = run(creds(api.url), {"content": body.decode(), "policy": "strict"})

        VALIDATOR.validate(result)
        self.assertEqual(result["status"], "duplicate_skipped")
        self.assertEqual(result["evidence"]["matched_ids"], [upper_id.lower()])

    def test_ce6_lookup_unavailable(self):
        op_id = "44444444-4444-4444-8444-444444444444"

        def route(req):
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(5))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                return Reply(503, {"code": "unavailable"})
            return Reply(404, {"code": "not_found"})

        with LocalAPI(route) as api:
            result, _, _ = run(creds(api.url), {"content": "Check pending", "pending_operation_id": op_id})

        VALIDATOR.validate(result)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["write"]["status"], "prior_unknown")
        self.assertEqual(result["errors"], ["upstream_error"])

    def test_ce7_input_edges(self):
        c = {"profile": "export_only", "files_origin": " https://FILES.example.org "}
        self.assertEqual(validate_profile(c), "export_only")
        f = File(
            url="https://files.example.org/files/11111111-1111-4111-8111-111111111111/file-preview?timestamp=1700000000&nonce="
            + "a" * 32
            + "&sign="
            + "A" * 43,
            mime_type="text/plain",
            filename="note.txt",
            extension=".txt",
            size=5,
            type="document",
        )
        with patch("core.adapters.httpx.Client") as client:
            response = client.return_value.__enter__.return_value.stream.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {"content-encoding": " IDENTITY ", "content-type": " TEXT/Plain ;charset=UTF-8"}
            response.iter_raw.return_value = [b"hello"]
            self.assertEqual(read_file(f, c, {"requests": 0, "file_bytes": 0}), "hello")
        for bad in [12345, False, " " * 32, "short"]:
            with self.assertRaises(KnowledgeError):
                validate_profile({"profile": "knowledge", "source_secret": bad})
        from tests.test_config import credentials
        from tests.test_enrichment import empty

        with LocalAPI(empty) as api:
            for title in ["?sign=x", "text&SIGN=x", "\ud800"]:
                r = run(credentials(api.url), {"content": "test", "title": title})[0]
                self.assertEqual(r["errors"], ["invalid_name"])
            self.assertFalse(api.requests)
            result = run(credentials(api.url), {"content": "hello", "title": "Design=v2"})[0]
            VALIDATOR.validate(result)
            self.assertTrue(result["knowledge_written"])
        result2, _, _ = run(
            {"profile": "export_only"}, {"output": "export_document", "content": "hello", "attachment": ""}
        )
        VALIDATOR.validate(result2)
        self.assertEqual(result2["status"], "document_generated")

    def test_ce8_best_effort_gating_and_safe_value_text_edge(self):
        """Verifies best_effort strict gating holds + reproduces _safe_value edge on text='waiting'."""
        base_ev = {
            "scope": "candidates",
            "complete": False,
            "matched_ids": [],
            "active": False,
            "checked": 6,
            "revision": False,
            "source_ids": [],
            "methods": list(METHODS),
            "shortlist": [f"00000000-0000-4000-8000-{i:012d}" for i in range(1, 7)],
            "verified_ids": [f"00000000-0000-4000-8000-{i:012d}" for i in range(1, 7)],
        }
        self.assertEqual(decide(base_ev, "best_effort"), "create")
        self.assertEqual(decide({**base_ev, "checked": 5}, "best_effort"), "review_required")
        self.assertEqual(decide({**base_ev, "methods": list(METHODS[:2])}, "best_effort"), "review_required")
        self.assertEqual(
            decide(
                {**base_ev, "shortlist": [base_ev["shortlist"][0]] * 6, "verified_ids": [base_ev["shortlist"][0]] * 6},
                "best_effort",
            ),
            "review_required",
        )
        self.assertEqual(
            decide({**base_ev, "source_ids": ["99999999-9999-4999-8999-999999999999"]}, "best_effort"),
            "review_required",
        )
        self.assertEqual(decide({**base_ev, "revision": True}, "best_effort"), "review_required")

        for out in ("internal", "export_document", "export_data"):
            c = creds("https://api.example.org/v1") if out == "internal" else {"profile": "export_only"}
            r, data, blob = run(c, {"output": out, "policy": "candidate_based", "content": "hello"})
            VALIDATOR.validate(r)
            self.assertEqual(r["status"], "rejected")
            self.assertEqual(r["errors"], ["invalid_policy"])
            self.assertEqual(r["usage"]["requests"], 0)
            self.assertEqual(data, {})
            self.assertIsNone(blob)

        created_doc_id = "22222222-2222-4222-8222-222222222222"

        def route(req):
            if req.path == f"/v1/datasets/{DATASET}" and req.method == "GET":
                return Reply(200, dataset_obj(0))
            if req.path == f"/v1/datasets/{DATASET}/documents" and req.method == "GET":
                return Reply(
                    200, {"data": [], "total": 0, "page": 1, "limit": int(req.query["limit"][0]), "has_more": False}
                )
            if req.path == f"/v1/datasets/{DATASET}/document/create-by-text" and req.method == "POST":
                return Reply(
                    200,
                    {
                        "document": {"id": created_doc_id, "name": req.body["name"], "indexing_status": "waiting"},
                        "batch": "batch-1",
                    },
                )
            return Reply(404, {"code": "not_found"})

        with LocalAPI(route) as api:
            r, _, _ = run(creds(api.url), {"content": "waiting", "policy": "strict"})
        VALIDATOR.validate(r)
        self.assertEqual(r["index"]["status"], "unknown")
        self.assertEqual(r["status"], "created")

    def test_ce9_export_schema_and_review_draft(self):
        """Verifies export_document/export_data schema compliance."""
        r1, d1, b1 = run(
            {"profile": "export_only"},
            {"output": "export_document", "format": "md", "export_policy": "review_draft", "content": "# Title\nBody"},
        )
        VALIDATOR.validate(r1)
        self.assertEqual(r1["status"], "review_required")
        self.assertEqual(r1["export"]["filename"], "review-draft.md")
        self.assertEqual(r1["export"]["mime_type"], "text/markdown")
        self.assertEqual(d1, {})
        self.assertIsNotNone(b1)

        r2, d2, b2 = run(
            {"profile": "export_only"},
            {"output": "export_data", "export_policy": "always_export", "content": "Fact A"},
        )
        VALIDATOR.validate(r2)
        self.assertEqual(r2["status"], "data_generated")
        self.assertEqual(r2["export"]["filename"], "supplement.json")
        self.assertEqual(d2["knowledge_written"], False)
        self.assertEqual(json.loads(b2[0]), d2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
