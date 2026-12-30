# Classic 知识库 API 兼容性

This build targets CE 1.21.0. Earlier 1.15.0 observations are historical. See [original formats](original-formats.md) for opt-in Markdown checks and the default TXT limits.

v0.4.0 的 [read_document](read-document.md) 使用单库元数据、两次文档详情与单篇 ZIP 导出，限定绑定的 Classic 自动分段 TXT。下表还记录了其他工具和历史 API 调研的能力。读工具不接受自定义分段或原生 Markdown 文件。

在隔离的 Dify 1.21.0 与 1.15.0 上创建合成样本。1.21.0 使用逐库 Key，1.15.0 使用工作区 Key。预览、ZIP、列表和自定义元数据均通过 Service API 验证。

| 方案 | 1.21.0 实测 | 1.15.0 实测 | 决策 |
| --- | --- | --- | --- |
| A. 签名原文下载 | 文本创建、自动和自定义分段样本均完整返回 46 个 UTF-8 字节。上传 TXT 返回 31 字节。 | 文本创建的两种样本均只返回 39 字节，恰好为字符数。附件响应使用错误的字节长度。上传 TXT 返回全部 31 字节。 | 签名 URL 有有效期和部署地址差异。静默截断会产生错误正文证据，两版统一使用公开 ZIP 导出。 |
| A. 单文档 ZIP 原文 | 每次指定一个文档 UUID，得到一个 ZIP 条目，46 或 31 字节，与提交一致。逐库 Key 可用。 | 相同 ZIP 路由完整读取 46 或 31 字节，绕开签名文件响应长度问题。 | 采用。这条只读导出使用 POST，由固定的 Service API 接收。校验类型、单条目、大小、CRC 与严格 UTF-8。交叉验证列表文件 UUID，并兼容旧版记录字符数的大小字段。验证范围包含可下载的旧版本插件和其他来源的纯文本。 |
| B. 文档元数据指纹 | 可创建字符串字段，随后批量元数据接口可填入和读取 SHA-256。文本创建附加字段未保存。 | 同样仅单独的元数据操作生效。 | 保留为未来候选信号。列表传入相等元数据条件仍返回全部 3 份文档。检索的元数据条件受索引和命中集合限制。元数据可变，可能与原文不同步。 |
| C. 名称包含指纹 | 测试库表现为区分大小写的子串搜索，百分号可匹配多个名称。 | 行为相同。 | 主工具将其用于定位，改名和其他来源会使候选丢失，伪造名称不能证明重复。保留完整操作 UUID。 |
| D. 分段重建 | 分页返回分段、位置、状态和内容。自动与自定义规则的样本已丢失原字节布局。 | 同样出现预处理差异。 | 不拼接分段。分段可以独立修改，未索引或索引失败时也不保证完整。 |
| E. 列表与 ZIP 复核 | 默认列表包含禁用、归档，ZIP 仍可读取。页含总数、页码和是否有后续行。 | 默认列表和 ZIP 行为相同。满页时旧版的 `has_more` 也可能为真，使用总数和重复观测校验边界。 | 用两次无关键词列表检查顺序、页数、总数、文档及原文件 UUID。独立报告索引状态、启用和归档。 |

两个版本的列表按创建时间和位置倒序，没有快照或以 UUID 排序的稳定游标。插入、删除或替换原件可能使偏移分页漂移。反复观测一致时可给出这次检查范围的结果，同步数据修改和之后的写入依然有竞态。

兼容工具 check_duplicate 每轮最多读取 3 页，每页 4 份文档，下载至多 12 个原件。请求最多 19 次，包含库详情、两轮列表与逐文档 ZIP 导出。正文上限 1 MiB，压缩响应上限 1 MiB 加 64 KiB，网络调用总预算 12 秒。主工具采用独立的[分阶段预算](contract.md)，大库采用有限候选检索，仍可能漏查。

[下载文档](https://docs.dify.ai/en/api-reference/documents/download-document) · [ZIP 导出](https://docs.dify.ai/en/api-reference/documents/download-documents-as-zip) · [文档列表](https://docs.dify.ai/en/api-reference/documents/list-documents) · [元数据更新](https://docs.dify.ai/en/api-reference/metadata/update-document-metadata-in-batch)

[1.15.0 字符数存储](https://github.com/langgenius/dify/blob/1.15.0/api/services/file_service.py#L143-L161) · [1.15.0 附件 Content-Length](https://github.com/langgenius/dify/blob/1.15.0/api/controllers/files/image_preview.py#L118-L132) · [1.21.0 文件存储](https://github.com/langgenius/dify/blob/1.21.0/api/services/file_service.py#L214-L256)
