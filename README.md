# Personal Agent Orchestrator（初始模板）

> **一句话说明**：这是一套**可随身漫游、有长期记忆、会持续进化的全局 WorkBuddy 多 Agent 主控模板**。
> 它将 Antigravity (`agy`)、Codex (`codex`) 与个人记忆统一收口到**唯一一个专属 MCP 连接器（`my-orchestrator`）**中，彻底摆脱单台电脑束缚。

---

## 1 分钟拥有你自己的长期个人 Agent

### 第 1 步：复制为你的私有仓库
点击本页面右上角绿色按钮 **「Use this template → Create a new repository」**：
- 仓库名建议填 `Orchestrator`；
- **务必选择 `Private`（私有仓库）**，用来保存你的个人画像与记忆。

### 第 2 步：克隆到自己电脑并一键挂载
```bash
git clone https://github.com/<你的用户名>/Orchestrator.git ~/Orchestrator
cd ~/Orchestrator
./bootstrap.sh
```
然后完全退出并重启 **WorkBuddy** → 打开「设置 → 安全中心 → 工具管控」→ 信任并开启唯一连接器 **`my-orchestrator`**。

### 第 3 步：填写你的核心画像
按你的沟通偏好修改 `memory/profile.md`，之后日常直接对 WorkBuddy 说「记住一个习惯：……」，它会自动沉淀到 `memory/habits.md`。

---

## 去别人电脑上无痕漫游（免装 Python、零残留）

1. 在 GitHub 生成一个**仅限你私有 `Orchestrator` 仓库读写**的 Fine-Grained Token，存进手机密码管理器。
2. 在任意他人电脑的终端运行配套公开启动器 [Qiuses/orch-roam](https://github.com/Qiuses/orch-roam)：
   ```bash
   curl -fsSL https://raw.githubusercontent.com/Qiuses/orch-roam/main/roam.sh -o /tmp/roam.sh && bash /tmp/roam.sh
   ```
3. 按提示隐藏输入你的私有仓库地址和 Token → 自动挂载并重启 WorkBuddy → 用完输入 `exit`（或再次运行）自动推回新记忆并彻底销毁本地残留。

---

## 日常 3 条小命令

```bash
orch-doctor                  # 一键体检（加 --live-smoke 做全链路实测）
orch-sync pull               # 拉取云端记忆并无冲突语义合并
orch-sync push               # 推送本地新沉淀的记忆回云端
```
