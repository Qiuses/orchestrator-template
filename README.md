# Personal Agent Orchestrator（公开空白模板）

> **这套系统是什么？**
> 这是一个**跨电脑可移植、自带长期记忆、会持续进化的个人 Agent 灵魂库模板**。配合跨平台桌面端 [**OrchRoam**](https://github.com/Qiuses/orch-roam/releases/latest)（支持 macOS + Windows，**零 Python / 零 Node / 零 Git 依赖**），你可以在任意电脑上将你的个人画像、习惯记忆与多子模型调度能力无痕挂载到 **WorkBuddy / Antigravity / ChatGPT（工作模式 Codex）/ Claude Desktop**，用完一键退场零残留。

---

## 小白 3 分钟拥有你自己的长期个人 Agent

### 第 1 步：复制为你的私有仓库
点击本页右上角绿色按钮 **「Use this template → Create a new repository」**：
- Repository name 建议填 `Orchestrator`；
- **务必选择 `Private`（私有仓库）**，用来保存你的个人画像与长期记忆。

### 第 2 步：下载 OrchRoam 客户端（macOS / Windows）
前往 [**OrchRoam Releases**](https://github.com/Qiuses/orch-roam/releases/latest) 下载对应系统的安装包打开，软件内置 **首次引导向导**，会手把手带你生成最小权限 Fine-Grained Token 并完成一键登录。

> **开源未签名软件首次打开说明**：
> - **macOS**：拖入「应用程序」后若提示“已损坏 / 无法验证开发者”，终端运行 `xattr -cr /Applications/OrchRoam.app` 即可打开。
> - **Windows**：弹出 SmartScreen 蓝框时点 **「更多信息」→「仍要运行」**。

### 第 3 步：在任意已挂载的桌面软件里触发
- **WorkBuddy / Antigravity**：输入 **`/my-orch`**
- **ChatGPT（工作模式 / Codex）**：输入 **`$my-orch`**
- **Claude Desktop**：点输入框 `+` 号选择原生 MCP Prompt **`my-orch`**

---

## 配套项目
- **跨平台桌面客户端 & 完整说明**：https://github.com/Qiuses/orch-roam
