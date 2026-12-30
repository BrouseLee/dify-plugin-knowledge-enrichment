# Dependency and rights review · 0.4.0

The Linux amd64 / CPython 3.12.3 snapshot contains three direct requirements and 34 transitive distributions. The [hash lock](../ci/runtime.lock) applies to CI. A standard daemon resolves the three [direct pins](../requirements.txt) independently. Recheck its actual resolution on each release. The plugin does not ship wheels. SDK 0.9.1 provides plugin registration, HTTPX 0.29.0 the bounded API transport, and gevent 26.9.0 the cooperative scan timer.

The 2026-12-30 audit compared all 37 wheel digests with PyPI release records and checked version-specific non-withdrawn vulnerability entries. No active entries were returned. This is a point-in-time feed check. It does not cover the host, container images, unpublished issues or future dependency resolutions. Python packaging metadata supplies license expressions or classifiers. The socksio METADATA field was UNKNOWN. Its wheel LICENSE explicitly grants MIT terms. Entries with generic BSD classifiers need individual notice review before redistribution.

The [Dify CLI scaffold](../THIRD_PARTY_NOTICES.md) includes adapted manifest, provider, tool, entry point and ignore files. Retain the [upstream Apache-2.0 text](../licenses/dify-plugin-daemon-Apache-2.0.txt) and change notices. Project SVGs replace the template icons. The product contains no community plugin source or embedding weights. Documentation references to comparable products do not transfer rights. Original contributions are separately licensed in the [root LICENSE](../LICENSE). See [NOTICE](../NOTICE) for attribution.

| Distribution | Version | Dependency | Reported license |
| --- | --- | --- | --- |
| annotated-types | 0.8.0 | transitive | MIT |
| anyio | 4.16.0 | transitive | MIT |
| blinker | 1.9.0 | transitive | MIT License |
| certifi | 2026.11.20 | transitive | MPL-2.0 |
| charset-normalizer | 3.5.3 | transitive | MIT |
| click | 8.5.1 | transitive | BSD-3-Clause |
| dify-plugin | 0.9.1 | direct | Apache-2.0 |
| dpkt | 1.9.8 | transitive | BSD |
| Flask | 3.1.3 | transitive | BSD-3-Clause |
| gevent | 26.9.0 | direct | MIT |
| greenlet | 3.5.6 | transitive | MIT AND PSF-2.0 |
| h11 | 0.16.0 | transitive | MIT |
| httpcore | 1.0.9 | transitive | BSD-3-Clause |
| httpx | 0.29.0 | direct | BSD-3-Clause |
| idna | 3.22 | transitive | BSD-3-Clause |
| itsdangerous | 2.2.0 | transitive | BSD License |
| Jinja2 | 3.1.6 | transitive | BSD License |
| MarkupSafe | 3.0.4 | transitive | BSD-3-Clause |
| multidict | 7.2.1 | transitive | Apache-2.0 |
| packaging | 26.4 | transitive | Apache-2.0 OR BSD-2-Clause |
| propcache | 0.5.4 | transitive | Apache-2.0 |
| pydantic | 2.14.4 | transitive | MIT |
| pydantic_core | 2.50.5 | transitive | MIT |
| pydantic-settings | 2.16.4 | transitive | MIT |
| python-dotenv | 1.2.4 | transitive | BSD-3-Clause |
| PyYAML | 6.0.4 | transitive | MIT |
| regex | 2026.12.10 | transitive | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | transitive | Apache-2.0 |
| socksio | 1.0.0 | transitive | MIT (wheel LICENSE) |
| tiktoken | 0.14.0 | transitive | MIT License |
| typing_extensions | 4.16.0 | transitive | PSF-2.0 |
| typing-inspection | 0.4.5 | transitive | MIT |
| urllib3 | 2.8.0 | transitive | MIT |
| Werkzeug | 3.1.9 | transitive | BSD-3-Clause |
| yarl | 1.25.1 | transitive | Apache-2.0 |
| zope.event | 6.2 | transitive | ZPL-2.1 |
| zope.interface | 8.7 | transitive | ZPL-2.1 |
