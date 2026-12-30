"""Public error messages for the provider and Workflow tools."""

_MESSAGES = {
    "unsupported_retrieval": "Large datasets require high-quality indexing. / 大库需要高质量索引。",
    "invalid_policy": "Select strict, best_effort or preview_only. / 请重新选择查重策略。",
    "budget": "Resource limit reached. / 资源预算不足。",
    "drift": "Document evidence changed. / 原件信息发生变化。",
    "file_invalid": "Check the signed file and trusted origin. / 请核对文件、签名和可信地址。",
    "profile_invalid": "Invalid profile. / 请核对凭证档案。",
    "invalid_url": "Enter a valid Dify API URL. / 请输入有效的 Dify API 地址。",
    "http_disabled": "Use HTTPS or explicitly allow HTTP in the provider. / 请使用 HTTPS，或在提供商中明确允许 HTTP。",
    "invalid_key": "Enter a valid Knowledge API key. / 请输入有效的知识库 API Key。",
    "invalid_allowlist": "Enter one or more allowed dataset UUIDs. / 请输入一个或多个允许的知识库 UUID。",
    "invalid_timeout": "Enter a whole number of seconds from 1 to 10. / 请输入 1 至 10 秒的整数。",
    "invalid_dataset_id": "Enter a valid dataset UUID. / 请输入有效的知识库 UUID。",
    "dataset_not_allowed": "This dataset is outside the provider's allowed list. / 该知识库不在提供商允许范围内。",
    "invalid_formats": "Choose txt_only or txt_markdown. / 请选择 txt_only 或 txt_markdown。",
    "invalid_match_mode": "Choose raw or normalized matching. / 请选择 raw 或 normalized 匹配。",
    "invalid_name": "Enter a usable document name. / 请输入有效的文档名称。",
    "invalid_text": "Enter non-empty UTF-8 text of at most 1 MiB. / 请输入非空且不超过 1 MiB 的 UTF-8 正文。",
    "invalid_batch": "Enter a batch ID from the write receipt. / 请输入写入回执中的批次 ID。",
    "invalid_document_id": "Enter a valid document UUID. / 请输入有效的文档 UUID。",
    "unsupported_dataset": "Use an internal knowledge base with a configured index and document form. / 请使用已配置索引方式和文档形态的内部知识库。",
    "connect_timeout": "Connecting to Dify timed out. / 连接 Dify 超时。",
    "connect_failed": "Could not connect securely to Dify. / 无法连接到 Dify 或 TLS 校验失败。",
    "request_timeout": "The Dify request timed out. / Dify 请求超时。",
    "transport_error": "The Dify connection ended unexpectedly. / Dify 连接异常中断。",
    "redirect_blocked": "Dify returned a redirect. Check the configured API address. / Dify 返回重定向，请检查 API 地址。",
    "unauthorized": "Dify rejected the API credential. / Dify 拒绝了 API 凭证。",
    "forbidden": "Dify denied access. Check the credential scope and dataset settings. / Dify 拒绝访问，请检查凭证范围及知识库设置。",
    "not_found": "Dify could not find the requested resource. / Dify 未找到请求的资源。",
    "rate_limited": "Dify rate-limited the request. / Dify 对请求限流。",
    "upstream_error": "Dify returned a server error. / Dify 返回服务端错误。",
    "request_rejected": "Dify returned an unsuccessful HTTP status. / Dify 返回非成功 HTTP 状态。",
    "pagination_changed": "The document list changed or pagination could not be verified. / 文档列表发生变化或分页无法核实。",
    "scan_limit": "The dataset exceeds the document scan limit. / 知识库超出查重扫描上限。",
    "scan_timeout": "The duplicate check reached its time limit. / 查重达到总用时上限。",
    "original_unavailable": "A document has no supported UTF-8 text original. / 某份文档没有可核验的 UTF-8 文本原件。",
    "original_too_large": "A document original exceeded the size limit. / 某份文档原件超出读取上限。",
    "original_size_mismatch": "The original did not match Dify’s declared file size. / 原件长度与 Dify 记录不一致。",
    "invalid_archive": "Dify did not return a verifiable single-file archive. / Dify 未返回可核验的单文件 ZIP。",
    "invalid_response": "Dify returned an unexpected response. / Dify 返回了不符合契约的响应。",
}


class KnowledgeError(Exception):
    def __init__(self, code: str, *, before_send: bool = False) -> None:
        self.code = code
        self.before_send = before_send
        super().__init__(_MESSAGES[code])
