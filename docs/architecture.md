# 架构与写入契约

## 调用链

`manifest.yaml` → `provider/knowledge-enrichment.yaml` → 工具 YAML 和对应 Python 入口 → `core/config.py`、`core/service.py` → `core/client.py` → Dify Classic Knowledge API。核心模块不依赖 Dify SDK。`core/errors.py` 提供固定的双语错误码和消息。插件使用 Dify 自带的存储与索引队列。

| Provider 字段 | 行为 |
| --- | --- |
| `api_base_url`（必填） | 使用管理员配置的固定 Service API 根地址，补齐缺失的 `/v1`。拒绝用户信息、查询、片段和不安全路径。 |
| `api_key`（敏感、必填） | Dify `secret-input` 凭证，仅用于发往配置目标的 Bearer 认证。 |
| `allowed_dataset_ids`（必填） | 一个或多个 UUID，以逗号或空白分隔。规范化并去重。保存时逐库执行详情 GET，调用时再次校验目标范围，Dify 仍执行最终鉴权。 |
| `request_timeout`（可选） | 1 至 10 秒整数，默认 8 秒。连接上限取配置值与 3 秒中的较小值，读写阶段使用配置值。 |
| `allow_insecure_http`（可选） | 默认 `no`，启用 HTTPS 证书校验。可信内网部署可显式选择 `yes`。 |

HTTPX 客户端不使用环境代理、不跟随重定向、重试次数为 0。详情、列表和批次使用 GET，原件只读导出使用 POST。JSON 响应最多 2 MiB，ZIP 另有限制。异常消息采用固定文本，不透传上游错误体、认证凭证或完整正文。

## 工具输入输出

写入和索引查询均声明 SDK 输出变量 `status`、`indexing_status`、`batch`、`document_id`（字符串）和 `result`（对象）。缺少值时，独立字符串变量为 `""`，`result` 中的对应字段为 JSON `null`。Workflow 可直接用独立变量连接 IF/ELSE 和索引工具，在结束节点输出完整对象。

### `write_text`

| 输入 | 约束 |
| --- | --- |
| `dataset_id` | 必填，允许范围内的知识库 UUID。 |
| `name` | 必填，可绑定变量的有效 UTF-8 文档逻辑名称。 |
| `text` | 必填，可绑定变量的非空白 UTF-8 正文，最大 1 MiB。按原文提交。 |

`result` 包含 `status`、`operation_id`、`dataset_id`、`name`、`stored_name`、`document_id`、`batch`、`indexing_status`、`message`、`error_code` 和布尔值 `reconciled`。未取得或未验证的字段为 `null`。必要字段缺失的上游回执会进入核对。

调用先获取库详情，显式沿用已配置的 `indexing_technique` 与 `doc_form`，省略 `process_rule`，让 Dify 按其现有分段规则处理。预检拒绝外部库、有 Pipeline 配置的库，以及索引方式或文档形态缺失的库。创建只用 `POST /datasets/{id}/document/create-by-text`。

物理文档名为 `ke-<UUIDv4>--<整理后的标题>`。标题按 NFC 规范化，换掉文件名特殊字符、控制字符和格式控制字符，整名截到 200 个 Unicode 字符。随机 UUID 前缀完整保留。有效逻辑原名保存在 `name`。空或不可用标题在发送 HTTP 前拒绝。两版源码显示同名上传型文档仍可能被 Dify 更新，随机命名用于降低概率，服务端仍没有原子仅新增或严格幂等约束。

| 写入状态 | 证据与后续处理 |
| --- | --- |
| `created` | 正常应答包含匹配的物理名、有效文档 UUID 和批次，或只读核对确认了文档。随后独立检查索引。 |
| `rejected` | 参数校验、预检失败，或者客户端能判定没有发送 POST，比如连接阶段超时或失败。 |
| `unknown` | POST 可能已送达。包括读取或发送阶段超时、断连、重定向、HTTP 错误、非 JSON 或损坏的成功回执。保留操作 UUID 与物理名，暂停新的写入。 |

结果未知时用操作 UUID 搜索，同一次调用最多查 3 页，每页 50 条。插件核对分页和记录完整性，按物理名精确匹配，并在库内用单文档详情复核 UUID、名称、上传型来源和 API 创建标记。只有唯一可信匹配才恢复为 `created`、`reconciled=true`，原故障码留在 `error_code` 内，`batch` 为 `null`。未找到、多个候选、分页不完整或查询失败均保留 `unknown`。Plugin 不再发送创建请求。由于缺少可靠的服务端已提交及派发证据，本版保留 `dispatch_unknown` 作后续扩展。

### `get_indexing_status`

必填 `dataset_id` 和 `batch`，可选 `document_id`。工具只执行一次批次 GET，不等待索引完成。

`result` 对象包含查询 `status`、`dataset_id`、`batch`、`document_id`、`indexing_status`、`completed_segments`、`total_segments`、`documents`、`message` 和 `error_code`。每个 `documents` 元素含 `document_id`、`indexing_status`、`completed_segments`、`total_segments` 和安全的 `error` 提示。计数缺失时保留空值。多文档结果的顶层文档及状态字段为空，除非筛选后只有一条。可识别为机器状态的新增索引枚举会原样保留。

查询 `status` 的 `ok` 表示拿到了状态，文档可处于 `waiting`、`indexing`、`completed` 或 `error` 等状态。批次或指定文档找不到时返回 `not_found`，请求或解析异常返回 `error`。创建应答和索引查询可独立失败。

## 原生 Workflow 用法

