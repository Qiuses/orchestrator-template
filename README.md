# Personal Agent Capsule Template（OrchRoam 空白灵魂库模板）

这是配合 [**OrchRoam**](https://github.com/Qiuses/orch-roam) 使用的**通用空白个人胶囊模板**。

你可以基于它创建任意多个**私有仓库**，用于不同场景（工作、写作、研究、生活等），彼此记忆完全隔离：
- `orchestration.json`：本仓库的编排与多 Agent 调度参数（在 OrchRoam「编排策略」页面可视化修改，登出时自动同步回云端）。
- `capsule.json`（按需自动生成）：本仓库自定义的专属触发口令后缀（如 `orch-writing`），随仓库跨电脑漫游。
- `memory/`：个人画像（`profile.md`）、长期习惯（`habits.md`）、事件流（`events.jsonl`）、关键决策（`decisions.jsonl`）以及可选的二次加密 API 模型保险箱（`api_vault.enc`）。

## 快速使用
1. 下载并打开 [**OrchRoam 最新版**](https://github.com/Qiuses/orch-roam/releases/latest)。
2. 点击 **「使用 GitHub 一键登录」**，即可在软件内一键基于本模板新建私有仓库并挂载到 WorkBuddy / Antigravity / ChatGPT（工作模式）/ Claude Desktop。
