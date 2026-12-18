"""Production query, verification and unattended-write gates."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

from core.adapters import source_marker
from core.enrichment import run
from core.mixed import METHODS, plan, rank
from tests.http_fixture import LocalAPI, Reply
from tests.test_api import BASE, CREATE, DOCUMENTS, acknowledgment, dataset, page
from tests.test_config import DATASET, OTHER_DATASET, credentials
from tests.test_duplicate import DOWNLOAD, archive, candidate

KEY = "x" * 32


class Routes:
    def __init__(self):
        self.rows = [candidate(i + 1, name="Document " + str(i)) for i in range(13)]
        self.quality = "high_quality"
        self.search = Reply(body=dict(records=[]))
        self.zip = Reply(body=archive(b"Different original."), headers={"Content-Type": "application/zip"})
        self.omit = False
        self.drift = False
        self.changed = False
        self.total = 13
        self.available = True

    def __call__(self, q):
        if q.path == BASE:
            return dataset(
                indexing_technique=self.quality,
                embedding_available=self.available,
                embedding_model="demo",
                embedding_model_provider="lab",
                document_count=self.total,
            )
        if q.path == DOCUMENTS:
            k = q.query.get("keyword", [""])[0]
            rows = [x for x in self.rows if k in x["name"] and not (k and self.omit)]
            return page(rows[:12], limit=12, total=len(rows), more=len(rows) > 12)
        if q.path == BASE + "/retrieve":
            return self.search
        if q.path == DOWNLOAD:
            self.changed = True
            return self.zip
        if q.path == CREATE:
            return Reply(body=acknowledgment(q.body["name"]))
        row = next(x for x in self.rows if q.path == DOCUMENTS + "/" + x["id"])
        return Reply(
            body=row
            | dict(
                data_source_info=row["data_source_detail_dict"],
                name="Renamed" if self.drift and self.changed else row["name"],
            )
        )


class MixedTests(unittest.TestCase):
    def exercise(self, route, policy="best_effort", **kwargs):
        with LocalAPI(route) as api:
            out = run(credentials(api.url) | dict(source_secret=KEY), dict(content="x", policy=policy, **kwargs))[0]
            posts = sum(q.path == CREATE for q in api.requests)
            self.assertEqual(int(bool(out["knowledge_written"])), posts)
            self.assertLessEqual(out["usage"]["check_requests"], 24)
            return out, api.requests

    def test_end_to_end_budget(self):
        r, requests = self.exercise(Routes(), source_id="s")
        self.assertTrue(r["knowledge_written"])
        self.assertEqual(r["usage"]["check_requests"], 24)
        self.assertEqual(sum(q.path == DOWNLOAD for q in requests), 6)
        self.assertEqual(
            [q.body["retrieval_model"]["search_method"] for q in requests if q.path.endswith("/retrieve")],
            list(METHODS),
        )

    def test_nonwriting_policies(self):
        for p, status in [
            ("strict", "review_required"),
            ("preview_only", "candidate_no_match"),
            ("candidate_based", "rejected"),
        ]:
            r, _ = self.exercise(Routes(), p)
            self.assertFalse(r["knowledge_written"])
            self.assertEqual(r["status"], status)

    def test_bad_native_evidence(self):
        for bad in [
            Reply(403),
            Reply(502),
            Reply(body={}),
            Reply(body={"records": None}),
            Reply(body={"records": [{"segment": {}}]}),
            Reply(body=dict(records=[dict(segment=dict(document_id=DATASET, dataset_id=OTHER_DATASET, content="xx"))])),
            Reply(body=dict(records=[], error="unavailable")),
        ]:
            api = Routes()
            api.search = bad
            self.assertEqual(self.exercise(api)[0]["status"], "insufficient_evidence")

    def test_unavailable_backends(self):
        for key, value in [
            ("quality", "economy"),
            ("available", False),
            ("zip", Reply(403)),
            ("drift", True),
            ("total", 14),
        ]:
            api = Routes()
            setattr(api, key, value)
            r, _ = self.exercise(api)
            self.assertFalse(r["knowledge_written"])
            self.assertTrue(r["errors"])

    def test_hidden_locator_or_overflow(self):
        for token in ["h" + sha256(b"x").hexdigest()[:24], source_marker(dict(source_secret=KEY), DATASET, "s")]:
            api = Routes()
            api.rows[-2]["name"] = token
            api.omit = True
            self.assertIn("drift", self.exercise(api, source_id="s")[0]["errors"])
            api.omit = False
            for row in api.rows[:7]:
                row["name"] = token
            self.assertIn("budget", self.exercise(api, source_id="s")[0]["errors"])

    def test_revision_reserved(self):
        api = Routes()
        api.rows[-1]["name"] = source_marker(dict(source_secret=KEY), DATASET, "s")
        r, _ = self.exercise(api, source_id="s")
        self.assertEqual(r["status"], "review_required")
        self.assertTrue(r["evidence"]["revision"])

    def test_long_regions(self):
        text = "a" * 499980 + "precise middle keyword" + "a" * 499980 + "tail marker 1672"
        p = plan(text)
        self.assertIn("middle", p.queries[1])
        self.assertIn("1672", p.queries[2])
        for s in ["好", " " * 30000 + "hello", "A" + " " * 80000 + "B", "go", "重启 server", "a" * 1048576]:
            q = plan(s).queries
            self.assertEqual(len(q), 3)
            self.assertTrue(all(0 < len(i) <= 200 for i in q))

    def test_overlap_priorities(self):
        result, _ = rank(["a"], ["b"], ["c"], [["x", "y"], ["x"]], ["z", "b"], {"y": 9, "x": 1})
        self.assertEqual(result, ["a", "b", "c", "y", "x", "z"])

    def test_concurrent_query_isolation(self):
        texts = ["每日值班 " * 50 + " key " + str(i) for i in range(20)]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(plan, texts)), [plan(t) for t in texts])

    def test_no_implicit_data_or_retired_export(self):
        for kw in [dict(format="json"), dict(policy="candidate_based")]:
            r, data, blob = run(dict(profile="export_only"), dict(content="x", output="export_document", **kw))
            self.assertEqual(r["status"], "rejected")
            self.assertFalse(data or blob)
