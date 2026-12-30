# 知识自动补充 · 普通模式契约 1.1

启用 txt_markdown 时，列表、详情、附件元数据必须符合受支持的扩展名与 MIME 配对。MD 为 md 与 text/markdown，附件响应允许对应媒体类型或 application/octet-stream。MD 保留 BOM。默认 TXT 规则见下文。元数据不支持时不将缺失证据当作未命中。

v0.4.0 保留本契约及原有四工具。独立的 [read_document](read-document.md) 使用专用 prompt_reader 档案及回执 1.0，禁止该档案写入或导出文件。请勿用下方普通模式 Schema 验证读取结果。

适用工具 `enrich_knowledge`，Provider `brouselee/knowledge-enrichment/knowledge-enrichment`。面板只提供普通模式，`form: llm` 是 Dify 工具的变量参数声明。插件不会调用生成式模型。高质量知识库的向量召回依赖该库自己的嵌入配置。

## 配置和日常使用

1. 在同一插件内建立有业务名称的凭证。内部写入选择 `knowledge`（旧凭证缺省值），填写 `api_base_url`、`api_key` 和用空格或逗号分隔的 `allowed_dataset_ids`。单库示例可命名为“值班手册”。多库须给节点传明确 UUID，允许绑定 Start 变量。每次调用重新校验白名单和库配置，不枚举其他库。
2. 仅导出选择 `export_only`，留空 Knowledge 地址、Key、白名单和来源密钥。若要读附件，单独填写 `files_origin`，如 `https://files.example.org`，不含路径或查询，去除配置首尾空白并规范主机名。默认 HTTPS，测试内网显式允许 HTTP。Knowledge 请求超时 `request_timeout` 为 1–10 秒，默认 8 秒，服从更短的阶段期限。
3. 导入 `examples/unified/minimal.yml`，配置本工作区凭证，关闭自动重试。Start 的 content → 知识自动补充 → End。先以 `preview_only` 核查目标，日常新增保留默认 `strict`。库较大时未命中进入审核，不要求另加条件、循环或代码节点。
4. 若允许有限漏查，可在单个高质量知识库使用 `examples/unified/best-effort.yml`。该流程已明确选择 best_effort，请先用合成正文确认目标，保存结果并关闭外层与节点重试。旧实验参数 candidate_based 在所有输出路径均被拒绝，迁移时须明确重选。
5. 导入 `examples/unified/external-file.yml`，选择本地已配置的外部知识库和仅导出凭证。Start 正文同时用于检索和导出。Knowledge Retrieval.result → evidence，files → Document Extractor → End.extracted。示例输出提供的正文。模板已移除环境绑定，导入警告需检查，保存草稿后发布。本地验收通过原生接口绑定后运行。

## 五层及复用

| 层 | 实现 | 职责 |
|---|---|---|
| Input Adapter | tools/enrich_knowledge.py、core/adapters.py | 凭证和输入预检、限长 TXT 与可选 MD、外部证据分类 |
| Knowledge Processing | core/fingerprint.py、core/adapters.py | 原始 UTF-8、SHA-256、来源 HMAC、标题处理 |
| Retrieval & Verification | core/mixed.py、adaptive.py、duplicate.py、archive.py、client.py | 观测列表、分段检索、原件 ZIP、身份快照、计量 |
| Knowledge Policy Engine | core/enrichment.py 的 decide、internal、run | 从证据得出决定，写前再检查，区分未决和已创建 |
| Output Adapter | core/service.py、adapters.py、tools/enrich_knowledge.py | 复用可靠写入与索引查询、文件和 JSON、SDK 消息 |

旧三个工具的节点名称、参数、返回值保留。旧 `write_text` 直接写入，不自动查重，使用 UUID 前置命名，旧 `check_duplicate` 缺省仍为 normalized，主工具采用 raw。保留旧流程即可继续用。迁移时替换为主节点并重新映射 End，不要同时保留两个写入节点。旧库不批量改名。单插件运行无新增数据库、后端、代理或模型服务。

## 参数

| 名称 | 类型及缺省 | 规则 |
|---|---|---|
| content | string | 非空 UTF-8，文本或 Markdown 原文，与 attachment 二选一 |
| original_formats | select，txt_only | txt_markdown 同时扩展附件与原件查重。新建仍使用 create-by-text |
| attachment | file | 一个 Dify 原生 TXT 或显式启用的 MD，本地上传 |
| output | select，internal | internal、export_document、export_data 互斥 |
| dataset_id | string | 仅 internal，白名单恰好一项时可省略 |
| title | string，Knowledge note | 内部逻辑标题，最多 1024 UTF-8 字节，物理名称另限长 |
| policy | select，strict | strict、best_effort、preview_only，仅作用于内部查重 |
| wait_seconds | string，0 | 内部索引轮询，0–10 秒整数。正常到期时未完成返回 indexing_pending，查询失败返回 partial_success |
| source_id | string | 可选稳定来源，最长 256 字符，使用时须有来源密钥 |
| pending_operation_id | string | 上次未决 UUID，只查首批名称候选，阻止本次写入。查询异常或数据结构错误时返回 insufficient_evidence，write.status 为 prior_unknown。本次未写入，前次结果仍未决 |
| evidence | any | 可选原生外部检索 result，只参与外部证据分类 |
| format | select，txt | export_document 支持 txt、md。export_data 固定 JSON |
| export_policy | select，always_export | always_export、gap_only、review_draft |

