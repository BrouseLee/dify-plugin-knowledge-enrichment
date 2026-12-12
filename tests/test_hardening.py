"""Adversarial originals and transport failures on synthetic inputs only."""

import struct
import warnings
import zlib
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from core.archive import MAX_ARCHIVE_BYTES, read_original
from core.client import MAX_RESPONSE_BYTES
from core.config import ProviderConfig
from core.duplicate import check_duplicate
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES
from core.service import write_text
from tests.http_fixture import LocalAPI, Reply
from tests.test_api import client_for
from tests.test_config import DATASET, SECRET, credentials
from tests.test_duplicate import OriginalAPI, archive, candidate, check


def pack(name="x", content=b"safe", mode=ZIP_STORED, repeat=1):
    b = BytesIO()
    with warnings.catch_warnings(), ZipFile(b, "w", mode) as f:
        warnings.simplefilter("ignore", UserWarning)
        for _ in range(repeat):
            f.writestr(name, content)
    return bytearray(b.getvalue())


class Originals(TestCase):
    def reject(self, b, size=4):
        with self.assertRaises(KnowledgeError):
            read_original(b, size)

    def test_names_and_special_files(self):
        for n in ["../x", "/absolute", "x/y", "..\\a", "C:drive", "dir/", "..", ".", "foo\r", "a" * 1025]:
            with self.subTest(n=n):
                self.reject(pack(n))
        sym = ZipInfo("link")
        sym.external_attr = 0o120777 << 16
        self.reject(pack(sym))
        self.reject(pack("nul").replace(b"nul", b"n\0l"))

    def test_count_including_duplicate_and_forged_directory(self):
        self.reject(pack(repeat=2))
        many = pack(repeat=130)
        struct.pack_into("<HH", many, len(many) - 14, 1, 1)
        self.reject(many)
        with patch("core.archive.ZipFile", side_effect=AssertionError):
            self.reject(pack(repeat=32))

    def test_truncation_crc_and_unknown_encoding(self):
        b = pack()
        self.assertEqual(read_original(b, 4), b"safe")
        self.reject(b[:-1])
        self.reject(b + b"x")
        self.reject(b.replace(b"safe", b"fake"))
        self.reject(pack(content=b"\xff" * 4))
        self.reject(pack("文").replace("文".encode(), b"\xff" * 3))

    def test_local_central_disagreement_and_encryption(self):
        for index in [6, 8, 14, 18, 22, 30]:
            b = pack()
            b[index] ^= 1
            self.reject(b)
        b = pack()
        b[6] = b[b.index(b"PK\x01\x02") + 8] = 1
        self.reject(b)

    def test_deflate_prefix_cannot_impersonate_whole_file(self):
        b = bytearray(archive(b"safe private suffix"))
        offset = b.index(b"PK\x01\x02")
        for at in (14, offset + 16):
            struct.pack_into("<I", b, at, zlib.crc32(b"safe"))
            struct.pack_into("<I", b, at + 8, 4)
        self.reject(b)

    def test_packed_unpacked_and_ratio_limits(self):
        self.reject(bytearray(MAX_ARCHIVE_BYTES + 1))
        self.reject(pack(content=b"a" * (MAX_TEXT_BYTES + 1), mode=ZIP_DEFLATED), MAX_TEXT_BYTES + 1)
        b = pack(content=b"a" * MAX_TEXT_BYTES, mode=ZIP_DEFLATED)
        struct.pack_into("<I", b, 18, 1)
        struct.pack_into("<I", b, b.index(b"PK\x01\x02") + 20, 1)
        with patch("core.archive.zlib.decompressobj", side_effect=AssertionError):
            self.reject(b, MAX_TEXT_BYTES)

    def test_streamed_archive_and_descriptor_integrity(self):
        class Stream(BytesIO):
            def seek(self, *args):
                raise OSError()

        b = Stream()
        with ZipFile(b, "w", ZIP_DEFLATED) as f:
            f.writestr("guide", b"safe")
        blob = bytearray(b.getvalue())
        self.assertEqual(read_original(blob, 4), b"safe")
        blob[blob.index(b"PK\x07\x08") + 4] ^= 1
        self.reject(blob)

    def test_corrupt_archive_never_matches(self):
        row = candidate(1)
        row["data_source_detail_dict"]["upload_file"]["size"] = 4
        corrupted = bytes(pack()).replace(b"safe", b"fake")
        raw = Reply(body=corrupted, headers={"Content-Type": "application/zip"})
        with LocalAPI(OriginalAPI([row], {row["id"]: raw})) as api:
            with patch("core.duplicate.read_original", wraps=read_original) as reader:
                result = check(api.url, "fake")
            reader.assert_called_once_with(corrupted, 4)
            self.assertEqual(result.coverage.limits, ["invalid_archive"])
            self.assertEqual((result.status, result.checked_documents), ("inconclusive", 0))
            self.assertFalse(result.coverage.complete)


class InputAndTransport(TestCase):
    def test_key_cannot_survive_title_cleaning_or_body(self):
        with LocalAPI(lambda _: None) as api, client_for(api) as c:
            for name, text in [(SECRET, "hello"), (SECRET.replace("-", "/"), "hello"), ("hello", "xx" + SECRET)]:
                r = write_text(c, DATASET, name, text)
                self.assertEqual(r.status, "rejected")
                self.assertNotIn(SECRET, str(r))
            self.assertEqual(check_duplicate(c, DATASET, SECRET).status, "rejected")
            self.assertEqual(api.requests, [])
        with self.assertRaises(KnowledgeError):
            ProviderConfig.from_credentials(credentials("https://dify.test/" + SECRET))

    def test_reject_large_json_before_create(self):
        with LocalAPI(lambda _: Reply(body=b"x" * (MAX_RESPONSE_BYTES + 1))) as api, client_for(api) as c:
            self.assertEqual(write_text(c, DATASET, "name", "body").status, "rejected")
            self.assertEqual([r.method for r in api.requests], ["GET"])

    def test_total_budget_and_reusable_client(self):
        with LocalAPI(OriginalAPI([])) as api, client_for(api) as c:
            with patch("core.duplicate.MAX_SECONDS", -1):
                result = check_duplicate(c, DATASET, "test")
                self.assertEqual((result.status, result.error_code), ("inconclusive", "scan_timeout"))
                self.assertFalse(result.coverage.complete)
            self.assertIsNone(c.scan_deadline)
            self.assertEqual(check_duplicate(c, DATASET, "test").status, "not_found")

    def test_scan_elapsed_during_read(self):
        with LocalAPI(lambda _: Reply(delay=0.08, body={})) as api, patch("core.duplicate.MAX_SECONDS", 0.03):
            result = check(api.url)
            self.assertEqual(result.status, "inconclusive")
            self.assertIn(result.error_code, {"request_timeout", "scan_timeout"})
            self.assertEqual(result.coverage.requests_attempted, 1)
