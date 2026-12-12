"""Verify Linux x86-64 runtime wheels against PyPI and its version-specific advisory feed."""

import hashlib
import json
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email.parser import BytesParser
from pathlib import Path
from urllib.request import urlopen


def verify(path):
    with zipfile.ZipFile(path) as wheel:
        meta = BytesParser().parsebytes(
            wheel.read(next(n for n in wheel.namelist() if n.endswith(".dist-info/METADATA")))
        )
    name, version = meta["Name"], meta["Version"]
    with urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as response:
        data = json.load(response)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if not any(
        f["digests"]["sha256"] == digest and f["filename"] == path.name and not f["yanked"] for f in data["urls"]
    ):
        raise ValueError(path.name)
    return {
        "package": name,
        "version": version,
        "sha256": digest,
        "advisories": [v["id"] for v in data["vulnerabilities"] if not v.get("withdrawn")],
    }


if __name__ == "__main__":
    paths = sorted(Path(sys.argv[1]).glob("*.whl"))
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(verify, paths))
    print(json.dumps(rows, indent=2))
    expected = {s.strip() for s in Path("ci/runtime.lock").read_text().splitlines() if s.strip()}
    if (
        {x["package"] + "==" + x["version"] + " --hash=sha256:" + x["sha256"] for x in rows} != expected
        or not rows
        or any(x["advisories"] for x in rows)
    ):
        sys.exit("Runtime set differs or advisories require review")