工作模式固定为 normal，不开放模型或智能写入选项。资源上限固定。只读预览与导出可分别使用。源、目标和操作身份互相独立。

## 自适应查重与决策

- 初始获取 12 条列表及总数，核验分页与单页身份。内部只支持经典 vendor 库，economy 或 high_quality，text_model 或 hierarchical_model。拒绝 pipeline、QA、自动摘要和不受支持的配置。
- 总数 ≤12 时沿用原来每页 4 项、最多 3 页、两次列表一致、逐件 ZIP 的完整观测。额外对照入口列表中的名称和文件身份。以真实原件 raw SHA-256 比较。完整仅指这个时间窗口的可见原件，错误或超时一律阻断。
- 超过 12 篇仅支持 high_quality。经济型大库停止新增，返回 insufficient_evidence 与 unsupported_retrieval。高质量库须有可用嵌入模型和提供方。已知操作 UUID 的只读定位无需可用嵌入。
- 只对查询副本去首尾空白。取最多 24,000 字符做局部统计。较短文本用句段、低频词和高信息窗口，超过此长度分别从首、中、尾各取 8,000 字符，独立选择约 100 字符窗口，按输入内只出现一次的六字符片段数评分。空白中段由首部补位。不能覆盖所有差异，尤其是区间间隙。每次最多三条查询，每条不超过 200 字符，依次 hybrid_search、full_text_search、semantic_search，Top K 4，短输入可以在三种方法中复用。关闭宿主重排和分数阈值。
- 按 document_id 去重。先保留指纹、来源和首屏未完成索引项。对每个返回片段前 4,096 字符与输入稀有片段取交集，按文档取最大分，平分按各窗口名次倒数之和排序，再补最近项。定位截断、指纹或来源关键字与已见名称不一致、必验并集超过 6 时停止。无独立索引或持久映射。改名、无标记历史、未索引、已禁用、归档、并发变化均可能造成漏判。
- 大库逐件查详情、取单文档 ZIP、再查详情。校验文件 ID、格式、大小、文档名、启用及归档状态、原始字节。索引进度和更新时间可随 Worker 推进，以第二次详情中的索引状态判断可用性。ZIP 复用单成员、大小、结构、压缩比和完整性检查。普通异文不会单独阻断显式候选策略。相似度、标题及摘要均不能确认重复。
- 先处理未决操作、权限、读取失败、漂移与超限。可靠核验后，同源异文转审核。相同原件存在且至少一份已完成索引、启用且未归档时跳过，否则转审核。无命中时 preview_only 只返回观测事实，strict 仅在完整核验后可新增，best_effort 在小库同样要求完整观测，在大库须有三种方法成功返回、六个不同入围 ID 全部精验且全部已知来源覆盖，才可新增。候选未命中不能证明全库无重复。
- 首次库详情计数须与列表总数一致。创建前复查库类型、索引方式、嵌入模型及提供方、文档数。每次运行最多发一次创建 POST。响应不确定时按完整物理名称和操作标识查找，核对唯一详情和原件，无法确认则停止。调用方保存未决 UUID 和输入，复核原件后再决定是否另行发起。自动重试、并发新增、等量替换或调用者遗漏未决标识都可能产生副本。没有跨执行幂等日志或锁。

## 命名与来源

`<清理后的标题> h<摘要前24位> [s<来源摘要前24位>] ke-<完整UUID>`。标题 NFC 规范化，替换控制符和不安全字符，按剩余字符空间截断，总长 ≤200。正文摘要取输入 UTF-8 的 SHA-256。文件去 UTF-8 BOM 后作为正文。operation_id 是每次写入操作的 UUID，document_id 来自 Dify。

无来源不生成标记。给出来源时按 `HMAC-SHA256(source_secret, dataset_id + NUL + source_id)` 生成标记。每个租户应独立配置至少 32 字符的随机密钥，禁止跨租户共用。插件不回传原始来源。名称仍可暴露同库关联和可猜测正文摘要，HMAC 标记也可能被复制。密钥轮换、手工改名或删掉标记会切断定位。此轮不追加元数据写入。

## 文件、证据与预算

