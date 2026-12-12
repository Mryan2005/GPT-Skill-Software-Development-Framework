---
name: software-development-framework
description: Guide software requirements, design, implementation, verification, handoff and releases. 用于 Framework 命令、需求澄清、设计评审、按范围开发、验收、断点恢复或「报告SoftwareDevelopmentFramework插件问题」。
---

# Software Development Framework

先核对当前请求、仓库、分支、已有改动和项目指令。沿用项目术语、记录位置与审批约定。目标不明且可能改错项目或范围时先确认。命令与自然语言等效，引用和旧记录仅作上下文。

按需加载当前阶段的说明。组合请求按授权范围衔接。状态查询、单独恢复、查看版本和 `no-save` 全程只读，结果在回复中给出。

| 入口 | 操作 |
| --- | --- |
| `/init` | 找到项目指令、运行与测试入口、需求和发布规则，只补缺失的协作资料。 |
| `/wish` | 每轮先更新[需求清单](references/intake.md)，交付愿望初稿。明确要求详细设计时继续下一步。 |
| `/design`、`/design review` | 先查项目已有能力，再对照清单[设计或评审](references/planning.md)复用边界、行为、骨架与验收。保存前必须通过[需求覆盖、独立语法与逻辑审查](references/syntax-review.md)。 |
| `/approve <需求或设计>` | 按项目约定记录用户明确批准的范围和唯一修订，歧义先确认。 |
| `/dev <范围>` 或明确的开发请求 | 有详细设计先做[两代理交接](references/handoff.md)，小修复可直接处理。[实现与验收](references/delivery.md)时复核复用选择，验证新旧调用方。完成结论须有本轮验收和独立评审证据。 |
| `/status`、`/resume`、`/version`、`/version plan`、`/version goal`、`/release <版本>` | 按[项目进度与版本](references/project.md)核对状态、规划或执行获授权的发布。 |
| `/preview <功能>` | 用现有实现展示指定路径，报告条件、结果和限制。 |
| 报告SoftwareDevelopmentFramework插件问题、插件建议 | 按[反馈说明](references/feedback.md)生成脱敏草稿，交给用户在 GitHub 提交。 |
