# Dify 知识补充

[English](../README.md) · [隐私说明](../PRIVACY.md) · [第三方声明](../THIRD_PARTY_NOTICES.md)

在 Workflow 中可靠新增一篇文档，写入前可按原件精确查重，写入后可追踪索引。v0.3.1 面向自托管 Dify 1.15.0、1.21.0 已初始化的内部 Classic 知识库。其他版本、Cloud、外部知识库直接写入和 Pipeline 不在验证范围内。普通模式无需生成式模型或独立存储。

插件身份为 `brouselee/knowledge-enrichment:0.3.1`。[源码仓库](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment)。仅支持上述两版单节点 Linux amd64 全新安装和受控替换。仅导出时也要限制签名链接、执行历史和文件接收者的访问权限。最低版本 1.15.0 是安装下限。未验收中间版本、Cloud、arm64 和集群。

安装与使用问题请联系维护者 [2468436218@qq.com](mailto:2468436218@qq.com)。安全问题请通过 [GitHub 私密报告](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/security/advisories/new) 提交。请勿附上密钥、签名链接或私人文档。

## 知识自动补充 · v0.3.1

Start → 知识自动补充 → End。输入文本、Markdown 文本或单个原生 UTF-8 TXT，正文上限 1 MiB。读取文件需设置可信 Dify 文件源 files_origin。内部档案按下文配置，单库可省略 UUID，多库必须指定。仅导出选择 export_only，知识库地址、密钥、允许列表和来源密钥留空，跳过下面第 2、3 步。

默认 strict 只允许完整观测后新增。超过 12 篇时，严格策略未命中转审核。显式选择 best_effort 可在高质量 Classic 库无人值守新增。主工具采用混合、全文和向量检索，最多精验 6 份原件。历史、改名、无标记、禁用或归档文档可能漏查并产生副本。经济索引大库返回 insufficient_evidence，高质量库需可用的嵌入配置。统一结果版本为 1.1，混合候选查询完成后附 evidence.methods。必要检索失败、入围原件不可读、漂移、预算耗尽或已知同源修订均阻断新增。已停用 candidate_based，保存过此选项的实验流程也会被拒绝，请重新选择策略。preview_only 只读。来源追踪需按租户设置至少 32 位随机 source_secret，手工改名或换密钥可能导致关联丢失。遇 write_unknown 请传 pending_operation_id 核对，禁止重试。重新执行或并发调用仍可能重复。

文件导出可选 TXT、Markdown 或 JSON。文件和结构化数据各自序列化后不超过 1 MiB。原生检索空数组无法证明成功，gap_only 暂返回待审，review_draft 可显式生成待审稿。导出不会更新外部知识库。持有效签名链接者可能跨工作区下载文件，请限制分发和有效期。

索引等待窗口到期且仍未完成时返回 indexing_pending，查询异常时返回 partial_success。两者均保留已创建回执。未决核对返回 insufficient_evidence 时继续保留原操作号，禁止重发。0.3.1 沿用 0.3.0 的工具接口与示例。详见[工具契约](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/blob/v0.3.0/docs/contract.md)、[结果结构](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/blob/v0.3.0/docs/result.schema.json)和[六个示例](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment/blob/v0.3.0/examples/README.md)。

## 混合文档知识库

建议使用只保存 UTF-8 TXT 原件的专用 Classic 库。可以输入带 Markdown 语法的**文本**。以 .md、PDF 或 DOCX 文件保存的原件即使已完成分段索引，也无法按 TXT 原件核验。

| 知识库或工具 | 预期行为 |
| --- | --- |
| 两种索引方式，至多 12 篇 | 主工具要求完整核验。即使某篇 TXT 命中，只要另有不支持的原件，仍可能返回 insufficient_evidence。best_effort 和 preview_only 也适用。 |
| 经济型，超过 12 篇 | 主工具返回 insufficient_evidence，不新增。 |
| 高质量，超过 12 篇 | 不支持的原件入围即阻断新增。如果六份入围原件均为可核验的 TXT，其他检查也通过，best_effort 在未命中时仍可能新增。未入围的文件可能重复。strict 未命中转审核。 |
| check_duplicate | 覆盖不完整时，已验证的命中可返回 duplicate。未命中则返回 inconclusive。 |
| write_text | 直接新增，可能重复。核验不完整时禁止自动转入此工具。 |

先判断 status，再看匹配 ID。遇到 insufficient_evidence、inconclusive 或 review_required 转人工审核。主工具查看 result.errors，旧查重工具查看 coverage。不要用重试写入来弥补证据缺口。

