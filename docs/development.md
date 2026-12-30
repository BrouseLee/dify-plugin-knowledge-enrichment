# Development and local validation · 0.4.0

Use CPython 3.12 on Linux x86-64 with OpenSSL, Git and the [official CLI 0.6.17](https://github.com/langgenius/dify-plugin-daemon/releases/tag/0.6.17). Put the verified Linux amd64 executable on PATH as dify. Its SHA-256 is pinned in the [CI job](../.github/workflows/ci.yml). Keep the working environment and downloads outside the package root.

```bash
python3.12 -m venv ../ke-venv
source ../ke-venv/bin/activate
python -m pip download --only-binary=:all: --require-hashes -r ci/runtime.lock -d ../ke-wheels
python scripts/audit.py ../ke-wheels
python -m pip install --no-index --find-links ../ke-wheels --require-hashes -r ci/runtime.lock
python -m pip install --no-index --find-links ../ke-wheels -r requirements.txt
python -m pip install ruff==0.17.7 jsonschema==4.25.1
bash scripts/check.sh
```

The download and advisory checks use public package names and versions. Use an empty wheel directory. The remaining tests run on loopback with synthetic data. The SDK loads the real tool declarations. The CLI builds an unsigned artifact in dist. Verify archive contents against the reviewed allowlist, compare file bytes, and inspect the digest. A matching source tree does not authenticate a signer. For signed packages, run both checks independently.

```bash
dify signature verify "$PACKAGE" -p "$PUBLIC_KEY"
python scripts/check_package.py "$PACKAGE" --signed
```

CI runs for branches, pull requests and manual dispatch. It has read-only repository access and uploads an unsigned build plus its hash. No private signing, deployment, native environment, automatic release or Marketplace operation is included. The workflow has only been exercised through its local commands. GitHub-hosted execution is NOT_RUN.

For reader regression, test isolated credentials, raw hashes, 8192 and 8193 bytes, index transitions, segment-only changes and loss of access. Run [controlled examples](../examples/README.md) separately from legacy bindings. Use synthetic data. Record raw model answers, final decisions, manual review and regressions separately.

## Native lab

1. Start separate disposable Compose projects for each [target version](compatibility.md) with unique networks, volumes, loopback ports, credentials and storage. Include API, worker, web, plugin daemon, Sandbox for template rendering, SQL, Redis and a vector store. Make the Service API reachable inside the plugin runtime and the console reachable from the browser and web server.
2. Use separate owner and editor accounts. Keep force verification enabled. Trust the lab public key only in the test daemon. Confirm unsigned rejection first. Install the same verified candidate in both workspaces. Configure the BGE embedding provider for high-quality retrieval and confirm indexing with a small seed. The embedding runtime belongs to the lab.
3. Initialize internal Classic text datasets for automatic and custom segmentation, high-quality retrieval, failure injection, limits, concurrency and an excluded target. Scope the test key to these fixtures when possible. Exclude one accessible dataset from the plugin allowlist. Save the provider credentials and confirm masking. Use the [six legacy examples](../examples/README.md) as owner and the configured credential as editor. Compare the actual first and second document IDs for both published API modes. Test incomplete branches and check the editor checklist.
4. For resource checks, prepare a dedicated library of 5, 12, 13, 100 or 1,000 small synthetic TXT entries. Exclude the exact string “unseen candidate”. Run the following source smoke test against each size. The key is prompted privately. Use the lab HTTP switch only on a trusted isolated test network. The script calls dataset GET, list GET and read-only ZIP export. It never seeds or mutates documents.

```bash
python scripts/native_check.py "$SERVICE_URL" "$DATASET_UUID"
```

5. For an independent fault run use a disposable lab relay. Count forwarded creations, suppress one successful response or remove its batch, return 502, delay reads and drop a listing row separately. Check exact stored names, status, skips and document counts. Never replay a creation request. Keep the worker active. Delay a status response past the polling window, then inject a separate service failure. Restore services and explicitly retry indexing in Dify. Test uninstall, reinstall and old-version migration separately.
6. Recheck the candidate bytes, signing identity and actual version. Store only redacted evidence. Review [dependency licensing](dependencies.md) and [release gates](marketplace.md) before considering distribution.