正常写入和只读核对恢复均可能返回 `created`。当 `batch` 为空时，可在知识库文档列表按完整 `stored_name` 查询，或通过 `GET /v1/datasets/{dataset_id}/documents/{document_id}` 查看已确认文档的 `indexing_status`。查询仍受 Dify Key 范围控制。已配置插件的凭证访问由 Dify 工作区角色和凭证可见性决定。插件允许清单仅约束该插件发送的请求。

动态示例先检索目标库，再按检索结果是否为空决定是否新增。索引完成后，召回仍取决于检索方式、查询和阈值。为检索节点及写入使用同一目标库。[示例](../examples/README.md)

## Workflow 运行边界

关闭写节点的失败重试。独立运行、进程中止或 Workflow 外层重试仍可能发起新写入。操作标识只存在该次调用和 Dify 文档名中。若整次回执丢失，调用方可能未拿到操作 ID。Dify 详情中的索引状态可用于人工核对，文档列表和详情缺少可恢复的批次字段。

版本边界和原生验收见 [兼容性](compatibility.md)。

## 精确查重与只读写入预检

`check_duplicate(dataset_id, text, match_mode?)` 接受允许库 UUID、最长 1 MiB 的非空白 UTF-8 正文和 `raw` 或 `normalized`，缺省为 `normalized`。输入指纹为 SHA-256，原始模式使用 UTF-8 字节。规范模式 `nfc-lf-v1` 先将 CRLF 和 CR 统一成 LF，再应用 Unicode NFC。首尾空白、内部缩进、数字、标点、大小写、BOM 和 Markdown 结构均保留。

插件以公开列表定位目标库文档，读取官方单文档 ZIP 原始 TXT，再重新查询列表以复核文件身份。该唯一 POST 路由语义为只读。插件在固定 Provider 地址发请求，禁止重定向和自动重试。压缩包在内存中校验和读取。工具从已读取原文重新计算指纹，按实际支持的范围覆盖旧版插件、当前插件及其他来源的 UTF-8 TXT 文档。数据库中的自定义指纹元数据和文档名称均不参与判断。

| 状态 | 含义 |
| --- | --- |
| `duplicate` | 至少一个当前观测的原件有匹配指纹。找到确认匹配后仍可能是部分覆盖。 |
| `not_found` | 两次列表一致且所列原件均已核验，无匹配。仅覆盖本次一致观测的范围。 |
| `inconclusive` | 未得到可确认匹配，出现扫描上限、不可读原件、可检测的分页变化、超时或接口异常。 |
| `rejected` | 参数无效、库不在允许范围、库不适用或初始知识库鉴权失败。 |

SDK 独立输出 `status`、`fingerprint`、`normalization_version`、`match_mode`、`evidence_type`、`message`、`error_code` 为字符串，缺失时为空字符串。`matched_document_ids` 是字符串数组，`checked_documents` 是非负整数，`coverage` 和 `result` 是对象。证据类型为 `original_text_zip` 或 `none`。raw 的 `normalization_version` 为 `none`。

`result` 重复上述输出，缺失项用 null，并包含 `dataset_id`、`input_fingerprints.raw`、`input_fingerprints.normalized`、`matches` 和 `has_indexed_and_enabled_match`。每个匹配记录含 `document_id`、`verified_fingerprint`、`indexing_status`、`enabled`、`archived`。最后一个布尔值判断至少一份匹配是否已完成索引且启用、未归档。实际召回依然受检索方式、查询和阈值影响。失败、等待、禁用或已归档原件仍可证明正文相等。

`coverage` 报告库总数、列出和下载核验的范围、两轮页数、请求次数、耗时、上限与原因。重复 ID、总数变化、分页缺口或原文件 UUID 变化均可令结果不确定。扫描存在 12 秒时间预算、3 页、12 个原件与至多 19 次请求。12 MiB 是一次检查可能解压读取的正文总上限。

示例只在 `not_found` 执行写入，`duplicate` 跳过，`inconclusive` 或 `rejected` 交后续处理。写入返回 `created` 且具有批次时才查询索引。两个调用各自独立，并发可能都读到相同状态，随后分别新增。写入流程仍由调用方决定是否显式查重。

[知识库 API 兼容性](knowledge-api.md) · [查重示例](../examples/exact-duplicate-workflow.yml)

## 原件读取的信任边界

文件 UUID 来自同一列表记录的来源与上传信息，两者必须相同。单文档导出以请求中的文档 UUID 选择原件。Dify 的归档文件名可能没有扩展名，也可能经过改名。只接受非空扁平名称，最多 1,024 个 UTF-8 字节，拒绝目录、盘符、控制字符、路径分隔符和符号链接。文件名不承担身份证明。服务端仍须可信，恶意服务端可同时替换正文和元数据。

客户端要求 identity 编码，预查 Content-Length，并对实际流逐块限长。单次 ZIP 上限 1,114,112 字节。仅允许一份普通文件，中央目录最多 8 KiB，本地数据起点不超过 8 KiB。排除多卷、尾注、加密和额外条目。校验本地与中央名称、标志、压缩方法、CRC、长度、流结束和适用的数据描述符。支持 Stored 和 DEFLATE，限制 1,024 倍膨胀和 1 MiB 实际输出，解压探测最多多读 1 字节。UTF-8 严格解码后，允许列表记载字节数或旧版字符数。异常原件不能提供肯定或完整否定证据。

只在内存处理，逐篇比较。数据量限制不等同于进程 RSS。解析、归一化、SDK 及缓冲区都另占内存。扫描在 SDK 协作式超时之外，还按单调时钟收紧网络超时，在分块和终点检查预算。同步 CPU 工作和进程调度可能使实际返回稍晚。超时放弃匹配。写入与核对采用单请求连接及读写阶段超时，12 秒只适用于查重。核对最多读取三页，每页 50 条，再查一次文档详情。
