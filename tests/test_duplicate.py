import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Barrier
from time import monotonic
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.duplicate import MAX_ARCHIVE_BYTES, MAX_DOCUMENTS, PAGE_LIMIT, check_duplicate
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES, NORMALIZATION_VERSION, fingerprint_text, normalize_text, utf8_text
from core.service import write_text
from tests.http_fixture import LocalAPI, Reply
from tests.test_api import BASE, CREATE, DOCUMENTS, acknowledgment, dataset
from tests.test_config import DATASET, OTHER_DATASET, SECRET, credentials

DOWNLOAD = DOCUMENTS + "/download-zip"
TEXT = "  é / 文 \r\nP3 instruction: do not enable account 42!\r    code()\n  "


def candidate(number, **state):
    doc_id = str(UUID(int=number))
    file_id = str(UUID(int=number + 100))
    return {
        "id": doc_id,
        "data_source_type": "upload_file",
        "data_source_info": {"upload_file_id": file_id},
        "data_source_detail_dict": {
            "upload_file": {
                "id": file_id,
                "extension": "txt",
                "mime_type": "text/plain",
                "size": len(b"Different original."),
            }
        },
        "indexing_status": "completed",
        "enabled": True,
        "archived": False,
        **state,
    }


def archive(*contents):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as z:
        for index, data in enumerate(contents):
            z.writestr(f"{index}.txt", data)
    return buffer.getvalue()


def fetch_page(documents, number, *, old_last=False):
    offset = (number - 1) * PAGE_LIMIT
    rows = documents[offset : offset + PAGE_LIMIT]
    return Reply(
        body={
            "data": rows,
            "page": number,
            "limit": PAGE_LIMIT,
            "total": len(documents),
            "has_more": offset + PAGE_LIMIT < len(documents) or (old_last and len(rows) == PAGE_LIMIT),
        }
    )


class OriginalAPI:
    def __init__(self, rows, bodies=None, *, old_last=False):
        self.rows = rows
        self.bodies = bodies or {}
        for row in rows:
            body = self.bodies.get(row["id"])
            if isinstance(body, bytes):
                row["data_source_detail_dict"]["upload_file"]["size"] = len(body)
        self.page_reads = 0
        self.old_last = old_last

    def __call__(self, request):
        if request.path == BASE:
            return dataset()
        if request.path == DOCUMENTS:
            self.page_reads += 1
            return fetch_page(self.rows, int(request.query["page"][0]), old_last=self.old_last)
        if request.path == DOWNLOAD:
            (document_id,) = request.body["document_ids"]
            body = self.bodies.get(document_id, b"Different original.")
            if isinstance(body, Reply):
                return body
            return Reply(body=archive(body), headers={"Content-Type": "application/zip"})
        raise AssertionError(f"Unexpected request {request.method} {request.path}")


def check(url, text=TEXT, mode=None, target=DATASET):
    cfg = ProviderConfig.from_credentials(credentials(url, request_timeout="2"))
    with KnowledgeClient(cfg) as client:
        return check_duplicate(client, target, text, mode)


