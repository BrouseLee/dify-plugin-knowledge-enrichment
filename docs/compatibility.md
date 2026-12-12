# Deployment and recovery · 安装与恢复

The supported configuration is a single Linux amd64 Community Edition node with an initialized internal Classic dataset. Only the two releases below have been tested. The manifest has a 1.15.0 installation floor. Cloud, clusters and arm64 are untested. External knowledge and pipeline datasets are outside scope.

| Community Edition | Plugin daemon | New install | Controlled replacement | Direct in-place package upgrade |
| --- | --- | --- | --- | --- |
| 1.15.0 | 0.6.3-local | Passed | Passed | Unsupported |
| 1.21.0 | 0.6.17-local | Passed | Passed | Unsupported |

1. Pause schedules, writes and upstream retries. Back up the trusted package, Workflow DSL and credential recovery details. Keep secrets out of exports.
2. A direct local upload may leave the old version active. Uninstall during a maintenance window. Request credential retention where available. Confirm that the old registration has disappeared **and** the daemon has logged `local runtime stopped` for the previous full identifier. Rapid reinstall can race cleanup and report success with zero instances.
3. Verify the signature and install once. Confirm the active identifier, runtime readiness, credentials and all three tools. Use `get_indexing_status` with a known completed batch and verify the expected document and completed state. Never use repeated writes as a readiness check.
4. On 1.15.0, if registration persists without an instance after shutdown, remove that registration through the normal uninstall flow and perform one controlled reinstall. Daemon restart is not a routine step. If readiness fails, keep traffic paused and investigate host logs, signature trust and dependency startup.
5. Credential and published Workflow retention was observed only for the same identity. A new author changes the ID. Install separately, reconfigure credentials and rebind tool nodes, variables and retrieval settings. Debug and publish again. Roll back with matching DSL and package. Revoke unused keys at the issuer. A rollback leaves existing documents intact.

Exact preflight covers up to 12 readable UTF-8 TXT originals. It offers no strict concurrent idempotency, global scan for large libraries, semantic deduplication or automatic conflict detection. Review uncertain writes manually.

## 中文操作步骤

支持上表两版单节点 Linux amd64 社区版全新安装，使用已初始化的内部 Classic 库。最低版本 1.15.0 仅为安装下限。Cloud、arm64、集群和其他版本未验收。外部知识库、Pipeline 不在范围内。

1. 暂停调度、写入和外部重试，备份旧包和对应 DSL，准备凭证恢复方式。不要将密钥写进 DSL。
2. 不支持本地直接原位升级。上传成功仍可能使用旧版本。安排维护窗口，受控卸载，支持保留凭证的版本可选择保留。确认旧安装记录消失，且对应完整标识已记录 `local runtime stopped`。快速重装可能与宿主清理发生竞态，安装成功时实际无实例。
3. 保持签名校验开启，验签后安装一次。核对新活动标识、运行实例、凭证、三项工具。用已完成批次调用只读索引查询，必须匹配文档 ID 和 completed。禁止反复写入探测，不能按固定等待时间放行。
4. 1.15.0 若残留无实例登记，在旧运行时完全退出后通过正常卸载移除登记，再受控重装一次。无需例行重启 daemon。失败时暂停放行，检查宿主、签名和依赖日志。
5. 仅同一身份观察到旧凭证和已发布流程保留。作者变更按新装处理，重新配置凭证并重绑工具、变量和检索节点。先调试再发布。回退需恢复匹配的旧包和旧流程，已写文档不会自动撤销。废弃密钥应在签发端吊销。

精确查重最多核验 12 篇可读取的 UTF-8 TXT 原件。无严格并发幂等、大库全量查重、语义去重或自动冲突判断。未知结果必须人工核对。详见[验收](validation.md)、[示例](../examples/README.md)及[原件读取](knowledge-api.md)。
