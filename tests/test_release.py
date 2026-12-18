from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

import yaml

from scripts.check_package import EXPECTED, verify


class ReleaseTests(TestCase):
    def test_examples_route_safely_and_have_distinct_outputs(self):
        samples = list(Path("examples").glob("*.yml"))
        self.assertEqual(len(samples), 3)
        for path in samples:
            with self.subTest(path=path):
                doc = yaml.safe_load(path.read_text())
                graph = doc["workflow"]["graph"]
                nodes = {n["id"]: n["data"] for n in graph["nodes"]}
                self.assertEqual(len(nodes), len(graph["nodes"]))
                ids = {n.get("tool_name"): k for k, n in nodes.items() if n["type"] == "tool"}
                out = []
                for n in nodes.values():
                    if n["type"] == "tool":
                        self.assertFalse(n.get("credential_id"))
                        self.assertFalse(n.get("retry_config", {}).get("retry_enabled"))
                        self.assertNotIn("api_key", n["tool_parameters"])
                    if n["type"] == "end":
                        out.extend(f["variable"] for f in n["outputs"])
                    if n["type"] == "knowledge-retrieval":
                        self.assertEqual(n["dataset_ids"], [])
                self.assertEqual(len(out), len(set(out)))
                for edge in graph["edges"]:
                    self.assertIn(edge["source"], nodes)
                    self.assertIn(edge["target"], nodes)

                def predecessor(tool):
                    (edge,) = [e for e in graph["edges"] if e["target"] == ids[tool]]
                    self.assertEqual(edge["sourceHandle"], "true")
                    cond = nodes[edge["source"]]["cases"][0]
                    self.assertEqual(cond["logical_operator"], "and")
                    return [(i["variable_selector"], i["comparison_operator"], i["value"]) for i in cond["conditions"]]

                self.assertEqual(
                    predecessor("get_indexing_status"),
                    [([ids["write_text"], "status"], "is", "created"), ([ids["write_text"], "batch"], "not empty", "")],
                )
                if "check_duplicate" in ids:
                    self.assertEqual(
                        predecessor("write_text"), [([ids["check_duplicate"], "status"], "is", "not_found")]
                    )

    def test_actions_triggers_and_runtime_pins(self):
        config = yaml.load(Path(".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(set(config["on"]), {"pull_request", "push", "workflow_dispatch"})
        self.assertEqual(config["permissions"], {"contents": "read"})
        lock = {x.split(" ")[0] for x in Path("ci/runtime.lock").read_text().splitlines()}
        self.assertTrue(set(Path("requirements.txt").read_text().splitlines()) <= lock)

    def test_package_guard_rejects_extra_files_and_drift(self):
        with TemporaryDirectory() as tmp:
            for extra, drift in [(True, False), (False, True)]:
                fn = Path(tmp) / "probe.zip"
                with ZipFile(fn, "w") as z:
                    for name in EXPECTED:
                        z.writestr(name, b"changed" if drift and name == "main.py" else Path(name).read_bytes())
                    if extra:
                        z.writestr(".env", "unexpected")
                with self.assertRaises(ValueError):
                    verify(fn)

    def test_unified_workflows_have_safe_bindings(self):
        folder = Path("examples/unified")
        self.assertEqual({p.stem for p in folder.glob("*.yml")}, {"minimal", "best-effort", "external-file"})
        for path in folder.glob("*.yml"):
            graph = yaml.safe_load(path.read_text(encoding="utf-8"))["workflow"]["graph"]
            nodes = {n["id"]: n["data"] for n in graph["nodes"]}
            self.assertEqual(len(nodes), len(graph["nodes"]))
            for edge in graph["edges"]:
                self.assertIn(edge["source"], nodes)
                self.assertIn(edge["target"], nodes)
            ((tool_id, tool),) = [(i, n) for i, n in nodes.items() if n["type"] == "tool"]
            self.assertEqual(tool["tool_name"], "enrich_knowledge")
            self.assertFalse(tool.get("credential_id"))
            self.assertIs(tool["retry_config"]["retry_enabled"], False)
            self.assertTrue({"api_key", "source_secret", "allowed_dataset_ids"}.isdisjoint(tool["tool_parameters"]))
            cfg = tool["tool_configurations"]
            external = path.stem == "external-file"
            self.assertEqual(
                cfg["policy"], dict(type="constant", value="best_effort" if path.stem == "best-effort" else "strict")
            )
            self.assertEqual(cfg["output"]["value"], "export_document" if external else "internal")
            if external:
                rid, field = tool["tool_parameters"]["evidence"]["value"]
                self.assertEqual(
                    (nodes[rid]["type"], field, nodes[rid]["dataset_ids"]), ("knowledge-retrieval", "result", [])
                )
                self.assertTrue(any(n.get("variable_selector") == [tool_id, "files"] for n in nodes.values()))
            (end,) = [n for n in nodes.values() if n["type"] == "end"]
            outputs = [o["variable"] for o in end["outputs"]]
            self.assertEqual(len(outputs), len(set(outputs)))
            self.assertTrue({"status", "result", "files", "data"} <= set(outputs))
