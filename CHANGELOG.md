# Changelog

## 0.4.0

- Added read_document for one explicitly authorized Classic TXT or Markdown original, with a separate prompt_reader credential, optional raw digest pin and index readiness check.
- Added the optional original_formats selector to read_document, check_duplicate and enrich_knowledge. TXT remains the default. Native Markdown attachments and exact cross-format checks are opt-in. This build targets CE 1.21.0.
- Preserved the four existing tools, ordinary enrichment schema 1.1, dependencies and six legacy Workflow templates.
- Added controlled prompt and hybrid Workflow examples. A well-formed model answer can still place unrelated material in a valid slot. Require human review. See [reader limits](docs/read-document.md) and [rollback](docs/compatibility.md).

## 0.3.1

- Added the Marketplace `rag` tag and clarified installation, support and privacy disclosures.
- Documented when mixed originals prevent creation and when candidate checks can miss duplicates.
- Kept the four tools, dependencies, Workflow bindings, limits and result schema 1.1 unchanged.

## 0.3.0

- Added single-node normal-mode enrichment with strict, explicit best_effort and preview_only. Mixed retrieval verifies at most six large-library originals and can miss duplicates. Disable retries.
- Added signed TXT input, export-only credentials, TXT, Markdown and JSON outputs. Anyone holding a live file URL may be able to download it.
- Kept all three 0.2.0 tools. write_text remains a direct write. Experimental candidate_based is rejected. See the [1.1 contract](docs/contract.md) before migrating.
- Used the latest index state during recovery and verification. Enforced the small-library byte limit before each request. A local polling window expiring with unfinished indexing returns indexing_pending.
- Normalized document UUIDs and configured file origins. Failed prior lookups return insufficient_evidence and preserve the operation UUID.

## 0.2.0 · 2026-12-12

- Plugin identity changed to `brouselee/knowledge-enrichment`. Install separately and rebind credentials and all Workflow tools when the author changes. Review the [replacement procedure](docs/compatibility.md).
- Licensed original contributions under Apache-2.0 and retained third-party notices.
- Limited the package to amd64 with a 1.15.0 floor. Only single-node Community Edition 1.15.0 and 1.21.0 are in scope.

- Hardened in-memory ZIP parsing, HTTP size and deadline checks, and credential reflection controls.
- Pinned the three runtime dependencies and added Linux CI, package inspection and recovery instructions.
- Updated Workflow bindings and guarded indexing on confirmed creation with a batch. Review and skip branches now have distinct output names. Recheck downstream mappings on import.

- Added the read-only `check_duplicate` tool with raw and versioned normalized SHA-256, verified original-text evidence, document states, and scan coverage.
- Added an importable Workflow that writes after a complete negative preflight and routes incomplete checks for review.
- Documented the signed-download truncation in Dify 1.15.0 and the complete original-text ZIP export available in both supported tags.

## 0.1.0

- Add `write_text` for creating a text document through the Classic Knowledge API. A random operation UUID remains in the stored name.
- Add `get_indexing_status` for reading one indexing batch, with optional document filtering.
- Add Provider credentials with an explicit dataset allowlist, HTTPS verification, and a bounded request timeout.
- Return structured receipts and perform bounded read-only reconciliation after an ambiguous write response.
- Provide English and Simplified Chinese tool configuration and Workflow examples. Native validation status is tracked in the [compatibility record](docs/compatibility.md).
