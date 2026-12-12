# Changelog

## 0.2.0 candidate · 2026-12-12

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
