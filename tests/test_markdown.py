"""Opt-in Markdown behavior, including unchanged defaults and write boundaries."""

from hashlib import sha256
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import yaml

from core.adapters import read_file
from core.adaptive import verify
from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.duplicate import check_duplicate
from core.enrichment import run
from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES
from core.formats import TXT_MARKDOWN as MD
from core.formats import accepts, original_formats, validate_markdown
from core.reader import read_document, validate_reader
from tests.http_fixture import LocalAPI, Reply
from tests.test_config import DATASET, credentials
from tests.test_duplicate import OriginalAPI, candidate
from tests.test_enrichment import file
from tests.test_mixed import Routes
from tests.test_reader import ARGS, CFG, DATA, DOC, archive, detail

BODY = "\ufeff# 星河\r\n|组|e\u0301|  \r\n~~~py\r\nx\r\n~~~\r\n".encode()
ENABLED = {"original_formats": MD}


def markdown(raw=BODY):
    d = detail(raw)
    d["data_source_info"]["upload_file"].update(extension="md", mime_type="text/markdown", name="sample.md")
    return d


def md_row(i):
    row = candidate(i, name="sample.md")
    row["data_source_detail_dict"]["upload_file"].update(extension="md", mime_type="text/markdown")
    return row


class MarkdownTests(TestCase):
    def test_fixed_options(self):
        for tool in ("enrich_knowledge", "check_duplicate", "read_document"):
            y = yaml.safe_load(Path("tools/" + tool + ".yaml").read_text())
            (f,) = [p for p in y["parameters"] if p["name"] == "original_formats"]
            self.assertEqual((f["required"], f["default"], f["form"]), (False, "txt_only", "form"))
            self.assertEqual([r["value"] for r in f["options"]], ["txt_only", MD])
        self.assertEqual(original_formats(None), "txt_only")
        for value in ("all", "md", "", True, [], {}):
            with self.assertRaises(KnowledgeError):
                original_formats(value)

    def test_unknown_fails_before_io(self):
        with LocalAPI(lambda _: self.fail("unexpected request")) as api:
            c = credentials(api.url)
            self.assertEqual(run(c, dict(content="x", original_formats="all"))[0]["errors"], ["invalid_formats"])
            with KnowledgeClient(ProviderConfig.from_credentials(c)) as client:
                self.assertEqual(check_duplicate(client, DATASET, "x", formats="all").error_code, "invalid_formats")
            with patch("core.reader.KnowledgeClient") as cls:
                self.assertEqual(read_document(CFG, dict(ARGS, original_formats="all"))[0]["status"], "rejected")
                cls.assert_not_called()

    def test_type_pairs(self):
        for ext, mime in [
            ("txt", "text/markdown"),
            ("md", "text/plain"),
            ("md", "application/octet-stream"),
            ("pdf", "text/markdown"),
            ("md", None),
        ]:
            self.assertFalse(accepts(ext, mime, MD))
        for body in [b"\xff", b"\xef\xbb\xbf ", b"a\x00b"]:
            with self.assertRaises(KnowledgeError):
                validate_markdown(body)

    def test_reader_pairing_pin_and_format_drift(self):
        with patch("core.reader.KnowledgeClient") as cls:
            c = cls.return_value.__enter__.return_value
            c.get_dataset.return_value = DATA
            c.get_document.return_value = markdown()
            validate_reader(CFG)
            self.assertEqual(read_document(CFG, ARGS)[0]["status"], "rejected")
            c.download_document_zip.assert_not_called()
            c.download_document_zip.return_value = archive(BODY, "sample.md")
            r, t = read_document(CFG, ARGS | ENABLED)
            self.assertEqual(t.encode(), BODY)
            self.assertEqual(r["source"]["raw_hash"], sha256(BODY).hexdigest())
            self.assertEqual(
                read_document(CFG, dict(ARGS | ENABLED, expected_hash="0" * 64))[0]["status"], "hash_mismatch"
            )
            changed = markdown()
            changed["data_source_info"]["upload_file"].update(extension="txt", mime_type="text/plain")
            c.get_document.side_effect = [markdown(), changed]
            r, t = read_document(CFG, ARGS | ENABLED)
            self.assertEqual((r["status"], t), ("unstable", ""))

    def test_cross_format_and_defaults(self):
        rows = [candidate(1), md_row(2)]
        with LocalAPI(OriginalAPI(rows, {r["id"]: BODY for r in rows})) as api:
            with KnowledgeClient(ProviderConfig.from_credentials(credentials(api.url))) as c:
                x = BODY.decode()
                for setting in (None, "txt_only"):
                    r = check_duplicate(c, DATASET, x, formats=setting)
                    self.assertFalse(r.coverage.complete)
                    self.assertEqual(r.matched_document_ids, [rows[0]["id"]])
                for mode, s, count in [
                    ("raw", x, 2),
                    ("raw", x.replace("\r", ""), 0),
                    ("normalized", x.replace("\r", ""), 2),
                    ("normalized", x.replace("# ", ""), 0),
                ]:
                    r = check_duplicate(c, DATASET, s, mode, MD)
                    self.assertTrue(r.coverage.complete)
                    self.assertEqual(len(r.matches), count)

    def test_invalid_original_is_not_a_miss(self):
        row = md_row(1)
        for b in (b"hi\x00", b"\xff", b"\xef\xbb\xbf"):
            with LocalAPI(OriginalAPI([row], {row["id"]: b})) as api:
                with KnowledgeClient(ProviderConfig.from_credentials(credentials(api.url))) as c:
                    self.assertEqual(check_duplicate(c, DATASET, "x", formats=MD).status, "inconclusive")

    def test_large_pool_and_opt_in(self):
        for fmt, expected in [("txt_only", "insufficient_evidence"), (MD, "duplicate_skipped")]:
            api_route = Routes()
            api_route.rows = [md_row(i + 1) for i in range(13)]
            with LocalAPI(api_route) as api:
                r = run(credentials(api.url), dict(content="Different original.", original_formats=fmt))[0]
                self.assertEqual(r["status"], expected)
                self.assertFalse(r["knowledge_written"])

    def test_reconciliation_stays_txt_and_candidate_drift(self):
        c = Mock(sent=True, recovery=markdown())
        with self.assertRaises(KnowledgeError):
            verify(c, DATASET, DOC, BODY)
        c.download_document_zip.assert_not_called()
        c.sent = False
        c.get_document.side_effect = [markdown(), detail(BODY)]
        c.download_document_zip.return_value = archive(BODY)
        with self.assertRaises(KnowledgeError) as err:
            verify(c, DATASET, DOC, BODY, formats=MD)
        self.assertEqual(err.exception.code, "drift")

    def test_native_attachment_mime_and_bom(self):
        for response in ("application/octet-stream", "text/markdown; charset=utf-8", "text/plain", "text/html"):
            with LocalAPI(lambda q: Reply(body=BODY, headers={"Content-Type": response})) as api:
                cfg = dict(files_origin=api.url, allow_insecure_http="yes")
                args = dict(filename="test.MD", extension=".md", mime_type="text/markdown", size=len(BODY))
                item = file(api.url, **args)
                usage = dict(requests=0, file_bytes=0)
                for change in (
                    {"mime_type": "text/plain"},
                    {"extension": "txt"},
                    {"filename": "fake.md.txt"},
                    {"size": MAX_TEXT_BYTES + 1},
                ):
                    with self.assertRaises(KnowledgeError):
                        read_file(file(api.url, **(args | change)), cfg, usage, MD)
                with self.assertRaises(KnowledgeError):
                    read_file(item, cfg, usage)
                self.assertEqual(usage["requests"], 0)
                if response in ("text/plain", "text/html"):
                    with self.assertRaises(KnowledgeError):
                        read_file(item, cfg, usage, MD)
                else:
                    self.assertEqual(read_file(item, cfg, usage, MD).encode(), BODY)
