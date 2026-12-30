import json
import os
import unittest
from importlib.metadata import version
from unittest.mock import patch

from tests.http_fixture import LocalAPI, Reply
from tests.test_api import BASE, BATCH, CREATE, DOCUMENT, DOCUMENTS, STATUS, TEXT, acknowledgment, dataset, page, row
from tests.test_config import DATASET, OTHER_DATASET, SECRET, credentials

PROVIDER = "knowledge-enrichment"
WRITE_KEYS = {
    "status",
    "operation_id",
    "dataset_id",
    "name",
    "stored_name",
    "document_id",
    "batch",
    "indexing_status",
    "message",
    "error_code",
    "reconciled",
}
INDEX_KEYS = {
    "status",
    "dataset_id",
    "batch",
    "document_id",
    "indexing_status",
    "completed_segments",
    "total_segments",
    "documents",
    "message",
    "error_code",
}


class SDKTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {"INSTALL_METHOD": "local"}):
            from main import plugin

        cls.registration = plugin.registration
        cls.provider_config = cls.registration.tools_configuration[0]

    def invoke(self, name, config, arguments):
        tool_class = self.registration.get_tool_cls(PROVIDER, name)
        self.assertIsNotNone(tool_class)
        messages = list(tool_class.from_credentials(config).invoke(arguments))
        payloads = [json.loads(message.model_dump_json()) for message in messages]
        self.assertTrue(all(payload["type"] == "variable" for payload in payloads))
        output = {payload["message"]["variable_name"]: payload["message"]["variable_value"] for payload in payloads}
        declaration = next(tool for tool in self.provider_config.tools if tool.identity.name == name)
        schema = declaration.output_schema["properties"]
        self.assertEqual(len(messages), len(schema))
        self.assertEqual(output.keys(), schema.keys())
        for key, value in output.items():
            self.assertIsInstance(
                value, {"string": str, "object": dict, "array": list, "number": int}[schema[key]["type"]]
            )
        self.assertNotIn(SECRET, json.dumps(output))
        self.assertNotIn(TEXT, json.dumps(output, ensure_ascii=False))
        return output

    def test_bilingual_registration_and_credential_schema(self):
        self.assertEqual(version("dify-plugin"), "0.9.1")
        self.assertEqual(self.registration.configuration.version, "0.4.0")
        self.assertEqual(self.provider_config.identity.name, PROVIDER)
        self.assertEqual(
            {item.identity.name for item in self.provider_config.tools},
            {"write_text", "get_indexing_status", "check_duplicate", "enrich_knowledge", "read_document"},
        )
        self.assertIsNone(self.registration.get_tool_cls(PROVIDER, PROVIDER))
        for text in (self.provider_config.identity.label, self.provider_config.identity.description):
            self.assertTrue(text.en_us and text.zh_hans)

        provider_fields = {field.name: field for field in self.provider_config.credentials_schema}
        self.assertEqual(provider_fields["api_key"].type.value, "secret-input")
        self.assertTrue(
            all(not provider_fields[name].required for name in ("api_key", "api_base_url", "allowed_dataset_ids"))
        )
        for field in provider_fields.values():
            self.assertTrue(field.label.en_us and field.label.zh_hans and field.help.en_us and field.help.zh_hans)

        for tool in self.provider_config.tools:
            self.assertTrue(tool.identity.label.en_us and tool.identity.label.zh_hans)
            self.assertTrue(tool.description.human.en_us and tool.description.human.zh_hans)
            self.assertTrue(provider_fields.keys().isdisjoint(parameter.name for parameter in tool.parameters))
            for parameter in tool.parameters:
                self.assertTrue(parameter.label.en_us and parameter.label.zh_hans)
                self.assertTrue(parameter.human_description.en_us and parameter.human_description.zh_hans)

    def test_sdk_provider_verifies_each_allowed_dataset_without_listing(self):
        provider_class = self.registration.get_tool_provider_cls(PROVIDER)
        with LocalAPI(lambda request: dataset(id=request.path.rsplit("/", 1)[-1])) as api:
            config = credentials(api.url, allowed_dataset_ids=f"{DATASET}\n{OTHER_DATASET}, {DATASET.upper()}")
            self.assertIsNone(provider_class().validate_credentials(config))
        self.assertEqual(
            [(r.method, r.path) for r in api.requests], [("GET", BASE), ("GET", f"/v1/datasets/{OTHER_DATASET}")]
        )
        self.assertTrue(all(request.authorization == f"Bearer {SECRET}" for request in api.requests))

    def test_sdk_provider_rejects_failed_key_scope_without_leaking_response(self):
        from dify_plugin.errors.tool import ToolProviderCredentialValidationError

        provider_class = self.registration.get_tool_provider_cls(PROVIDER)

        def route(request):
            if request.path == BASE:
                return dataset()
            return Reply(403, {"message": SECRET + TEXT})

        with LocalAPI(route) as api:
            config = credentials(api.url, allowed_dataset_ids=f"{DATASET}, {OTHER_DATASET}")
            with self.assertRaises(ToolProviderCredentialValidationError) as thrown:
                provider_class().validate_credentials(config)
        self.assertIn(OTHER_DATASET, str(thrown.exception))
        self.assertNotIn(SECRET, str(thrown.exception))
        self.assertNotIn(TEXT, str(thrown.exception))
        self.assertEqual([r.method for r in api.requests], ["GET", "GET"])

    def test_sdk_write_and_index_query_serialize_all_outputs(self):
        def route(request):
            if request.path == BASE:
                return dataset()
            if request.path == CREATE:
                return Reply(body=acknowledgment(request.body["name"]))
            self.assertEqual(request.path, STATUS)
            return Reply(body={"data": [row(status="completed")]})

        with LocalAPI(route) as api:
            config = credentials(api.url)
            write = self.invoke(
                "write_text",
                config,
                {
                    "dataset_id": DATASET,
                    "text": TEXT,
                    "name": "工作流",
                    "api_base_url": "http://127.0.0.1:1/",
                    "api_key": "untrusted",
                    "allowed_dataset_ids": OTHER_DATASET,
                },
            )
            index = self.invoke(
                "get_indexing_status",
                config,
                {"dataset_id": DATASET, "batch": write["batch"], "document_id": write["document_id"]},
            )
        self.assertEqual(write["result"].keys(), WRITE_KEYS)
        self.assertEqual(index["result"].keys(), INDEX_KEYS)
        self.assertEqual((write["status"], write["batch"], write["document_id"]), ("created", BATCH, DOCUMENT))
        self.assertEqual((index["status"], index["indexing_status"]), ("ok", "completed"))
        self.assertEqual((index["result"]["completed_segments"], index["result"]["total_segments"]), (1, 2))
        self.assertEqual([(r.method, r.path) for r in api.requests], [("GET", BASE), ("POST", CREATE), ("GET", STATUS)])
        self.assertTrue(all(request.authorization == f"Bearer {SECRET}" for request in api.requests))

    def test_sdk_unknown_and_invalid_unicode_have_stable_empty_values(self):
        def route(request):
            if request.path == BASE:
                return dataset()
            if request.path == CREATE:
                return Reply(503, {"message": SECRET + TEXT})
            self.assertEqual(request.path, DOCUMENTS)
            return page([])

        with LocalAPI(route) as api:
            config = credentials(api.url)
            unknown = self.invoke("write_text", config, {"dataset_id": DATASET, "text": TEXT, "name": "title"})
            rejected = self.invoke(
                "write_text", config, {"dataset_id": DATASET, "text": TEXT, "name": "bad" + chr(0xD800)}
            )
        self.assertEqual([r.method for r in api.requests], ["GET", "POST", "GET"])
        self.assertEqual((unknown["status"], rejected["status"]), ("unknown", "rejected"))
        self.assertEqual(rejected["result"]["error_code"], "invalid_name")
        for output in (unknown, rejected):
            self.assertEqual(output["result"].keys(), WRITE_KEYS)
            for key in ("document_id", "batch", "indexing_status"):
                self.assertEqual(output[key], "")
                self.assertIsNone(output["result"][key])

    def test_duplicate_emits_sdk_schema_and_only_reads(self):
        from tests.test_duplicate import DOWNLOAD, OriginalAPI, candidate

        row = candidate(1)
        with LocalAPI(OriginalAPI([row], {row["id"]: TEXT.encode()})) as api:
            data = self.invoke("check_duplicate", credentials(api.url), {"dataset_id": DATASET, "text": TEXT})
        self.assertEqual(data["status"], "duplicate")
        self.assertEqual(data["matched_document_ids"], [row["id"]])
        self.assertEqual(data["result"]["matches"][0]["verified_fingerprint"], data["fingerprint"])
        self.assertEqual(data["coverage"]["requests_attempted"], 4)
        self.assertEqual(
            [(r.method, r.path) for r in api.requests],
            [
                ("GET", BASE),
                ("GET", DOCUMENTS),
                ("POST", DOWNLOAD),
                ("GET", DOCUMENTS),
            ],
        )

    def test_unified_policy_options_and_retired_dsl(self):
        declaration = next(t for t in self.provider_config.tools if t.identity.name == "enrich_knowledge")
        policy = next(p for p in declaration.parameters if p.name == "policy")
        self.assertEqual(policy.default, "strict")
        self.assertEqual([o.value for o in policy.options], ["strict", "best_effort", "preview_only"])
        with LocalAPI(lambda q: Reply(status=500)) as api:
            out = self.invoke("enrich_knowledge", credentials(api.url), dict(content="test", policy="candidate_based"))
            self.assertEqual(out["status"], "rejected")
            self.assertFalse(api.requests)

    def test_export_only_provider_and_sdk_blobs(self):
        from dify_plugin.errors.tool import ToolProviderCredentialValidationError

        from tests.test_counterexamples import VALIDATOR

        provider = self.registration.get_tool_provider_cls(PROVIDER)()
        cfg = {"profile": "export_only"}
        with patch("core.client.KnowledgeClient.__init__", side_effect=AssertionError):
            provider.validate_credentials(cfg)
            with self.assertRaises(ToolProviderCredentialValidationError):
                provider.validate_credentials(cfg | {"api_key": SECRET})
            for fmt, mime in [("txt", "text/plain"), ("md", "text/markdown"), ("json", "application/json")]:
                tool = self.registration.get_tool_cls(PROVIDER, "enrich_knowledge").from_credentials(cfg)
                msgs = list(
                    tool.invoke(
                        dict(output="export_data" if fmt == "json" else "export_document", format=fmt, content="demo")
                    )
                )
                blob = msgs[-1]
                self.assertEqual(blob.type.value, "blob")
                self.assertEqual(blob.meta["filename"], "supplement." + fmt)
                self.assertEqual(blob.meta["mime_type"], mime)
                out = {m.message.variable_name: m.message.variable_value for m in msgs[:-1]}
                VALIDATOR.validate(out["result"])
                self.assertFalse(out["result"]["usage"]["requests"])
                if fmt == "json":
                    self.assertEqual(json.loads(blob.message.blob), out["data"])
                else:
                    self.assertEqual(blob.message.blob, b"demo")
