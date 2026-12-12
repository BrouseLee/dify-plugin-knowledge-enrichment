# Privacy

This policy covers the `brouselee/knowledge-enrichment` plugin. The provider administrator selects the destination, including a self-hosted service. Only use approved endpoints. No usage data is sent to the plugin author.

The plugin sends the configured target dataset UUID, stored document name, and text to the Dify Knowledge API selected by the provider. It sends the Knowledge API key in the authorization header to that target. Status queries and uncertain-write reconciliation perform read-only requests against the same target.

The plugin has no separate data store or telemetry. Receipts include titles, operation IDs, and available document or batch identifiers, which can appear in Workflow output and run records. Content and indexing data are subject to the operator's Dify configuration and retention policies. Plugin errors use fixed messages and omit upstream error bodies, the API credential, and the submitted document text.

Exact duplicate checks temporarily read supported source text from the configured Dify endpoint. The plugin processes original files in memory. Check results contain SHA-256 fingerprints, document IDs and observed states. They omit the original and candidate text. Dify can retain configured Workflow inputs and outputs in its own run history.

The duplicate check sends dataset and document identifiers to the configured API. It compares the proposed text locally. A write sends that text to Dify, which can process it with its configured indexing and embedding services. The optional retrieval Workflow uses Dify's own retrieval settings. Review these services, workspace roles, logs, retention, backups and deletion procedures with the operator before using sensitive content. Use HTTPS. HTTP exposes credentials and data on the network. Titles and hashes can identify sensitive records. Keep them out of public logs. Contact the workspace operator for access and erasure requests. For security issues, use GitHub Private Vulnerability Reporting at the [source repository](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment) once enabled. Never include credentials or real documents.
