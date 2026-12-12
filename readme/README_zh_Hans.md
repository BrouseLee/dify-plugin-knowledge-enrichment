# Dify 知识补充

[English](../README.md) · [隐私说明](../PRIVACY.md) · [第三方声明](../THIRD_PARTY_NOTICES.md)

在 Workflow 中可靠新增一篇文档，写入前可按原件精确查重，写入后可追踪索引。v0.2.0 本地候选面向自托管 Dify 1.15.0、1.21.0 已初始化的内部 Classic 知识库。其他版本、Cloud、外部知识库和 Pipeline 不在验证范围内。插件只调用 Knowledge Service API，无需 LLM 或独立存储。

插件身份为 `brouselee/knowledge-enrichment:0.2.0`。[源码仓库](https://github.com/BrouseLee/dify-plugin-knowledge-enrichment) 为计划公开地址。仅支持上述两版单节点 Linux amd64 全新安装。最低版本 1.15.0 是安装下限。未验收中间版本、Cloud、arm64 和集群。

## 安装与配置

1. 单独核对包哈希与可信公钥指纹。保持 daemon 签名校验开启，从插件页选择本地文件安装。个人验收签名仅供隔离测试环境信任，未经 Marketplace 官方签名。
2. 创建内部 Classic 库，若尚无索引方式或文档形式，先在 Dify 加入一篇测试文档。到知识库 API 访问页创建最小权限密钥。
3. 配置 Provider 的 `api_base_url`，如 `https://knowledge.example.org/v1`。确认插件运行环境可达，只在 `api_key` 输入密钥。`allowed_dataset_ids` 填一个或多个 UUID，用空白或逗号分隔，保存时逐库只读校验。HTTPS 默认验证证书。`allow_insecure_http=yes` 会让密钥和正文以明文传输，只限隔离测试。`request_timeout` 为各 I/O 阶段超时，1 至 10 秒，默认 8 秒。
4. 从源码 examples 目录导入 YAML。每个工具节点重选凭证，关闭写入重试。先用合成数据调试，发布 Workflow 前核对目标和成员执行权限。

## 升级与恢复

不支持本地直接原位升级。仅上传安装可能保留旧版。支持受控卸载重装。暂停写入，备份旧包、流程和凭证恢复信息。受控卸载，确认旧安装记录消失且原标识出现 `local runtime stopped` 后再装。快速重装可能撞上宿主运行时清理，任务成功时仍可能没有实例。核对活动包标识、三项工具、实例就绪及凭证。用已完成批次只读查询，核实文档 ID 和 completed。禁止反复写入探测。1.15.0 若仍无实例，在旧运行时停止后移除残留登记并受控重装一次。无需例行重启 daemon。未恢复就暂停放行。

仅在相同插件身份下观察到凭证保留。作者变更会改变插件身份，按新装处理。重新配置凭证、选择工具和变量绑定，调试后再发布。无跨身份无损升级承诺。

## 变量和回执

| 工具 | 绑定 | 后续处理 |
| --- | --- | --- |
| check_duplicate | dataset_id、text、可选 match_mode | 仅 not_found 放行。duplicate 跳过，并检查命中文档是否可检索。inconclusive 或 rejected 转审核。 |
| write_text | dataset_id、name、text | 每次最多一次创建请求。实际名称含随机操作 UUID，同名新增相互独立。保存 result。 |
| get_indexing_status | dataset_id、batch、可选 document_id | 仅 created 且有批次时查询。ok 表示查询成功，索引可能仍在等待或已失败，另看 indexing_status。 |

三个工具均提供结构化 result。正文上限 1 MiB UTF-8。示例涵盖基础写入、检索为空后补充和精确预检后写入。检索示例需重选与开始节点相同的库。检索结果受召回配置和阈值影响。

## 判断边界与排障

- raw 对 UTF-8 字节做 SHA-256。默认 normalized 使用 nfc-lf-v1，将 CRLF 和 CR 统一为 LF 并执行 NFC，保留空白、大小写和标点。只核验单文件 UTF-8 TXT 原件。手工编辑的分段可能与原件不同。
- 两轮列表各最多 3 页，每页 4 篇。只读 ZIP 导出最多 12 份，合计至多 19 次请求，扫描预算 12 秒。禁用、归档、未完成索引的原件也可能命中。not_found 只覆盖本次两轮一致且可核验的观测。覆盖不全、来源不支持或列表变化且无法确认时检查 coverage 和 inconclusive。
- created 后索引异步执行。unknown 时保留 operation_id 与 stored_name，先核对实际文档，切勿自动重试。插件仅做有限只读核对。恢复确认但缺少 batch 时按 document_id 查详情。rejected 时检查参数、允许库和连接。
- 并发预检可能都放行。不保证原子查重或严格幂等，不做语义去重、冲突识别、大库全量扫描、自动覆盖或删除。
- 安装失败检查签名信任，鉴权失败检查密钥权限、允许清单和插件网络。升级前保留旧包和 Workflow 导出，重装后核对凭证、变量和工具绑定，再调试发布。

源码内详见 docs/compatibility.md、docs/development.md、docs/architecture.md、examples/README.md 和 SECURITY.md。

Copyright 2026 brouselee · [Apache-2.0](../LICENSE) · [声明](../NOTICE)
