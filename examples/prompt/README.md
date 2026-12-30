# 纸鹤分流 · 最小动态规则示例

Templates keep the TXT default. On CE 1.21.0, explicitly select txt_markdown on each relevant tool node to include trusted Markdown originals. Keep manual review for model decisions.

[模板](paper-crane.yml) 依赖本项目 0.4.0、Dify Sandbox 和已获准处理相应规则的聊天模型。只需输入 ticket。正式图不返回正文、内部标识或节点诊断。严禁把应用密钥或未脱敏的节点输出发给调用者。

此示例只用于受控加载验证。合法路由码也可能对应错误输入，需人工核对，不能直接授权业务操作。[混合示例](../hybrid/README.md) 也保留这一限制。

1. 只在隔离的自托管 CE 中试用。参考[读取契约](../../docs/read-document.md)配置专用档案，显式选择“仅自己”。确认使用者不能任意重绑凭证或查看全文日志。文档编辑权等于修改业务行为的权限。
2. 在内部 Classic 库使用自动分段 text_model，通过按文本创建功能保存 [example.txt](example.txt) 的完整内容。替换 YAML 中所有 BIND_DATASET_ID 和 BIND_DOCUMENT_ID，占位符在工具和后置检查中各出现一次。绑定实际批准的 BIND_APPROVED_PROVIDER、BIND_APPROVED_MODEL，导入后选择专用读取凭证。无内置模型、模型密钥或生产地址。
3. 阅读“核对原件与模型预算”节点。window 初值 0 会阻断调用。在确认分词器每个普通 UTF-8 输入字节至多一个 token，固定指令、模板及特殊符号合计不超过 512 token，且已为输出预留 32 token 后，才将 window 设为实际窗口。实验值 16384 只适用于已验证配置。其他分词器或模板须重新测量或更换预算检查，不能照抄。禁用自动截断、额外历史和自动重试。
4. 发布一次。纸鹤应返回 BLUE74，松鼠应返回 WAIT。由授权维护人把原件内的 BLUE74 改为 FAST19，保存原文档并再次提交纸鹤，核对同一 workflow_id 和新的原件摘要。只改分段不会更新原件。不在生产原件上试验候选规则。
5. 仅接受成功运行的 answer，限 BLUE74、FAST19、WAIT。校验未过时返回 MANUAL_REVIEW。运行失败、HTTP 错误、空响应、模型错误或其他值均在调用端转人工。禁止把故障解释为 WAIT。节点运行记录与模型处理方仍可能看到全文。按授权期限清理。

本例用于检查规则加载。模型未获得工具或写权限。故障定位由审核人和工作流负责，不会自动更新文档。业务图不允许 GOLD63，实验的版本切换和长文探针另放行该测试码。
