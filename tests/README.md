# Tests

Run from the repository root after installing `requirements.txt` and the test dependency `jsonschema==4.25.1`.

```bash
INSTALL_METHOD=local python -m unittest discover -v
```

The suite starts synthetic loopback HTTP endpoints, records requests received on the socket, and exercises the installed Dify Plugin SDK. The TLS test generates a temporary self-signed certificate with OpenSSL. A connect-timeout test replaces only the TCP handshake at the transport boundary. Native setup, execution layers and recovery are described in [development](../docs/development.md) and [validation](../docs/validation.md).

The synthetic corpus in `fixtures/exact-duplicate-cases.json` covers raw and normalized matches, decomposed Unicode, preserved whitespace, punctuation, numeric differences and negation. The HTTP fixtures also record the exact request methods and paths and require duplicate inspection to use only dataset/list GETs and single-document ZIP exports.
