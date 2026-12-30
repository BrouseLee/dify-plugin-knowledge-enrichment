# Original formats in 0.4.0

The format is a fixed Workflow node setting. Leave it unset or choose `txt_only` to keep existing behavior. Choose `txt_markdown` separately on each node that should accept Markdown. Changing a published node configuration requires publishing that change. Once bound, a trusted operator can replace the original under the same document ID without republishing the graph. A pinned hash will block a new version.

| Tool | What changes when enabled |
|---|---|
| read_document | One authorized UTF-8 Markdown upload can supply a rule, up to 8192 bytes. Check status before using the content. |
| check_duplicate | TXT and MD can both match the input, with two distinct document IDs. The result still describes a bounded scan. |
| enrich_knowledge | Accept one native MD attachment or text. The same option expands original checks even for a text input. Existing create-by-text behavior is unchanged. |

## Safe rollout

1. Use an isolated internal Classic dataset. For the reader use automatic processing, text_model, HTTPS and a separate Only me credential. Save-time validation accepts either supported original. Each node enforces its own format choice at execution.
2. For a writing node, enable Markdown first with preview_only. In a two-document library with one TXT and one MD, an old blocked decision may become duplicate_skipped, or candidate_no_match if both were checked and neither matches. The latter can allow creation under strict or best_effort once preview is disabled. Review the evidence before allowing writes.
3. Confirm the source IDs and index state. For libraries over 12 documents only selected high-quality retrieval candidates can be verified. Unsupported originals can prevent a decision. A shortlist miss cannot establish absence across the library. A digest does not prevent concurrent creation.
4. Review the source file as plain text. Keep Markdown headings, fences, spacing and comments. No link or image is fetched. Protect secrets in the body, traces and model context. Never treat a syntactically valid answer as automatic approval.

## Bytes and metadata

Knowledge file metadata must pair txt with text/plain or md with text/markdown. A display name cannot grant support. The reader checks identity, size, type and rule before and after downloading a single-file ZIP. A signed Workflow attachment additionally requires a matching suffix, extension, trusted origin, exact preview path and signed parameters. It accepts its declared media type or application/octet-stream as the HTTP response type. Do not supply a knowledge download URL as a Workflow File.

Raw checks hash UTF-8 bytes. The direct duplicate tool defaults to normalized, using NFC and LF. The main tool compares raw content. Normalization does not strip Markdown syntax, BOMs or spaces. Native TXT attachments retain their legacy BOM removal. MD attachments keep the BOM, just like original reading. Empty or invalid UTF-8 MD, NUL bytes and an otherwise blank BOM-only file cannot authorize a write. Attachment input remains limited to 1 MiB.

## Validation scope

CE 1.21.0 was used for this change. The minimum installation version in the manifest is not a test claim. A controlled test used one published Workflow with two Markdown originals under the same document ID. It confirmed exact prompt delivery for those inputs only. The [hybrid example](../examples/hybrid/README.md) still requires human review.