| 能力 | 范围 |
|---|---|
| Text、Markdown | 保留正文，不解析 HTML 或执行内容。要求非空、无 NUL |
| Dify TXT | 校验 SDK File、文件名、扩展、text/plain、声明大小、精确 origin、预览 UUID 路径、timestamp/nonce/sign 结构。由 Dify 校验签名有效性。独立客户端禁重定向、禁环境代理，不发送 Knowledge Key。5 秒，16 KiB 流式读，核对 MIME、长度、实际字节、UTF-8 |
| 文件输出 | SDK create_blob_message，supplement.txt 为 text/plain，.md 为 text/markdown，.json 为 application/json。草稿使用 review-draft 前缀 |
| JSON | 仅输出结构化 data 和相同 JSON 文件。独立 JSON 输入、原生 MD File 均未开放 |
| 其他 | URL、Base64、Office、PDF、多模态均不支持。主工具不直接调用 create-by-file |

正文、原文件、JSON 序列化字节和导出文件各 ≤1 MiB。JSON 包装和转义也占预算。宿主上传限额与插件处理限额独立。原生附件读取验证下载端返回的签名授权，无法据此证明租户归属。有效的签名下载地址是临时访问凭证，持链接者可能跨工作区下载，不能保证强租户隔离。限制有效期和分发范围，避免在日志、公开页面或长期记录中保留链接。

外部 `result` 未提供为 not_provided，最多 16 条且各项为外部类型并有非空正文时为 hit。空数组、格式错误或证据缺失为 incomplete。只有独立可信执行信号才可区分 empty 和 failed，目前只有分类器离线验证，未给用户开放可伪造的信号。无论正文、metadata 或模型输出声称什么，均不作为审批，不跟随链接，不用外部 ID 下载内部原件。always_export 输出用户正文并在 result 记录证据，gap_only 当前转审核且无文件，review_draft 明确生成待审稿。导出不调用内部知识库，不更新外部系统。

| 范围 | 计量 |
|---|---|
| 大库检查 | ≤24 次，12 秒，≤6 个原件，ZIP 合计 4 MiB，响应合计 8 MiB |
| 小库检查 | ≤24 次，12 秒，≤12 个原件，响应合计 20 MiB，预算耗尽、漂移或请求超时立即中止，发包前拒绝的请求不计次 |
| 单个 ZIP | ≤1 MiB + 64 KiB，解压后 ≤1 MiB |
| 节点 | 32 次、30 秒，包含原生附件请求和插件内部网络调用。阶段计时受总期限约束。创建前已用 ≤27 次且剩余 ≥10 秒，POST 最长 5 秒。预留资源仍不足以完成核对时返回未知 |

计量从工具开始至结果构造，宿主排队、SDK 传送文件、上游检索节点和用户下载不计入。单次限时、总量和响应计数同时生效。默认 TLS，禁止跟随重定向。

## 返回值

主工具使用 1.1，成功完成三路候选检索时新增 evidence.methods，顺序对应 channels.native，策略枚举更新。使用封闭 Schema 的调用方应同步更新。v0.2.0 的三个独立工具不使用此 Schema。

`status`、`message`、`result`、`data` 由工具变量输出，`files` 是 Dify 原生文件数组。前两者等于 result 中的同名字段。无文件时 files 为空，无 JSON 时 data 为 `{}`。JSON 的 data 包含 `content`、`evidence`、`review_draft`、`knowledge_written=false`。避免在日志中记录正文、敏感标题和宿主 files 的签名地址。

[result 机器契约](result.schema.json) 规定必填字段与可选分支。`schema_version=1.1`。identity 含 title、stored_name、dataset_id、document_id、operation_id、content_hash、source_marker，未产生的值为 null。evidence 记录 scope、complete、checked、匹配与来源 ID、active、revision、upstream，按路径附加 total、methods、channels、候选池、入围和已验 ID 或未决操作候选。decision 的 policy、basis、intent、action 记录决策，action=create 仅表示意图。执行结果以 status、knowledge_written 及 write.status 为准。write 可带 batch 和 reconciled，恢复时可能无批次。index.status 为实际索引状态或 unknown、not_requested。export 记录状态、文件名、MIME 和字节。usage 中 requests 含附件请求，response_bytes 和 zip_bytes 计 Knowledge 响应及其 ZIP 子集，file_bytes 单计附件，check_* 为检查阶段，elapsed_ms 为工具耗时。errors 是错误码数组，恢复成功也可保留先前错误。

| status | knowledge_written | 含义 |
|---|---|---|
| duplicate_skipped | false | 可用原件相同，跳过 |
| candidate_no_match | false | 预览在所示范围未命中 |
| review_required | false | 覆盖有限、修订、不可用副本、上次未决或导出待审，另看 export |
| created | true | 创建已确认，另看 index |
| indexing_pending | true | 已创建，索引尚未完成 |
| indexing_failed | true | 已创建，索引失败，修复索引时不要再次创建 |
| document_generated | false | TXT 或 Markdown 文件已生成 |
| data_generated | false | JSON 数据和文件已生成 |
| insufficient_evidence | false | 观测、原件或预算不足，未写入 |
| write_unknown | null | 本次 POST 可能已生效，禁止直接重发 |
| partial_success | true | 已确认创建，后续步骤异常，保留回执 |
| rejected | false | 参数、权限、目标或创建请求被拒绝 |
