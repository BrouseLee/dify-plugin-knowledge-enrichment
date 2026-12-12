"""Read-only source smoke test against a disposable Classic dataset. Use synthetic documents only."""

import argparse
import getpass
import json
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.client import KnowledgeClient
from core.config import ProviderConfig
from core.duplicate import check_duplicate


class Meter(KnowledgeClient):
    total = 0
    zip_bytes = 0

    def _read(self, method, path, **options):
        if method != "GET" and not (method == "POST" and path.endswith("/documents/download-zip")):
            raise RuntimeError("Only read operations permitted")
        body = super()._read(method, path, **options)
        self.total += len(body)
        if options.get("is_zip"):
            self.zip_bytes += len(body)
        return body


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("dataset")
    p.add_argument("--lab-http", action="store_true")
    args = p.parse_args()
    cfg = ProviderConfig.from_credentials(
        dict(
            api_base_url=args.url,
            api_key=getpass.getpass("Test Knowledge API key: "),
            allowed_dataset_ids=args.dataset,
            allow_insecure_http="yes" if args.lab_http else "no",
        )
    )
    runs = []
    for _ in range(7):
        with Meter(cfg) as client:
            tracemalloc.start()
            start = time.perf_counter()
            result = check_duplicate(client, args.dataset, "unseen candidate")
            elapsed = round((time.perf_counter() - start) * 1000, 1)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            cov = result.coverage
            runs.append(
                dict(
                    ms=elapsed,
                    status=result.status,
                    error=result.error_code,
                    total=cov.total_documents,
                    checked=result.checked_documents,
                    requests=cov.requests_attempted,
                    zip_bytes=client.zip_bytes,
                    body_bytes=client.total,
                    python_heap_peak=peak,
                )
            )
    times = [x["ms"] for x in runs]
    print(json.dumps(dict(runs=runs, p50=statistics.median(times), p95=max(times)), indent=2))
    if any(r["requests"] > 19 or r["checked"] > 12 or r["status"] == "rejected" for r in runs):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