## 安装与配置

1. 保持验签开启。强制验签的宿主会拒绝 GitHub 未签名包，校验哈希不能替代签名。若从插件页本地安装，请核对哈希和签名者，使用宿主信任的密钥签发的包。个人测试签名仅用于隔离实验。若选择 Marketplace 安装，请等对应版本上架后再核对发布者与版本。
2. 创建内部 Classic 库，若尚无索引方式或文档形式，先在 Dify 加入一篇测试文档。到知识库 API 访问页创建最小权限密钥。
3. 配置 Provider 的 `api_base_url`，如 `https://knowledge.example.org/v1`。确认插件运行环境可达，只在 `api_key` 输入密钥。`allowed_dataset_ids` 填一个或多个 UUID，用空白或逗号分隔，保存时逐库只读校验。HTTPS 默认验证证书。`allow_insecure_http=yes` 会让密钥和正文以明文传输，只限隔离测试。`request_timeout` 为各 I/O 阶段超时，1 至 10 秒，默认 8 秒。
4. 从源码 examples 目录导入 YAML。每个工具节点重选凭证，关闭写入重试。先用合成数据调试，发布 Workflow 前核对目标和成员执行权限。

## 升级与恢复

不支持本地直接原位升级。仅上传安装可能保留旧版。支持受控卸载重装。暂停写入，备份旧包、流程和凭证恢复信息。受控卸载，确认旧安装记录消失且原标识出现 `local runtime stopped` 后再装。快速重装可能撞上宿主运行时清理，任务成功时仍可能没有实例。核对活动包标识、四项工具、实例就绪及凭证。用已完成批次只读查询，核实文档 ID 和 completed。禁止反复写入探测。1.15.0 若仍无实例，在旧运行时停止后移除残留登记并受控重装一次。无需例行重启 daemon。未恢复就暂停放行。

仅在相同插件身份下观察到凭证保留。作者变更会改变插件身份，按新装处理。重新配置凭证、选择工具和变量绑定，调试后再发布。无跨身份无损升级承诺。

## 变量和回执

| 工具 | 绑定 | 后续处理 |
| --- | --- | --- |
| check_duplicate | dataset_id、text、可选 match_mode | 仅 not_found 放行。duplicate 跳过，并检查命中文档是否可检索。inconclusive 或 rejected 转审核。 |
| write_text | dataset_id、name、text | 直接写入，不自动查重。每次最多一次创建请求。实际名称含随机操作 UUID，同名新增相互独立。保存 result。 |
| get_indexing_status | dataset_id、batch、可选 document_id | 仅 created 且有批次时查询。ok 表示查询成功，索引可能仍在等待或已失败，另看 indexing_status。 |

以上三个兼容工具均提供结构化 result。正文上限 1 MiB UTF-8。示例涵盖基础写入、检索为空后补充和精确预检后写入。检索示例需重选与开始节点相同的库。检索结果受召回配置和阈值影响。

## 判断边界与排障

- raw 对 UTF-8 字节做 SHA-256。默认 normalized 使用 nfc-lf-v1，将 CRLF 和 CR 统一为 LF 并执行 NFC，保留空白、大小写和标点。只核验单文件 UTF-8 TXT 原件。手工编辑的分段可能与原件不同。
- 两轮列表各最多 3 页，每页 4 篇。只读 ZIP 导出最多 12 份，合计至多 19 次请求，扫描预算 12 秒。禁用、归档、未完成索引的原件也可能命中。not_found 只覆盖本次两轮一致且可核验的观测。覆盖不全、来源不支持或列表变化且无法确认时检查 coverage 和 inconclusive。
- created 后索引异步执行。unknown 时保留 operation_id 与 stored_name，先核对实际文档，切勿自动重试。插件仅做有限只读核对。恢复确认但缺少 batch 时按 document_id 查详情。rejected 时检查参数、允许库和连接。
- 并发预检可能都放行。不保证原子查重或严格幂等，不做语义去重、冲突识别、大库全量扫描、自动覆盖或删除。
- 安装失败检查签名信任，鉴权失败检查密钥权限、允许清单和插件网络。升级前保留旧包和 Workflow 导出，重装后核对凭证、变量和工具绑定，再调试发布。

源码内详见 docs/compatibility.md、docs/development.md、docs/architecture.md、examples/README.md 和 SECURITY.md。

Copyright 2026 brouselee · [Apache-2.0](../LICENSE) · [声明](../NOTICE)
