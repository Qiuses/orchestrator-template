# OrchRoam Personal Agent Capsule Template (v5.2)

本仓库是 [OrchRoam](https://github.com/Qiuses/orch-roam) 的官方空白胶囊模板，采用「**人（核心身份库）与事（项目工作区）分离**」架构：

- **核心身份库（`role: "core"`）**：`PROFILE.md` + `memory/habits.md` + `memory/evolution_log.jsonl` + 随身通用扩展
- **项目工作区（`role: "workspace"`）**：在 OrchRoam 软件内新建私有仓库时可直接选择 4 套实战模板（工程开发 / 内容创作 / 研究学习 / 通用项目），自动生成 `PROJECT.md`、`ROADMAP.md`、`memory/pitfalls.md`、`memory/procedures.jsonl`、`memory/decisions.jsonl`（含被否决方案 `rejected`）与 `.orch-index.json`（L0/L1/L2 渐进索引）。
