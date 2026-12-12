# Knowledge Enrichment for Dify

[Simplified Chinese](readme/README_zh_Hans.md) · [Privacy](PRIVACY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Write one Workflow document, check original text for exact duplicates and track asynchronous indexing. The plugin needs no LLM or separate store.

`brouselee/knowledge-enrichment:0.2.0` targets fresh installations on single-node Linux amd64 Dify Community Edition **1.15.0 and 1.21.0**. The 1.15.0 floor does not imply coverage of intervening versions. Cloud, arm64 and clusters remain untested. [Source repository](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment) (planned public location).

## Install

1. Verify the checksum and signer independently. Keep daemon verification enabled and upload the local package in Plugins. A personal test signature is for an isolated lab only and carries no Marketplace endorsement.
2. Initialize an internal Classic dataset with a sample document. External and pipeline datasets are unsupported. Create a least-privilege Knowledge API key.
3. Set the provider’s **api_base_url** to a trusted Service API reachable from the runtime, e.g. `https://knowledge.example.org/v1`. Enter the key only in **api_key**. List permitted UUIDs in **allowed_dataset_ids** separated by spaces or commas. Saving checks each dataset. Enforce network egress restrictions. **allow_insecure_http=yes** exposes credentials and content in transit. Reserve it for isolated tests. **request_timeout** is 1–10 seconds per I/O phase, default 8.
4. Import a Workflow from the source examples. Select credentials in each tool, disable write retries and test with synthetic text. For retrieval, bind the same library and embedding model. Missed retrieval can cause duplicate writes.

## Route results

- **check_duplicate** takes dataset_id and text (up to 1 MiB UTF-8). Raw compares SHA-256. Default normalized applies NFC and LF normalization. Only verified TXT originals qualify. Two listings cover at most 12 documents within 19 requests and a 12-second scan budget. Skip duplicate, review inconclusive or rejected, proceed only on not_found. Concurrent checks can both pass. No strict idempotency, semantic deduplication, automatic conflict detection or full large-library scan.
- **write_text** takes dataset_id, name and text. Save the result. On unknown, inspect stored_name and operation_id before any retry.
- **get_indexing_status** takes dataset_id, batch and optional document_id. After created, query only with a batch. Check indexing_status separately from ok.

## Replace safely

Direct local in-place upgrades are unsupported. Upload can leave the old version active. Pause writes and back up the package, Workflow and credential recovery details. Use controlled replacement. Uninstall, confirm registration removal and wait for the old ID’s `local runtime stopped` before reinstalling. Rapid reinstall can race cleanup. Verify active ID, three tools, credentials and a ready instance. Probe a known completed batch read-only and match the document ID. Never probe with writes.

On 1.15.0, remove stale registration after shutdown and reinstall once if needed. Keep traffic paused if unavailable. Routine daemon restart is unnecessary. Credential retention was observed only under the same identity. When the author changes, install separately, configure credentials, rebind tools and variables, debug and republish.

Copyright 2026 brouselee · [Apache-2.0](LICENSE) · [Notices](NOTICE)
