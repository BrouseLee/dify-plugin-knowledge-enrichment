import unittest

from core.config import ProviderConfig, normalize_url
from core.errors import KnowledgeError

DATASET = "eb9e94d2-3333-4d55-a604-1864ef7e16aa"
OTHER_DATASET = "3d3ad38d-9d34-40c4-8157-3d316a707dbf"
SECRET = "dataset-local-p1-secret"


def credentials(url, **overrides):
    config = {"api_base_url": url, "api_key": SECRET, "allowed_dataset_ids": DATASET, "request_timeout": "1"}
    if url.startswith("http:"):
        config["allow_insecure_http"] = "yes"
    return config | overrides


class ConfigTests(unittest.TestCase):
    def test_single_library_and_default_timeout(self):
        config = ProviderConfig.from_credentials(credentials("https://dify.test", request_timeout=""))
        self.assertEqual(config.allowed_dataset_ids, (DATASET,))
        self.assertEqual(config.timeout, 8)
        self.assertNotIn(SECRET, repr(config))

    def test_normalizes_and_deduplicates_allowlist(self):
        config = ProviderConfig.from_credentials(
            credentials("https://dify.test", allowed_dataset_ids=f"{DATASET.upper()}, {OTHER_DATASET}\n{DATASET}")
        )
        self.assertEqual(config.allowed_dataset_ids, (DATASET, OTHER_DATASET))
        self.assertEqual(config.require_dataset(OTHER_DATASET.replace("-", "")), OTHER_DATASET)

    def test_rejects_invalid_allowlist_and_targets(self):
        base = credentials("https://dify.test")
        for value in ("", " ", f"{DATASET},broken", ["not-a-field"]):
            with self.subTest(value=value):
                with self.assertRaisesRegex(KnowledgeError, "UUID"):
                    ProviderConfig.from_credentials(base | {"allowed_dataset_ids": value})
        config = ProviderConfig.from_credentials(base)
        for value, code in (("bad", "invalid_dataset_id"), (OTHER_DATASET, "dataset_not_allowed")):
            with self.subTest(value=value):
                with self.assertRaises(KnowledgeError) as thrown:
                    config.require_dataset(value)
                self.assertEqual(thrown.exception.code, code)

    def test_api_root_normalization(self):
        for source, expected in (
            ("https://dify.test/", "https://dify.test/v1"),
            ("https://dify.test/v1/", "https://dify.test/v1"),
            ("https://dify.test:8443/dify/v1", "https://dify.test:8443/dify/v1"),
            ("https://dify.test/dify", "https://dify.test/dify/v1"),
            ("https://[::1]:8443", "https://[::1]:8443/v1"),
        ):
            with self.subTest(source=source):
                self.assertEqual(normalize_url(source), expected)

    def test_rejects_untrusted_url_components(self):
        for value in (
            "dify.test",
            "https://user:pass@dify.test",
            "https://dify.test?x",
            "https://dify.test/v1#",
            "https://dify.test/a/../b",
            "https://dify.test/v%31",
            "https://dify.test\\evil",
            "https://dify.test:70000",
            "https:///v1",
        ):
            with self.subTest(value=value):
                with self.assertRaises(KnowledgeError):
                    normalize_url(value)

    def test_http_requires_provider_opt_in(self):
        with self.assertRaises(KnowledgeError) as thrown:
            normalize_url("http://localhost:8080")
        self.assertEqual(thrown.exception.code, "http_disabled")
        self.assertEqual(normalize_url("http://localhost:8080", allow_http=True), "http://localhost:8080/v1")

    def test_key_and_timeout_are_validated(self):
        for key in ("", "a b", f"{SECRET}\r\nX-Fake: injected"):
            with self.subTest(key=key):
                with self.assertRaises(KnowledgeError) as thrown:
                    ProviderConfig.from_credentials(credentials("https://dify.test", api_key=key))
                self.assertEqual(thrown.exception.code, "invalid_key")
                self.assertNotIn(SECRET, str(thrown.exception))
        for value in (0, 11, 1.5, True, "8e0"):
            with self.subTest(value=value):
                with self.assertRaises(KnowledgeError) as thrown:
                    ProviderConfig.from_credentials(credentials("https://dify.test", request_timeout=value))
                self.assertEqual(thrown.exception.code, "invalid_timeout")
        self.assertEqual(
            ProviderConfig.from_credentials(credentials("https://dify.test", request_timeout="10")).timeout, 10
        )