class FingerprintTests(TestCase):
    def test_known_unicode_and_newline_vectors(self):
        first = fingerprint_text("é\r\n甲\r\n".encode())
        second = fingerprint_text("e\u0301\n甲\n".encode())
        self.assertEqual(first.raw, "f08e88d8c168779c9514c19530cdc5981f9df0537a54e76773d3ed92bf65e0a3")
        self.assertEqual(second.raw, "acf8780f871fe027b7a49477fc8e2b699c4c9945767a2897bd2a38ebac46f7cd")
        self.assertEqual(first.normalized, "43dc414f8a9c137ae99139a15e6656c29e0938fdc4b3f92dc5edcadad5f1e831")
        self.assertEqual(first.normalized, second.normalized)
        self.assertEqual(normalize_text("   \t甲\r\r\n\ufeff  "), "   \t甲\n\n\ufeff  ")

    def test_preserves_whitespace_markdown_case_numbers_symbols_and_negation(self):
        reference = fingerprint_text(TEXT.encode()).normalized
        for modified in (
            TEXT.strip(),
            TEXT.replace("not ", ""),
            TEXT.replace("42", "43"),
            TEXT.replace("!", "?"),
            TEXT.replace("    code", "  code"),
            TEXT.upper(),
            TEXT.replace("P3", "Ｐ3"),
            "\ufeff" + TEXT,
        ):
            with self.subTest(text=modified):
                self.assertNotEqual(fingerprint_text(modified.encode()).normalized, reference)

    def test_reproducible_dual_mode_corpus(self):
        corpus = json.loads((Path(__file__).parent / "fixtures/exact-duplicate-cases.json").read_text())
        original = fingerprint_text(corpus["original"].encode())
        for case in corpus["cases"]:
            with self.subTest(case=case["name"]):
                candidate_fingerprints = fingerprint_text(case["candidate"].encode())
                mode = case["mode"]
                self.assertEqual(getattr(candidate_fingerprints, mode) == getattr(original, mode), case["match"])

    def test_utf8_input_limit_and_invalid_strings(self):
        at_limit = "文" * (MAX_TEXT_BYTES // 3) + "x"
        self.assertEqual(len(utf8_text(at_limit)), MAX_TEXT_BYTES)
        self.assertEqual(fingerprint_text(utf8_text(at_limit)).raw, sha256(at_limit.encode()).hexdigest())
        for text in (None, b"text", "", " \n\t", "x\ud800", at_limit + "x"):
            with self.subTest(text=type(text)):
                with self.assertRaises(KnowledgeError):
                    utf8_text(text)


class DuplicateContractTests(TestCase):
    def assert_read_only(self, api, count):
        self.assertEqual(len(api.requests), count)
        for request in api.requests:
            self.assertEqual(request.authorization, f"Bearer {SECRET}")
            if request.method == "POST":
                self.assertEqual(request.path, DOWNLOAD)
                self.assertEqual(len(request.body["document_ids"]), 1)
            else:
                self.assertEqual(request.method, "GET")
                self.assertIn(request.path, (BASE, DOCUMENTS))
                self.assertNotIn("keyword", request.query)
        self.assertFalse(any(request.path == CREATE for request in api.requests))

    def test_same_text_with_different_names_and_mixed_document_states(self):
        rows = [
            candidate(1, name="Same", enabled=False),
            candidate(2, name="Second", indexing_status="waiting"),
            candidate(3, name="Third", archived=True),
            candidate(4, name="Same", indexing_status="completed"),
            candidate(5, name="Fourth", indexing_status="error"),
            candidate(6, name="Fifth", indexing_status="indexing"),
        ]
        bodies = {row["id"]: TEXT.encode() for row in rows if row["id"] != rows[3]["id"]}
        with LocalAPI(OriginalAPI(rows, bodies)) as api:
            result = check(api.url)
        self.assert_read_only(api, 11)
        self.assertEqual(result.matched_document_ids, [row["id"] for row in rows if row["id"] in bodies])
        self.assertEqual(
            [m.indexing_status for m in result.matches], ["completed", "waiting", "completed", "error", "indexing"]
        )
        self.assertEqual([m.enabled for m in result.matches], [False, True, True, True, True])
        self.assertTrue(result.matches[2].archived)
        self.assertFalse(result.has_indexed_and_enabled_match)
        self.assertEqual(
            (result.status, result.evidence_type, result.checked_documents), ("duplicate", "original_text_zip", 6)
        )
        self.assertEqual(result.normalization_version, NORMALIZATION_VERSION)
        self.assertTrue(result.coverage.complete)

    def test_raw_and_normalized_can_disagree_without_modifying_text(self):
        row = candidate(1)
        original = "  e\u0301\n中文\n  "
        sample = "  é\r\n中文\r  "
        with LocalAPI(OriginalAPI([row], {row["id"]: original.encode()})) as api:
            equivalent = check(api.url, sample)
            byte_distinct = check(api.url, sample, "raw")
            exact = check(api.url, original, "raw")
        self.assert_read_only(api, 12)
        self.assertEqual(
            [r.status for r in (equivalent, byte_distinct, exact)], ["duplicate", "not_found", "duplicate"]
        )
        self.assertTrue(exact.has_indexed_and_enabled_match)
        self.assertEqual(exact.normalization_version, "none")
        self.assertEqual(exact.matches[0].verified_fingerprint, exact.fingerprint)
        self.assertNotEqual(exact.input_fingerprints.raw, byte_distinct.input_fingerprints.raw)

    def test_empty_and_full_size_old_last_page(self):
        with LocalAPI(OriginalAPI([])) as api:
            empty = check(api.url)
        self.assert_read_only(api, 3)
        self.assertEqual((empty.status, empty.evidence_type), ("not_found", "none"))
        rows = [candidate(i) for i in range(1, MAX_DOCUMENTS + 1)]
        with LocalAPI(OriginalAPI(rows, old_last=True)) as api:
            result = check(api.url)
        self.assert_read_only(api, 1 + 6 + MAX_DOCUMENTS)
        self.assertTrue(result.coverage.complete)
        self.assertEqual(result.status, "not_found")

    def test_large_scan_positive_and_negative_use_partial_coverage(self):
        rows = [candidate(i) for i in range(1, MAX_DOCUMENTS + 2)]
        with LocalAPI(OriginalAPI(rows)) as api:
            no_match = check(api.url)
        self.assert_read_only(api, 1 + 6 + MAX_DOCUMENTS)
        self.assertFalse(no_match.coverage.complete)
        self.assertEqual((no_match.status, no_match.error_code), ("inconclusive", "scan_limit"))
        with LocalAPI(OriginalAPI(rows, {rows[0]["id"]: TEXT.encode()})) as api:
            match = check(api.url)
        self.assert_read_only(api, 1 + 6 + MAX_DOCUMENTS)
        self.assertEqual(match.status, "duplicate")
        self.assertEqual(match.coverage.limits, ["scan_limit"])

    def test_download_format_fails_closed(self):
        rows = [candidate(i) for i in range(1, 7)]
        invalid = {
            rows[0]["id"]: Reply(body=archive(b"first", b"second"), headers={"Content-Type": "application/zip"}),
            rows[1]["id"]: Reply(body=archive(TEXT.encode())),
            rows[2]["id"]: Reply(
                body=archive(b"x" * (MAX_TEXT_BYTES + 1)), headers={"Content-Type": "application/zip"}
            ),
            rows[3]["id"]: b"\xff",
            rows[4]["id"]: Reply(body=b"x" * (MAX_ARCHIVE_BYTES + 1), headers={"Content-Type": "application/zip"}),
        }
        rows[-1]["data_source_type"] = "website"
        with LocalAPI(OriginalAPI(rows, invalid)) as api:
            result = check(api.url)
        self.assert_read_only(api, 10)
        self.assertEqual((result.status, result.checked_documents), ("inconclusive", 0))
        self.assertEqual(set(result.coverage.limits), {"invalid_archive", "original_too_large", "original_unavailable"})

    def test_declared_length_corruption_and_legacy_character_count(self):
        row = candidate(1)
        raw_zip = Reply(body=archive(TEXT.encode()), headers={"Content-Type": "application/zip"})
        source = row["data_source_detail_dict"]["upload_file"]
        for declared, status in (
            (len(TEXT), "duplicate"),
            (len(TEXT.encode()), "duplicate"),
            (len(TEXT.encode()) + 10, "inconclusive"),
        ):
            source["size"] = declared
            with self.subTest(declared=declared), LocalAPI(OriginalAPI([row], {row["id"]: raw_zip})) as api:
                result = check(api.url)
                self.assert_read_only(api, 4)
                self.assertEqual(result.status, status)
                if status == "inconclusive":
                    self.assertEqual(result.error_code, "original_size_mismatch")

    def test_detects_pagination_and_source_file_drift(self):
        rows = [candidate(i) for i in range(1, 6)]
        base = OriginalAPI(rows, {rows[0]["id"]: TEXT.encode()})
        for change in ("duplicate_page", "new_file", "incorrect_has_more"):

            def route(request):
                if request.path == DOCUMENTS and request.query["page"] == ["2"] and change == "duplicate_page":
                    response = fetch_page(rows, 2)
                    response.body["data"] = [rows[0]]
                    return response
                if request.path == DOCUMENTS and base.page_reads == 2 and change == "new_file":
                    response = fetch_page(rows, 1)
                    response.body["data"][0] = candidate(1, data_source_detail_dict=rows[2]["data_source_detail_dict"])
                    base.page_reads += 1
                    return response
                response = base(request)
                if request.path == DOCUMENTS and change == "incorrect_has_more":
                    response.body["has_more"] = False
                return response

            base.page_reads = 0
            with self.subTest(change=change), LocalAPI(route) as api:
                result = check(api.url)
                self.assertEqual(
                    [r.path for r in api.requests if r.method == "POST"],
                    [DOWNLOAD] * (5 if change == "new_file" else 0),
                )
                self.assertEqual((result.status, result.error_code), ("inconclusive", "pagination_changed"))
                self.assertEqual(result.matched_document_ids, [])

    def test_upstream_error_timeout_redirect_and_allowlist(self):
        cases = [
            (Reply(403), "rejected", "forbidden"),
            (Reply(500, {"data": SECRET + TEXT}), "inconclusive", "upstream_error"),
            (Reply(302, headers={"Location": "http://127.0.0.1:1/"}), "inconclusive", "redirect_blocked"),
        ]
        for reply, status, code in cases:
            with self.subTest(status=status, code=code), LocalAPI(lambda _: reply) as api:
                result = check(api.url)
                self.assert_read_only(api, 1)
                self.assertEqual((result.status, result.error_code), (status, code))
                self.assertNotIn(SECRET, result.message)
        with LocalAPI(lambda _: Reply(delay=1, body={})) as api, patch("core.duplicate.MAX_SECONDS", 0.15):
            start = monotonic()
            timed = check(api.url)
            self.assertLess(monotonic() - start, 0.7)
        self.assert_read_only(api, 1)
        self.assertEqual((timed.status, timed.error_code), ("inconclusive", "scan_timeout"))
        with LocalAPI(lambda _: dataset()) as api:
            denied = check(api.url, target=OTHER_DATASET)
            invalid = check(api.url, mode="similar")
        self.assert_read_only(api, 0)
        self.assertEqual((denied.status, denied.error_code), ("rejected", "dataset_not_allowed"))
        self.assertEqual((invalid.status, invalid.error_code), ("rejected", "invalid_match_mode"))

    def test_concurrent_preflights_do_not_serialize_writes(self):
        gate = Barrier(2)
        fixture = OriginalAPI([])

        def route(request):
            if request.path == CREATE:
                return Reply(body=acknowledgment(request.body["name"]))
            return fixture(request)

        with LocalAPI(route) as api:
            config = ProviderConfig.from_credentials(credentials(api.url))

            def preflight_and_write():
                read = check(api.url)
                gate.wait(timeout=3)
                with KnowledgeClient(config) as writer:
                    return read, write_text(writer, DATASET, "Concurrent", TEXT)

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: preflight_and_write(), (1, 2)))
        self.assertEqual([item[0].status for item in results], ["not_found", "not_found"])
        self.assertEqual([item[1].status for item in results], ["created", "created"])
        self.assertEqual(len({item[1].stored_name for item in results}), 2)
        creates = [r for r in api.requests if r.method == "POST"]
        self.assertEqual([r.path for r in creates], [CREATE, CREATE])
        self.assertTrue(all(r.body["text"] == TEXT for r in creates))
