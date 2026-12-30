"""Deterministic reader and fail-closed Workflow boundaries. No network or model."""

import io
import json
import os
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import yaml

from core.config import ProviderConfig
from core.errors import KnowledgeError
from core.reader import LIMIT, read_document, validate_reader

DS, DOC, FILE, RULE = [str(i) * 8 + "-1111-4111-8111-111111111111" for i in range(1, 5)]
KEY = "synthetic-reader-private-key"
CFG = dict(
    profile="prompt_reader",
    reader_document_id=DOC,
    allowed_dataset_ids=DS,
    reader_api_key=KEY,
    api_base_url="https://example.invalid",
)
ARGS = dict(dataset_id=DS, document_id=DOC)
DATA = dict(
    id=DS,
    provider="vendor",
    indexing_technique="economy",
    runtime_mode="general",
    summary_index_setting=dict(enable=False),
    doc_form="text_model",
)
TEXT = "标题\r\née\u0301\n  🧭  \n"
RAW = TEXT.encode()


def detail(raw=RAW, **overrides):
    f = dict(id=FILE, extension="txt", mime_type="text/plain", size=len(raw), name="Rules")
    return (
        dict(
            id=DOC,
            name="Rules",
            enabled=True,
            archived=False,
            doc_form="text_model",
            data_source_type="upload_file",
            indexing_status="completed",
            need_summary=False,
            dataset_process_rule_id=RULE,
            dataset_process_rule=dict(mode="automatic"),
            document_process_rule=dict(id=RULE, dataset_id=DS, mode="automatic"),
            data_source_info=dict(upload_file=f),
        )
        | overrides
    )


