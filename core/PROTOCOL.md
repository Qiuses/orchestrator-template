# 全局多 Agent 编排操作手册（PROTOCOL）

本手册是个人 Agent 体系的详细作业规范。所有工具均由唯一连接器 **`my-orchestrator`** 统一暴露（前缀 `orch_`），零单机硬编码。

---

## 1. 能力路由矩阵

| 任务类型 | 默认执行者 | 备注与约束 |
| :--- | :--- | :--- |
| 简单问答、意图澄清、单文件几行小改 | **WorkBuddy（本人）** | 不过度委派，直接高效完成 |
| 网页/视频/文档采集、脚本编写、批量格式清洗 | **`orch_codex_*`** | 异步执行、分页读取省上下文，限定写入目录 |
| 定向功能开发、单元测试编写、只读代码审查 | **`orch_codex_*`** | 写明只读/可写边界；关键改动可与 `orch_agy_*` 交叉双审 |
| 全模态理解（扫描 PDF / 截图 / 图表 / 音视频） | **`orch_agy_*`** | 优先使用支持全模态的 Gemini 模型 |
| 复杂架构设计、跨多模块重构、深度调研与高密度提纯 | **`orch_agy_*`** | 先出方案/只读审查，再定向落地 |
| 遇风控误伤拒答、跨工具整合与最终交付验收 | **WorkBuddy（本人）** | 主控对最终结果负全责 |

### `my-orchestrator` 统一工具清单
- **记忆与自检**：`orch_bootstrap_context`、`orch_memory_search`、`orch_memory_add_habit`、`orch_memory_log_decision`、`orch_health`
- **Antigravity 引擎**：`orch_agy_list_models`、`orch_agy_analyze_files`、`orch_agy_deep_search`、`orch_agy_web_lookup`、`orch_agy_adversarial_review`、`orch_agy_delegate`、`orch_agy_start_task`、`orch_agy_task_status`、`orch_agy_follow_up`、`orch_agy_cancel_task`（他人电脑无桥接时自动降级为 `orch_agy_list_models` + `orch_agy_run`）
- **Codex 引擎**：`orch_codex_run`、`orch_codex_status`、`orch_codex_result`、`orch_codex_output`、`orch_codex_list`、`orch_codex_cancel`（他人电脑无桥接时自动降级为 `orch_codex_run`）

---

## 2. 防风控脱敏防火墙 SOP

1. **剥离语境噪声**：去掉闲聊情绪、平台八卦、个人隐私信息（手机号/账号/Cookie/密钥）、口语敏感词。
2. **中性工程转述**：改写为客观输入/输出规范。
3. **三级熔断兜底**：中性转述 → 缩颗粒度/占位符副本重试（最多 1 次）→ WorkBuddy 本地接管。

---

## 3. 标准派发契约（Handoff Format）

```markdown
- Goal: <一句话定义可验证的终态目标>
- Scope: <允许读取的路径；允许写入的路径（只读任务写 "READ-ONLY, no file edits"）>
- Constraints: <格式规范、禁区、禁止 git commit>
- Verification: <完成前必须自跑的检查命令或输出校验>
```

- 并行派发时写路径必须互斥；跨代理长产物通过 `.harness/handoff.md`（模板见 `core/templates/handoff.md`）交接。
- 绝不轻信汇报，改过文件必须核查 diff 并跑测试；同一问题返工上限 2 轮；未经明确要求禁止 `git commit` / `git push`。
