# Hybrid routing · Controlled experiment · 0.4.0

Templates keep the TXT default. On CE 1.21.0, explicitly select txt_markdown on each relevant tool node to include trusted Markdown originals. Keep manual review for model decisions.

**Human review required for every assignment.** This example uses synthetic filenames, without reading the files. A valid ID can still be wrong. Never connect the result directly to a permission, payment or document transfer.

## Setup

1. Use the [read_document contract](../../docs/read-document.md) and a dedicated, disposable Classic TXT document created from [initial.txt](initial.txt). Use a separate prompt_reader credential with Only me visibility and restrict the editor, run history and downstream model. Anyone who can edit the original can change the next decision.
2. In [islet.yml](islet.yml), replace BIND_DATASET_ID and BIND_DOCUMENT_ID at both the reader and validation node. Replace BIND_APPROVED_PROVIDER and BIND_APPROVED_MODEL and bind the reader after import. The embedded 16,384-token budget, input-byte bound, 1,024-token overhead and 96 output tokens apply only to the tested local model configuration. Before publishing, verify the actual tokenizer, template, context and provider limits. Stop if uncertain. Do not enable automatic retries or truncation.
3. Submit a JSON array of 1–8 unique synthetic filenames as ticket. The limit is 120 UTF-8 bytes per name and 1,024 bytes for the serialized array. The example treats labels as trusted synthetic metadata. A user can forge them. It does not authenticate filenames.
4. For an isolated comparison, an authorized operator may replace the disposable original with [revised.txt](revised.txt). Keep the same document binding and published graph. The example follows changes without a hash pin. Use a pin and independent review for fixed versions. No example writes a document or grants approval.

~~~json
["鸣砂导游_风声采录.wav","【初描】访客游后感.txt","【校订】参观者好评集.md"]
~~~

The initial example produced ["21","43","unmatched"]. The revision changed the series classification and reversed slot priority, resulting in ["32","unmatched","43"]. These are observations with a local Qwen3-4B-Instruct-2507 model, not guaranteed outputs.

## Review boundaries

The single UTF-8 TXT has natural-language guidance and one JSON object below a line containing @@CONSTRAINTS@@. Code validates the original and schema. The model sees the guidance, allowed IDs and filenames. It suggests one ID or unmatched per file. Code checks array shape and membership, applies exact bracketed tags to unresolved items, and keeps the unique highest priority item per slot. Lower-ranked items become unmatched. Ties, conflicting markers, unknown IDs and malformed output route to MANUAL_REVIEW. On Workflow failure, empty response or transport errors, the caller must stop and obtain review. Restrict access to all node outputs and model traces.

On each tested CE version the revision correctly handled 10 of 12 synthetic batches. Two unrelated items were silently assigned to slot 43. There was no new regression in that small sample. The revised document is **not approved for operational use**. No general accuracy or safety claim follows from this exercise.

## 中文说明

这是 0.4.0 受控实验。使用专用、仅自己可见的读取凭证，按上方步骤静态绑定原件和经批准的模型，核对上下文预算。只传合成文件名数组，禁止将可伪造的文件名标签视为身份依据。单篇 TXT 的自然语言口径交给模型，JSON 规定栏目、单槽优先级、强编号及关键词兜底。更新实验副本后，原应用下一次调用即可读取新口径，索引可能仍未完成。

每版 12 批中仍有两批误放，餐具洗涤清单和帆布包缝制步骤均落到合法但错误的 43 栏。修订版保留用于复现，未经批准。每批均需人工复核，格式失败、冲突和流程异常须停止自动处理。仅使用隔离环境，禁止向终端暴露原文或凭证。