def archive(raw=RAW, name="Rules", multiple=False):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name, raw)
        if multiple:
            z.writestr("Second", b"x")
    return bytearray(b.getvalue())


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.patcher = patch("core.reader.KnowledgeClient")
        self.cls = self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.c = self.cls.return_value.__enter__.return_value
        self.c.get_dataset.return_value = DATA
        self.c.get_document.return_value = detail()
        self.c.download_document_zip.return_value = archive()

    def run_read(self, status, cfg=CFG, params=ARGS):
        r, t = read_document(cfg, params)
        self.assertEqual(status, r["status"], r)
        self.assertIsNone(r["write"])
        self.assertNotIn(KEY, json.dumps(r) + t)
        self.assertNotIn(TEXT, json.dumps(r, ensure_ascii=False))
        if status != "ok":
            self.assertEqual(t, "")
        self.assertTrue(
            all(c[0] in {"get_dataset", "get_document", "download_document_zip"} for c in self.c.method_calls)
        )
        return r, t

    def test_validate_no_export(self):
        validate_reader(CFG)
        self.c.get_document.assert_called_once_with(DS, DOC)
        self.c.download_document_zip.assert_not_called()
        with self.assertRaises(KnowledgeError):
            ProviderConfig.from_credentials(CFG)

    def test_F01_F02_F30_detail_only_retry(self):
        err = KnowledgeError("upstream_error")
        self.c.get_document.side_effect = [err, detail(), detail()]
        r, t = self.run_read("ok")
        self.assertEqual((r["attempts"], t), (2, TEXT))
        self.c.get_document.side_effect = [err, err]
        self.assertEqual(self.run_read("unavailable")[0]["attempts"], 2)
        self.c.reset_mock()
        b = b"new source"
        self.c.get_document.side_effect = [detail(), err, detail(b), detail(b)]
        self.c.download_document_zip.side_effect = [archive(), archive(b)]
        self.assertEqual(self.run_read("ok")[1], b.decode())
        self.assertEqual(
            [c[0] for c in self.c.method_calls],
            ["get_dataset", "get_document", "download_document_zip", "get_document"] * 2,
        )

    def test_F03_F04_F05_F06_F07_F08(self):
        other = detail()
        other["data_source_info"]["upload_file"]["id"] = RULE
        for after, status in [
            (other, "unstable"),
            (detail(name="new"), "unstable"),
            (detail(enabled=False), "rejected"),
            (detail(indexing_status="error"), "rejected"),
            (detail(indexing_status="other"), "rejected"),
            (detail(), "ok"),
            (detail(archived=True), "rejected"),
        ]:
            with self.subTest(status=status):
                self.c.get_document.side_effect = [detail(indexing_status="waiting"), after]
                r, t = self.run_read(status, params=dict(ARGS, readiness="indexed"))
                self.assertEqual(r["attempts"], 1)
                if status == "ok":
                    self.assertEqual(t, TEXT)

    def test_F09_F10_F11_F12_F13_F14_F15_F16_F28(self):
        corrupt = archive()
        corrupt[corrupt.index(RAW)] ^= 1
        for bad in [corrupt, archive(multiple=True), archive(name="../x"), bytearray(1114113)]:
            self.c.download_document_zip.return_value = bad
            self.run_read("rejected")
        for b in [b"mismatch", b"\xff", b"a\x00b", b"\n  ", b"", b"a" * (LIMIT + 1), KEY.encode()]:
            self.c.get_document.return_value = detail(RAW if b == b"mismatch" else b)
            self.c.download_document_zip.return_value = archive(b)
            self.run_read("rejected")
        b = "中".encode() * 3000
        self.c.get_document.return_value = detail(b"x" * 3000)
        self.c.download_document_zip.return_value = archive(b)
        self.run_read("rejected")

    def test_F17_F18_F19_F29(self):
        for code in ["redirect_blocked", "forbidden", "unauthorized", "connect_failed", "upstream_error"]:
            self.c.download_document_zip.side_effect = KnowledgeError(code)
            self.assertEqual(self.run_read("unavailable")[0]["attempts"], 1)
        self.c.download_document_zip.side_effect = RuntimeError(KEY + "?signed=synthetic")
        self.assertNotIn("signed", str(self.run_read("unavailable")))

    def test_F20_F26_F27_F38_F40(self):
        for edit in [
            dict(profile="knowledge"),
            dict(profile=None),
            dict(reader_document_id="*"),
            dict(api_key="x"),
            dict(api_base_url="http://example.invalid"),
            dict(allow_insecure_http="yes"),
            dict(allowed_dataset_ids=DS + "," + FILE),
            dict(reader_document_id=DOC + "," + RULE),
            dict(source_secret="x"),
            dict(files_origin="https://example.invalid"),
            dict(reader_api_key=""),
        ]:
            self.run_read("rejected", cfg=CFG | edit)
        for edit in [
            dict(dataset_id=DOC),
            dict(document_id=FILE),
            dict(api_key="x"),
            dict(expected_hash="broken"),
            dict(readiness="any"),
        ]:
            self.run_read("rejected", params=ARGS | edit)
        self.cls.assert_not_called()
        with patch("core.client.httpx.HTTPTransport") as transport, patch("core.client.httpx.Client"):
            from core.client import KnowledgeClient

            KnowledgeClient(ProviderConfig("https://example.invalid", KEY, (DS,), 1))
            transport.assert_called_once_with(retries=0, verify=True, trust_env=False)
        legacy = CFG | dict(api_key="legacy-key")
        del legacy["profile"]
        with self.assertRaises(KnowledgeError):
            ProviderConfig.from_credentials(legacy)

    def test_F21_F22_F23_F24_F25(self):
        for edit in [
            dict(doc_form="hierarchical_model"),
            dict(doc_form="qa_model"),
            dict(runtime_mode="rag_pipeline"),
            dict(provider="external"),
            dict(summary_index_setting=dict(enable=True)),
            dict(runtime_mode="unknown"),
        ]:
            self.c.get_dataset.return_value = DATA | edit
            self.run_read("rejected")
        self.c.download_document_zip.assert_not_called()

    def test_pair_and_hash(self):
        r, t = self.run_read("ok")
        self.assertEqual(t, TEXT)
        self.assertEqual(r["source"]["bytes"], len(RAW))
        self.run_read("hash_mismatch", params=ARGS | dict(expected_hash="0" * 64))
        self.run_read("ok", params=ARGS | dict(expected_hash=r["source"]["raw_hash"]))
        self.c.get_document.return_value = detail(indexing_status="waiting")
        self.run_read("index_pending", params=ARGS | dict(readiness="indexed"))
        self.assertFalse(self.run_read("ok")[0]["index"]["ready"])

    def test_F31_F32_F33_F34_F35_F36_F37_F39_template(self):
        g = yaml.safe_load(Path("examples/prompt/paper-crane.yml").read_text())["workflow"]["graph"]
        funcs = []
        for x in g["nodes"]:
            d = x["data"]
            if d["type"] == "code":
                ns = {}
                exec(d["code"].replace("window = 0", "window = 16384"), ns)
                funcs.append(ns["main"])
            if d["type"] == "end":
                self.assertEqual([i["variable"] for i in d["outputs"]], ["answer"])
        check, gate, output = funcs
        for ticket in ["x" * 129, " ", ["anything"], "中" * 43, None]:
            self.assertEqual(check(ticket)["valid"], "no")
        self.assertEqual(check("x" * 128)["valid"], "yes")
        for raw in ["", TEXT]:
            self.assertEqual(gate("ok", dict(status="ok"), raw, "x")["valid"], "no")
        for x in ["WAIT explanation", "BLUE74\n", "GOLD63", None, ""]:
            self.assertEqual(output(x)["route"], "MANUAL_REVIEW")
        self.assertEqual(output("BLUE74")["route"], "BLUE74")

    def test_sdk_no_cross_profile_access(self):
        with patch.dict(os.environ, {"INSTALL_METHOD": "local"}):
            from main import plugin
        for name in ("enrich_knowledge", "write_text", "check_duplicate", "get_indexing_status"):
            c = plugin.registration.get_tool_cls("knowledge-enrichment", name)
            for output in (
                ["internal", "export_data", "export_document"] if name == "enrich_knowledge" else ["internal"]
            ):
                args = dict(output=output, content="data", dataset_id=DS, name="A", text="test", batch="B")
                with patch("core.client.httpx.Client") as http:
                    payloads = list(c.from_credentials(CFG).invoke(args))
                    self.assertGreater(len(payloads), 0)
                    http.assert_not_called()
                    self.assertNotIn(KEY, str(payloads))
