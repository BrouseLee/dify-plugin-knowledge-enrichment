# Security and reporting

The supported release line is 0.3.0 for `brouselee/knowledge-enrichment`. See [deployment limits](docs/compatibility.md).

## Report privately

Use [GitHub Private Vulnerability Reporting](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/security/advisories/new) in the public source repository. Open Security and select **Report a vulnerability**. The link is reserved for the public repository and requires activation at launch. If the form is unavailable, keep details private and notify your local operator. Never use public issues, discussions or pull requests for security reports.

Include the version, package hash, Dify version, minimal synthetic input, expected behavior and a redacted receipt. Never post keys, signed URLs, document bodies, credential exports or private logs. Rotate any exposed key and suspend affected Workflows while checking stored names and Dify audit history.

## Deployment boundary

- Restrict installation, provider configuration and Workflow editing. Provider administrators choose the API host. Treat them as trusted. Enforce egress restrictions outside the plugin, including protection for metadata endpoints. Use HTTPS and verify the origin independently. HTTP opt-in is for isolated labs.
- Use the narrowest Knowledge API key available and a short explicit UUID allowlist. An editor able to run a shared credential can write to allowed datasets and test membership by content. Dataset ACLs and Workflow access must match that authority.
- Keep the credential in the Provider secret field. Disable node, gateway and Workflow retries on writes. Dify may retain Workflow inputs and receipts. Use safe titles. Do not put sensitive content in titles, batch IDs or sample screenshots. Do not enable HTTP debug logging with live inputs.
- The plugin trusts the configured API. It blocks redirects, ignores environment proxies and validates certificate chains. It limits streamed responses and verifies a single TXT export in memory. The duplicate export uses a read-only POST. No original is extracted to disk. Hashes can reveal the presence of predictable text.
- A timeout after sending a creation request can mean the document exists. Inspect the exact stored name. Keep the operation ID. Never retry an uncertain write automatically. Concurrent callers can both create a document.

Verify the distribution checksum and signer separately. Keep signature enforcement on. A third-party lab signature is restricted to the lab. Follow the [compatibility and recovery notes](docs/compatibility.md) and [privacy policy](PRIVACY.md).

## Enrichment and file handling

Use strict by default. Enable best_effort only when a missed duplicate is tolerable. Review access to retrieval queries and embedding providers. Keep source_secret separate from the Knowledge key and use at least 32 random characters. Rotating it breaks prior source matching. A marker is a lookup aid. It grants no authority.

Use export_only with empty Knowledge fields when no internal access is needed. Configure files_origin only for a trusted Dify file host. It accepts an origin without credentials, path or query. The plugin normalizes the configured scheme and host, rejects redirects, checks file type and size and sends no Knowledge key for file requests. Treat signed links as temporary bearer credentials. Anyone holding a valid URL may access a file across workspaces. Restrict forwarding, lifetime and Workflow history access. Never publish links in titles, tickets or logs.
