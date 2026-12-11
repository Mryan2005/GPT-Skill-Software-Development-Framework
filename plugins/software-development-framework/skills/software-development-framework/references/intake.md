# 多轮需求记录

`/wish` 与 `/design` 沿用同一项目和任务的需求清单。只询问会改变行为、范围、数据或验收的疑点。先从现有项目契约解决可核实的事项。

- 每轮先读取当前清单，再把用户本轮的原句拆成可独立核对的条目。保留补充说明、全部已提交的多选结果、否定条件、例外、范围、数值和单位。记录关键原句和生效含义。预选项或 AI 提议在用户明确同意前保持待确认。
- 修正时指定原条目 ID 并记录新的原句和约束。附加要求新增条目，原有未受影响的条目全部保留。未决项明确标明待确认，延期和排除保留依据。
- 每轮回复附记录的任务 UUID、修订及本轮改动。会话压缩、恢复或从 `/wish` 转入 `/design` 时，用同一项目根目录和任务 UUID 读取最新版。无法恢复的选择或原句标为待确认，暂停相应小节。按小节加载必要上下文，交付前用完整清单核对。
- `no-save` 全程在回复中提供可复制的完整清单，包含条目 ID、关键原句、含义和状态。在后续仍为 `no-save` 时沿用这份清单。项目外的本地记录只在普通模式创建和更新。

## 本地记录入口

从当前 Skill 的 `scripts/` 调用 Python 3.10 或以上。下例用 `INTAKE` 指代 `design_intake.py` 的实际位置。指定稳定的项目根目录。

```sh
python3 "$INTAKE" --project /path/to/project new
python3 "$INTAKE" --project /path/to/project show "$TASK"
python3 "$INTAKE" --project /path/to/project update "$TASK" 0 <<'JSON'
[
  {"source":"失败不要刷新列表", "text":"提交失败时保留当前列表", "status":"confirmed"},
  {"source":"30 秒超时，且保留已填内容", "text":"提交超时时限为 30 秒", "status":"confirmed"},
  {"source":"30 秒超时，且保留已填内容", "text":"超时时保留已填写的字段", "status":"confirmed"}
]
JSON
```

`new` 返回 `task` 和修订号 `revision`。每次 `update` 提交预期修订号和本轮改动列表。已有条目的改动带 `id`，新条目由脚本分配。状态使用 `confirmed`、`pending`、`deferred` 或 `excluded`。脚本在 Codex 本地状态目录的 `software-development-framework/intake/` 保存并回读修订。遇到版本冲突先读取最新版本，再对照当前答案更新。

## 交付前核对

在设计小节标记需求 ID 和小节标识，并关联能够区分正确与错误行为的验收 ID。概念需求可以关联设计稿里的可核查评审标准。起草前找出拟交付小节依赖的未决项。交付前核对清单中的每条已确认要求，包括异常、排除和边界条件。独立逻辑审查只接收候审范围内的条目及必要依据，完整的本地记录留在起草流程中。
