"""Reject unexpected content, duplicates and source drift in CLI artifacts."""

import re
import sys
import zipfile
from pathlib import Path

import yaml

EXPECTED = set(
    """
LICENSE NOTICE PRIVACY.md README.md readme/README_zh_Hans.md THIRD_PARTY_NOTICES.md
_assets/icon-dark.svg _assets/icon.svg licenses/dify-plugin-daemon-Apache-2.0.txt
core/archive.py core/client.py core/config.py core/duplicate.py core/errors.py core/fingerprint.py core/service.py
main.py manifest.yaml requirements.txt
provider/knowledge-enrichment.py provider/knowledge-enrichment.yaml
tools/check_duplicate.py tools/check_duplicate.yaml tools/get_indexing_status.py tools/get_indexing_status.yaml
tools/write_text.py tools/write_text.yaml
core/mixed.py core/adaptive.py core/enrichment.py core/adapters.py tools/enrich_knowledge.py tools/enrich_knowledge.yaml
core/reader.py core/formats.py tools/read_document.py tools/read_document.yaml
""".split()
)


def verify(path, signed=False):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or set(names) != EXPECTED | ({".verification.dify.json"} if signed else set()):
            raise ValueError("Package file list is not approved")
        for entry in z.infolist():
            if entry.file_size > 512 * 1024 or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(entry.filename)
            data = z.read(entry)
            if entry.filename in EXPECTED and data != Path(entry.filename).read_bytes():
                raise ValueError("Source drift " + entry.filename)
            if re.search(
                rb"-----BEGIN [A-Z ]*PRIVATE KEY|(?:dataset|sk|app)-[a-zA-Z0-9]{20,}|/ro[o]t/|/ho[m]e/|127\.0\.0\.1",
                data,
            ):
                raise ValueError("Sensitive pattern " + entry.filename)
        m = yaml.safe_load(z.read("manifest.yaml"))
        if (
            m["version"] != "0.4.0"
            or m["author"] != "brouselee"
            or m["meta"]["arch"] != ["amd64"]
            or m["meta"]["minimum_dify_version"] != "1.15.0"
            or m["resource"]["permission"]
            or m["plugins"] != {"tools": ["provider/knowledge-enrichment.yaml"]}
        ):
            raise ValueError("Review product scope")
        print("Verified", len(names), "entries")


if __name__ == "__main__":
    verify(sys.argv[1], "--signed" in sys.argv)
