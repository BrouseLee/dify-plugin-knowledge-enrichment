# Knowledge Enrichment for Dify

[Simplified Chinese](readme/README_zh_Hans.md) · [Privacy](PRIVACY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Write one Workflow document, check original text for exact duplicates and track asynchronous indexing. The plugin needs no LLM or separate store.

`brouselee/knowledge-enrichment:0.3.1` targets fresh installations and controlled replacement on single-node Linux amd64 Dify Community Edition **1.15.0 and 1.21.0**. The 1.15.0 floor does not imply coverage of intervening versions. Cloud, arm64 and clusters remain untested. [Source repository](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment).

For setup and support, contact [the maintainer](mailto:2468436218@qq.com) at 2468436218@qq.com. Report security issues [privately on GitHub](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/security/advisories/new). Never include API keys, signed links or private documents.

## Enrich Knowledge · v0.3.1

Use Start → enrich_knowledge → End. Ordinary mode accepts text, Markdown text or one native UTF-8 TXT file up to 1 MiB. Set files_origin to the trusted Dify file origin for signed TXT downloads. Disable node retries. Choose a named knowledge profile or save an export_only profile with the Knowledge fields empty. Only internal operations need steps 2 and 3 below. A single allowed dataset is selected automatically. Bind an explicit UUID for multiple targets.

Strict creates only after complete bounded verification. With more than 12 documents, strict sends misses for review. Explicit best_effort allows unattended creation after a successful bounded check in a high-quality Classic dataset. It retrieves up to three queries via hybrid, full-text and semantic search, then verifies up to six original ZIPs. Economy datasets above 12 return insufficient_evidence. High-quality datasets require available embeddings. Inactive, archived, renamed, historical or unmarked documents can be missed. No cross-run idempotency. Retrieval failures, unavailable selected originals, drift, budget exhaustion and known revisions block creation. The experimental candidate_based option is rejected, including from saved workflows. Preview only never creates. The unified result schema is 1.1 and includes evidence.methods after mixed retrieval. A candidate miss cannot establish global absence. Source tracking needs a stable random source_secret of at least 32 characters per tenant. Preserve it across credential changes. Changing names may break tracking. If write_unknown occurs, supply pending_operation_id for read-only lookup. Reruns can duplicate an earlier write. Concurrent operations are not serialized.

For exports use TXT, Markdown or JSON. Exporting never updates an external knowledge base. An empty retrieval result lacks independent success evidence, so gap_only currently returns review_required. Use review_draft for an explicitly unconfirmed file. JSON data and all exported files are limited to 1 MiB each after serialization.

Treat signed file URLs as temporary credentials. Anyone with a live link may download the file across workspaces. Limit distribution and lifetime.

Save the result before forwarding the Workflow. A normal wait expiry leaves an unfinished index at indexing_pending. A failed follow-up query gives partial_success. Both retain the creation receipt. If a prior operation lookup returns insufficient_evidence, keep its UUID and investigate without resending the write. Version 0.3.1 keeps the 0.3.0 tool interfaces and examples. See the [tool contract](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/blob/v0.3.0/docs/contract.md), [result schema](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/blob/v0.3.0/docs/result.schema.json) and [six examples](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/blob/v0.3.0/examples/README.md) in the source tree.

## Choosing a knowledge base

For predictable checks, use a dedicated Classic dataset of UTF-8 TXT originals. Markdown **text** is accepted. Files stored as `.md`, PDF or DOCX cannot be verified as TXT originals, even after Dify indexes their segments.

| Dataset or tool | What to expect |
| --- | --- |
| Up to 12 documents, either index type | `enrich_knowledge` requires complete coverage. One unsupported original can yield `insufficient_evidence` even if another TXT matches. This also applies to `best_effort` and `preview_only`. |
| More than 12, economy | The main tool returns `insufficient_evidence` without writing. |
| More than 12, high quality | An unsupported shortlisted original blocks creation. If all six selected originals are verified TXT and other checks pass, `best_effort` may create on a miss even when other files remain outside the shortlist. `strict` sends a miss for review. |
| `check_duplicate` | A verified match can yield `duplicate` with incomplete coverage. A miss with incomplete coverage yields `inconclusive`. |
| `write_text` | Creates directly and can add a duplicate. Never route an inconclusive check here automatically. |

Check `status` before acting on match IDs. Send `insufficient_evidence`, `inconclusive` and `review_required` to a reviewer. Inspect `result.errors` for the main tool and `coverage` for the legacy check. Do not retry a write to fill a gap in the evidence.

## Install

1. Keep signature verification enabled. An unsigned GitHub package will be rejected by a host that requires signatures. A checksum verifies the file against a trusted digest and does not sign it. For local installation, verify the checksum and signer, then upload a package signed by a key your host trusts. Use personal test signatures only in isolated labs. For Marketplace installation, wait until the listing is available and verify the publisher and version in Plugins.
2. Initialize an internal Classic dataset with a sample document. External and pipeline datasets are unsupported. Open the knowledge base API Access page and create a Knowledge API key limited to the intended datasets.
3. Set the provider’s **api_base_url** to a trusted Service API reachable from the runtime, e.g. `https://knowledge.example.org/v1`. Enter the key only in **api_key**. List permitted UUIDs in **allowed_dataset_ids** separated by spaces or commas. Saving checks each dataset. Enforce network egress restrictions. **allow_insecure_http=yes** exposes credentials and content in transit. Reserve it for isolated tests. **request_timeout** is 1–10 seconds per I/O phase, default 8.
4. Import a Workflow from the source examples. Select credentials in each tool, disable write retries and test with synthetic text. For retrieval, bind the same library and embedding model. Missed retrieval can cause duplicate writes.

## Existing Workflow tools

- **check_duplicate** takes dataset_id and text (up to 1 MiB UTF-8). Raw compares SHA-256. Default normalized applies NFC and LF normalization. Only verified TXT originals qualify. Two listings cover at most 12 documents within 19 requests and a 12-second scan budget. Skip duplicate, review inconclusive or rejected, proceed only on not_found. Concurrent checks can both pass. No strict idempotency, semantic deduplication, automatic conflict detection or full large-library scan.
- **write_text** writes directly without a duplicate check. It takes dataset_id, name and text. Save the result. On unknown, inspect stored_name and operation_id before any retry.
- **get_indexing_status** takes dataset_id, batch and optional document_id. After created, query only with a batch. Check indexing_status separately from ok.

## Replace safely

Direct local in-place upgrades are unsupported. Upload can leave the old version active. Pause writes and back up the package, Workflow and credential recovery details. Use controlled replacement. Uninstall, confirm registration removal and wait for the old ID’s `local runtime stopped` before reinstalling. Rapid reinstall can race cleanup. Verify active ID, four tools, credentials and a ready instance. Probe a known completed batch read-only and match the document ID. Never probe with writes.

On 1.15.0, remove stale registration after shutdown and reinstall once if needed. Keep traffic paused if unavailable. Routine daemon restart is unnecessary. Credential retention was observed only under the same identity. When the author changes, install separately, configure credentials, rebind tools and variables, debug and republish.

Copyright 2026 brouselee · [Apache-2.0](LICENSE) · [Notices](NOTICE)
