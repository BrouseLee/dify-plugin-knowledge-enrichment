# Knowledge Enrichment 0.3.0

A Workflow calls `enrich_knowledge` once. The plugin holds per-call state in memory. It uses the configured Dify APIs and the dataset's existing retrieval models. It adds no database, model service, lock or background process. Dify workers handle asynchronous indexing.

| Responsibility | Modules | Boundary |
| --- | --- | --- |
| Input | tools/enrich_knowledge.py, core/adapters.py | SDK File or UTF-8 text, trusted origin and profile validation |
| Processing | core/adapters.py, core/fingerprint.py | Raw content digest, title and optional keyed source marker |
| Retrieval and verification | core/adaptive.py, core/mixed.py, core/duplicate.py, core/archive.py | Two listings for small libraries or ranked native candidates for large ones, followed by original TXT verification |
| Policy | core/enrichment.py | Independent write gates for strict, best_effort and preview_only |
| Output | core/service.py, core/client.py, core/adapters.py, tools/enrich_knowledge.py | One creation attempt, read-only reconciliation and polling, or a file and structured data |

Provider settings are checked in core/config.py and again on use. The attachment adapter depends on the SDK's File class. Stored names, hashes, source markers and search scores can locate candidates. Equality requires checking the original. File identity, name, size, enablement and archive state must stay consistent across the download. The latest index state controls availability. A worker can advance indexing and change the update time during verification.

`write_text` remains a direct append. `get_indexing_status` reads a batch. `check_duplicate` preserves the legacy bounded check and normalized default. The main tool uses the same services directly. See the [contract](contract.md) and [result schema](result.schema.json) for limits and outcomes.
