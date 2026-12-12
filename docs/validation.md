# Local verification for 0.2.0

The verified identity is `brouselee/knowledge-enrichment:0.2.0`. The 60-test suite covers SDK loading, bilingual schemas, local HTTP/TLS fixtures, Unicode normalization, ZIP limits, errors, concurrency and packaging. Run it using the [development guide](development.md).

Both installations used a fresh single-node Linux amd64 Community Edition project with isolated storage, synthetic text, forced signature verification, the native sandbox and a local embedding fixture for retrieval. The plugin ships no model. The daemon rejected unsigned uploads in each environment. A personally signed package passed both installations. Marketplace signing and approval are separate.

| Native check | 1.15.0 | 1.21.0 |
| --- | --- | --- |
| Credential add and masking, three registered tools | Pass | Pass |
| Three tool panels in English and Simplified Chinese | Pass | Pass |
| DSL 0.3.0 imports | 3 warnings on host DSL 0.6.0 | 3 warnings on host DSL 0.7.0 |
| Write, exact check and indexing as single nodes | Pass | Pass |
| Draft graph, published blocking and streaming for each example | Pass | Pass |
| Confirmed creation, completed indexing and retrieval by document ID | Pass | Pass |
| Repeat exact match skips creation with same document ID | Pass | Pass |
| Missing batch reconciled, unknown write held without retry | Pass | Pass |
| Controlled reinstall with same credential and published binding | Pass | Pass |

Each DSL import returned `completed-with-warnings` due to the older minor format. The installed provider was selected after import and the retrieval dataset and embedding model were rebound. A successful import alone does not confirm these settings. The examples use English node titles in both locales.

For each execution mode, the retrieval case waited for a searchable document before repeating the input. Both retrieval and exact preflight matched the same ID and increased the document count by one across each pair. A fault relay removed a successful creation batch in one run and returned a 502 after creation while blocking reconciliation in another. Each forwarded exactly one creation and triggered no batch lookup. These are controlled observations, not a guarantee of concurrent idempotency.

Read the [support matrix and recovery procedure](compatibility.md). Hosted Actions, Cloud, arm64 and clusters were outside this local run.
