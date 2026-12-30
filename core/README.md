# Core

- `reader.py` verifies one authorized TXT original for read_document with a separate 8192-byte budget.

- `config.py` normalizes provider configuration and validates dataset UUIDs and batch IDs.
- `client.py` implements fixed-origin Classic Knowledge API requests and transport error classification.
- `service.py` builds write receipts, checks ambiguous results with read-only requests, and parses batch indexing responses.
- `errors.py` supplies stable error codes and safe bilingual messages.
- `duplicate.py` observes two listings and reports exact matches with explicit coverage.
- `archive.py` verifies a bounded in-memory original from a single-document export.
- `fingerprint.py` implements raw and nfc-lf-v1 SHA-256.

- `enrichment.py` coordinates authorization, policy, creation and indexing receipts.
- `adapters.py` validates input and handles HMAC locators, external evidence and exports.
- `adaptive.py` enforces request and byte budgets, selects the listing or candidate path and verifies originals.
- `mixed.py` selects three bounded queries and ranks native hits in per-call state.
