# v0.4.0 compatibility and recovery

Tested on isolated single-node Linux amd64 Dify CE 1.21.0, Python 3.12 and plugin SDK 0.9.1. The 1.15.0 results are historical and exclude this build. The installation floor does not establish coverage of intervening releases. Cloud, clusters and arm64 remain untested.

Use an initialized internal Classic text dataset. High-quality retrieval needs its configured embedding model. Above 12 documents the main tool requires high-quality hybrid, full-text and vector retrieval. Smaller economy libraries can use bounded original verification. Pipeline, QA and auto-summary datasets are outside the main tool's scope. An upstream external retrieval node can supply evidence for export. There is no external write adapter.

## Controlled replacement

1. Pause write traffic, disable retries, preserve pending operation IDs, back up the signed package, credentials and Workflow DSL. Verify the replacement hash and trusted key independently.
2. Preserve credentials at uninstall where available. Confirm deregistration and runtime shutdown before installing the replacement. Rapid reinstall can race cleanup. Keep traffic paused if the instance is unavailable. On 1.15.0 check for stale registration before reinstalling.
3. Confirm the active package identity and five tools. Check saved credential bindings and a known completed batch with a read-only query. Rebind if needed. Retention was observed under the same plugin identity. In-place hot upgrades are unverified.
4. Before restoring 0.3.1, pause reader Workflows, revoke their application access and remove prompt_reader credentials. Use the previous trusted package. Verify all four original tools, existing credentials and the six legacy Workflow bindings. Restoring the package leaves existing documents and execution history in place. See [reader requirements](read-document.md).

## Handling writes

Keep the original operation UUID for `write_unknown`. A read-only lookup with `pending_operation_id` yields candidates for manual verification. Preserve the UUID even if the lookup fails. Never retry automatically. An index wait expiring can leave `indexing_pending`. An unsuccessful follow-up can yield `partial_success`. In both cases check the existing document. With a batch, use `get_indexing_status`. A recovered receipt may have no batch.

See [security](../SECURITY.md), [the contract](contract.md) and [Workflow examples](../examples/README.md).
