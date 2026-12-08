# 自进化协议（EVOLUTION）

本协议定义个人 Agent 如何在长期使用中**安全、可控、不膨胀地持续进化**。

## 1. 捕获触发器（什么时候该学）
出现以下任一信号时触发记忆写入：
1. **显式纠正**：用户纠正了你的表达方式、工具选择、代码风格或决策边界。
2. **显式声明**：用户说出“以后都……”“我习惯……”“不要再……”等可复用偏好。
3. **复盘提炼**：一次复杂任务中踩过坑并总结出通用的避坑规律或高效工作流。

不记录一次性临时上下文（如某次临时文件名、单次调试报错）。

## 2. 分级写入边界（怎么安全写）
- **L2 静默沉淀（无需打断审批）**：
  - 使用 `orch-mem add-habit --category "<分类>" --text "<习惯>" --reason "<原因>"` 追加到 `memory/habits.md`（自动同步写 `evolution/changelog.md`）。
  - 使用 `orch-mem log-decision --domain "<领域>" --rule "<新规则>" --trigger "<触发原因>"` 追加到 `memory/decisions.jsonl`。
  - 在回复末尾附一行轻提示：`[已记住习惯: <一句话摘要>]`。
- **L1/核心规则升级（必须先征求用户确认）**：
  - 凡涉及修改 `memory/profile.md`、`core/ENTRY.md`、`core/PROTOCOL.md` 或 `manifest.json`，必须先向用户展示拟改动的摘要或 diff，经同意后再写入并记入 `evolution/changelog.md`。

## 3. 防膨胀与定期修剪（怎么越用越精）
- 定期运行 `orch-mem stats` 检查规模：
  - `memory/profile.md` 严守 **≤ 60 行**。
  - `memory/habits.md` 超过 **80 条** 或出现互相矛盾的习惯时，主动建议用户执行一次整理：
    1. 合并语义重复条目；
    2. 删除已过时习惯；
    3. 将高频验证过的铁律晋升至 `profile.md`（经确认）；
    4. 整理记录写入 `evolution/changelog.md`。
- 建议将灵魂目录纳入私有 Git 仓库管理，所有进化皆可 `git diff` 审阅与一键回滚。
