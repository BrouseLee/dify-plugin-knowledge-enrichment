# Privacy | Knowledge Enrichment 0.4.0

The optional txt_markdown setting extends original checks and file input to UTF-8 Markdown. This can expose additional originals to the plugin during duplicate checks. Headers, hidden comments, links, code blocks and embedded data may contain sensitive material. The plugin does not resolve links. Review file access and downstream model and trace retention before opting in.

## Full document output

With prompt_reader, the plugin sends the dedicated key and bound identifiers to the configured Dify HTTPS service and verifies a single original in memory. The Workflow receives the entire TXT or opted-in Markdown body and identifying metadata including content hash, file ID and indexing state. A downstream LLM provider, run history, traces, exports and users with node access may receive sensitive content. Choose Only me for reader credentials and confirm actual workspace access. Limit editors and readers, obtain authorization for model processing, restrict retention and delete records at each recipient. No model is invoked by the plugin.

**This plugin can process and transmit personal data.** User-provided text, files, titles, source identifiers and existing documents can contain names, contact details or other information about people. The plugin uses this information to compare originals, retrieve candidates, create a document, check its indexing state or prepare an export. The plugin author receives no usage telemetry or document content from the plugin.

The optional hybrid Workflow passes synthetic filenames, natural-language rules and permitted slot IDs to the configured model. Its Code nodes process the full rule document and JSON constraints. The example does not upload file contents. Filenames can identify people, and a wrong assignment can disclose information to unintended recipients. Use synthetic inputs, review results before sharing and restrict access to prompt text, model requests and logs. Removing a credential does not erase prior runs.

## Data flows

| Operation | Data and recipients |
| --- | --- |
| Provider setup and internal requests | The administrator chooses the Dify Knowledge API. The plugin sends the Knowledge key in the authorization header to that endpoint and checks allowed dataset IDs. It uses dataset, document, batch and operation identifiers for status and read-only reconciliation. |
| Original verification | The plugin reads document metadata and supported originals from the selected Dify service. It checks ZIP contents in memory. `check_duplicate` compares proposed text locally. Its evidence includes hashes, IDs and observed states. |
| Candidate retrieval | `enrich_knowledge` may send up to three fragments of the proposed text to the selected Dify retrieval API, including during preview. Dify may log queries or send data to its configured embedding provider. |
| Creation | Dify receives the full text and stored name. The name can include a title, shortened content hash, operation UUID and optional dataset-scoped source marker. The plugin computes this marker locally using the provider's HMAC secret. Dify may send content to its indexing and embedding services. |
| File input | A configured, trusted Dify file origin receives a signed download request without the Knowledge API key. A valid signed link can permit access across workspaces. Restrict its lifetime and recipients. |
| Workflow results and exports | Receipts may contain titles, identifiers, hashes and matching evidence. Files and explicit JSON exports contain user content. The `export_only` profile needs no Knowledge key. It can still transfer files and expose content to downstream nodes, users or run history. It does not update external knowledge bases. |

## Storage, logs and access

The plugin has no independent database, analytics service or persistent document archive. Public tool errors omit the upstream response body, submitted document and API key. Dify and infrastructure operators may retain credentials, Workflow inputs, outputs, files, logs, search queries, indexed data and backups. Hashes and titles can identify predictable records. Limit access to configuration, execution logs, files and receipts. Use HTTPS and approved origins. Plain HTTP exposes content and credentials in transit.

Your workspace operator sets retention and deletion rules. Contact that operator for the applicable retention periods, access, correction or erasure, including copies held by downstream services. Removing the plugin does not delete documents previously added to a dataset.

## Before using personal data

Review the [Dify Privacy Policy](https://dify.ai/legal/privacy-policy) where hosted Dify services apply. For self-hosted deployments, obtain the operator's policy. The deployment determines which storage, embedding, retrieval and other downstream services receive data. The plugin does not select a fixed external model provider. Administrators should give users the names and privacy policy links of the actual providers, explain the data sent to each and obtain any required authorization or consent before use. Do not process regulated information unless the deployment and purpose have been approved for it.

For plugin support contact [2468436218@qq.com](mailto:2468436218@qq.com). Report security issues [privately on GitHub](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/security/advisories/new). Do not send credentials, signed links or private documents.
