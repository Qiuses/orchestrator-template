# Personal Agent Capsule (Zero-Install Bootstrap)

你当前打开的是用户的**专属个人 Agent 灵魂目录**（可随身携带、跨电脑延续体验）。

## 启动步骤（每次打开本目录时）

1. 立即读取 `memory/profile.md`（长期画像与沟通红线）与 `core/PROTOCOL.md`（全局编排与脱敏协议）。
2. 按需通过 `python3 scripts/memory_ctl.py search <关键词>` 或读取 `memory/habits.md` 加载与当前任务相关的用户习惯。
3. 检查本机是否已完成全局挂载：若 `~/.workbuddy/CODEBUDDY.md` 中尚无 `<!-- ORCHESTRATOR:BEGIN -->` 块，或 `~/.local/bin/orch-doctor` 不存在，向用户提示并征得同意后执行 `./bootstrap.sh` 完成一键挂载。
4. 在后续互动中，严格遵循 `evolution/EVOLUTION.md` 持续沉淀用户的习惯与反馈。
