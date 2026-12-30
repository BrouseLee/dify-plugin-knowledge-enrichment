# Workflow examples · 示例工作流

Templates keep the TXT default. On CE 1.21.0, explicitly select txt_markdown on each relevant tool node to include trusted Markdown originals. Keep manual review for model decisions.

The six existing examples support 0.3.1 and 0.4.0. The [dynamic rule example](prompt/README.md) requires the new reader. The YAML `version` field describes the Dify DSL. Each tool uses `brouselee/knowledge-enrichment/knowledge-enrichment`. Dependencies are intentionally empty for local packages. Bind the installed credential and any retrieval settings after import. Changing authors requires a fresh binding.

## Reader examples · 读取示例

The [prompt loader](prompt/README.md) and [hybrid classifier](hybrid/README.md) require 0.4.0 and a separate reader credential. Both are controlled demonstrations. Valid model output can still be wrong. Require human review.

两个读取示例均须隔离试用。混合示例的 12 批合成输入中仍有两批错误通过，不能直接驱动业务操作。

## Single-node examples · 单节点示例

| Workflow | Setup and expected result |
| --- | --- |
| [Minimal](unified/minimal.yml) | Bind one allowed dataset. Start supplies content. Default strict creates only after complete bounded verification. |
| [Unattended](unified/best-effort.yml) | Explicit best_effort. Use a high-quality dataset and accept missed duplicates. Keep node and caller retries off. Save status and result. |
| [External evidence](unified/external-file.yml) | Select a retrieval dataset and export_only. The file contains the supplied text. The extractor reads files. Empty evidence cannot establish a gap. |

单库绑定已保存的凭证，输入 content 即可。多库另传 dataset_id。无人值守示例允许有限漏查，先用 preview_only 检查。遇未决写入保留 operation_id，禁止自动重试。外部示例按 always_export 导出输入正文，使用前重新绑定检索节点。文件生成不会更新外部知识库。签名链接持有者可能跨工作区访问，请勿转发。详见[工具契约](../docs/contract.md)。

## Legacy workflows · 兼容流程

Use a disposable, initialized internal Classic library. Import one YAML at a time. Review DSL conversion warnings. Select the saved Knowledge Enrichment credential in every tool node. Check Start variables, end outputs and retry settings. The basic and retrieval examples use the native template node and need Dify Sandbox. The examples have no embedded credential or knowledge base ID.

| Example | Inputs and bindings | Expected path |
| --- | --- | --- |
| [Basic write](basic-workflow.yml) | Start supplies dataset_id, name and text. Write Text supplies batch and document_id to Get Indexing Status. | Only created with a batch reaches indexing. Return write_result and index_result. Otherwise read review_write_result. |
| [Retrieval then write](dynamic-workflow.yml) | Choose a high-quality dataset and its embedding model in the retrieval node. Use that same dataset UUID in Start. Query text is capped at 250 characters. | A hit returns matches. Empty results proceed to the basic write path. Wait for indexing and confirm visibility before repeating. |
| [Exact preflight](exact-duplicate-workflow.yml) | Bind the same dataset_id and text to Check Duplicate and Write Text. Match mode defaults to normalized. | not_found enters the write path. duplicate returns skip_check_result. inconclusive and rejected return hold_check_result. An uncertain write or missing batch returns review_write_result. |

The retrieval demonstration uses top 3 and a 0.99 threshold with the weighted-score option, vector weight 1 and keyword weight 0. No separate reranker is used. Re-select the dataset and embedding settings after import. The high threshold is only for a synthetic repeat test. A missed retrieval can create another document. Prefer exact preflight for identical originals. Neither sequence serializes concurrent runs.

## 兼容流程复现步骤

1. 先准备测试库和 Provider。导入可能提示 DSL 版本或依赖警告。检查所有节点，逐个选择已保存的凭证，禁止写入重试。开始节点输入库 UUID、标题和正文。基础和检索示例需要 Dify Sandbox 渲染回执。
2. 基础示例用同一标题写两次不同正文，核对不同的 stored_name 和 document_id。仅 created 且批次非空进入查询。查询只执行一次，ok 仍要看 indexing_status。
3. 检索示例另选高质量知识库及对应向量模型，开始节点使用相同库。正文最多 250 字符。示例取前三条，阈值 0.99，向量权重 1，关键词权重 0，关闭独立重排。阈值仅用于合成演示。索引未完成或漏召回都可能再次写入。先等 completed 并确认实际可检索，再运行同一输入核对 matches 中的文档 ID。
4. 精确示例使用不超过 12 篇且全部为可验证 TXT 的库。首次输入一段新的正文，第二次只修改标题，检查 skip_check_result 的原件 ID。改用 13 篇未命中库，应走 hold_check_result。命中文档可能已经禁用或归档。
5. 遇到 unknown 或空批次，保留 review_write_result。按 stored_name、operation_id 和已有 document_id 人工核对，禁止自动再写。导入新版示例时更新下游映射。跳过、预检审核、写入审核分支分别带 skip_、hold_、review_ 前缀，正常路径不变。

## Native screenshots · 原生环境截图

Captures use synthetic accounts and exclude workspace identifiers and credential suffixes. The graph shows the exact preflight paths.

![Dify 1.21.0 exact preflight](../docs/images/flow121.png)

| Native UI | Preflight | Write | Index | Graph |
| --- | --- | --- | --- | --- |
| 1.21.0 English | [Check](../docs/images/check121.png) | [Write](../docs/images/write121.png) | [Index](../docs/images/index121.png) | [Flow](../docs/images/flow121.png) |
| 1.15.0 中文 | [查重](../docs/images/check115.png) | [写入](../docs/images/write115.png) | [索引](../docs/images/index115.png) | [整图](../docs/images/flow115.png) |
