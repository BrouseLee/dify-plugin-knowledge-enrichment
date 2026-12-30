# Read Document · 0.4.0

Use this tool only in a trusted Workflow. It emits the complete original. Anyone who can bind its credential, see node outputs, modify the published graph, read execution traces or inspect model requests can potentially read the rule. A document editor can change the next decision even while indexing is in progress. Use a dedicated rule document and an independently controlled publication process.

## Configuration

1. Create a new prompt_reader credential, select **Only me** explicitly, verify actual visibility and configure a fixed HTTPS API origin trusted by the plugin runtime. Scope the upstream key as narrowly as the host permits. Do not turn off TLS verification.
2. Use reader_api_key for this dedicated key. Configure allowed_dataset_ids with exactly one canonical lowercase hyphenated UUID, and reader_document_id with one such document UUID. Leave api_key, files_origin and source_secret empty. Do not enable HTTP. A successful save checks metadata. It does not guarantee subsequent access or reserve a version.
3. Statically bind dataset_id and document_id to that same pair. Never offer this tool to an agent with untrusted parameters. Use an enabled, non-archived internal Classic economy or high_quality text_model with automatic processing and no summary generation. TXT is the default. To read a trusted UTF-8 MD upload, select txt_markdown on the node. Saving a credential accepts either supported original type but does not enable Markdown on a node. The before and after snapshots include the extension and MIME pair. Custom rules, PDFs, parent-child, QA, external and Pipeline sources are outside this contract.
4. Accept only status=ok and a verified body digest. Never forward the raw receipt or text to the End node. Protect copies and traces including the model provider. A caller must treat an unsuccessful Workflow, missing answer or unknown route as a failure and send it for review.

## Inputs and outputs

| Input | Meaning |
|---|---|
| dataset_id and document_id | Required strings matching the saved binding |
| readiness | original by default accepts a stable original while processing. indexed requires completed on the second detail read. Neither establishes segment equality |
| expected_hash | Optional lowercase SHA-256 of the exact UTF-8 bytes. Leave empty to follow approved changes |

The built-in text channel is emitted only on success. status and message are strings. result is a dedicated 1.0 receipt with operation_id, attempts, status, message, error_code, source, index and null write. When a stable snapshot is available the receipt also includes dataset_id and document_id. source includes file_id, raw_hash, bytes and characters. index contains status and ready. There are no document writes, files or model calls in the tool.

| Status | Handling |
|---|---|
| ok | Independently check source, message budget and downstream authorization |
| rejected | Correct the binding, source, format or size |
| unavailable | Stop. Check upstream access or service health |
| unstable | Stop. Review concurrent changes |
| index_pending | In indexed mode wait for completion outside the tool |
| hash_mismatch | Review the pinned version before use |

Strict UTF-8, nonblank, no NUL, maximum 8192 bytes, no truncation. BOM, whitespace, line endings and Unicode spelling are preserved. The ZIP export uses POST with one document ID and is read-only. Both detail reads must identify the same available original and rule. Only a transient 5xx on a detail GET can restart the complete snapshot once within the 20-second budget. Authorization errors, transport failures, digest mismatch, drift and archive errors do not retry. A hash is a content observation, not a lock. Segment-only edits do not change the original.

## Working with prompts

In the [loading example](../examples/prompt/README.md), the approved original goes to the model. In the [controlled hybrid example](../examples/hybrid/README.md), the Workflow separates text and constraints. Slot validation only checks structure and conflicts. Two unrelated filenames still received valid but incorrect assignments. Require human review. A document update may take effect before indexing finishes. A pinned expected_hash must be reviewed and updated before accepting a new version.

## Compatibility

The existing four tools keep their older profiles and result schemas. Reader credentials cannot use those tools, including export. Disable reader Workflows and remove reader credentials before restoring an older build. Keep the original credentials of legacy applications. No automatic migration, writes, self-improvement, database or service is added.
