# Verification for 0.4.0

This build targets CE 1.21.0. Earlier 1.15.0 observations are historical. See [original formats](original-formats.md) for opt-in Markdown checks and the default TXT limits.

On each scoped CE version, compare the same six published legacy applications and the same 60 synthetic cases before replacement, with the candidate and after restoring 0.3.1. Confirm five tools in the candidate and four after rollback. Check every case against its original expectations, including write counts and read-only resolution of uncertain outcomes. See [development](development.md) and [compatibility](compatibility.md).

In a separate controlled experiment, updating one synthetic TXT changed both the semantic guidance and slot priority on the same published Workflow while indexing continued. On each version, the revised example assigned 10 of 12 batches correctly and accepted two incorrect assignments. Valid slot IDs alone cannot establish relevance. See the [limitations](../examples/hybrid/README.md). These results apply only to the synthetic exercise.

## Historical checks on 0.3.0

Run the [local checks](development.md) from a clean source checkout. Keep the runtime pins separate from Ruff and jsonschema, which are development tools. Verify the signed package against the reviewed source and an independently trusted key.

| Native checks | CE 1.15.0 | CE 1.21.0 |
| --- | --- | --- |
| Fresh installation, controlled upgrade from 0.2.0, rollback and restoration with retained credentials and a legacy Workflow | Passed | Passed |
| Small-library strict checks, 1,000-document high-quality dataset, explicit best_effort, preview, long text, known source revision | Passed | Passed |
| Blocking and streaming, native TXT input, TXT, Markdown and JSON files, export-only profile, external evidence | Passed | Passed |
| Active worker during lost creation response, index wait expiry, query failure and bounded byte exhaustion | Passed | Passed |

The isolated tests used synthetic documents. The relay forwarded creation exactly once and substituted HTTP 502 for the successful response. The worker progressed from splitting to indexing between the two detail reads. Recovery confirmed the original and indexing later completed. Failing the lookup as well left the write unknown.

To check the 20 MiB small-library limit, the fixture padded five JSON responses with whitespace and supplied single-entry ZIPs of 1 MiB each with consistent size declarations. Ten downloads reached the limit in a 12-document library. No further ZIP or write request followed. This tests enforcement with controlled responses. It does not estimate typical traffic.

The tests cover representative operations. They provide no general recall rate, concurrency guarantee or cloud compatibility claim. See [deployment limits](compatibility.md).
