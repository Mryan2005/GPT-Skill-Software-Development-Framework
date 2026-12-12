# 多轮需求记录

`/wish` 与 `/design` 沿用同一项目和任务的需求清单。只询问会改变行为、范围、数据或验收的疑点。先从现有项目契约解决可核实的事项。

- 每轮先读取当前清单，再把用户本轮的原句拆成可独立核对的条目。保留补充说明、全部已提交的多选结果、否定条件、例外、范围、数值和单位。记录关键原句和生效含义。预选项或 AI 提议在用户明确同意前保持待确认。
- 修正时指定原条目 ID 并记录新的原句和约束。附加要求新增条目，原有未受影响的条目全部保留。未决项明确标明待确认，延期和排除保留依据。
- 普通模式每轮回复附记录的任务 UUID、修订及本轮改动。会话压缩、恢复或从 `/wish` 转入 `/design` 时，用同一项目根目录和任务 UUID 读取最新版。无法恢复的选择或原句标为待确认，暂停相应小节。按小节加载必要上下文，交付前用完整清单核对。
- `no-save` 全程在回复中提供可复制的完整清单，包含条目 ID、关键原句、含义和状态。后续沿用清单和修订，新增条目可从 `R001` 连续编号。跳过本地记录命令，未建档时无需虚构任务 UUID。

## 愿望初稿

`/wish` 写清谁遇到了什么问题、期望结果、范围、排除项和待确认项。用一两个可观察的成功场景说明目标。只追问会改变目标、主要场景或范围的问题。保留影响结果的原话，如「按现有顺序」，将实现细节和影响留给设计。

按需附[界面草案](design-ui.md)、[文本 UML](design-uml.md)、少量[行为伪代码](design-pseudocode.md)或空骨架。用户明确要求详细设计时，沿用本清单进入[设计](planning.md)。保存设计片段或骨架也要通过[保存前检查](planning.md#保存前检查)。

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

用完整清单核对确认项、边界、例外及未决项。详细设计按[小节](planning.md#设计小节)关联验收。只向独立逻辑审查员提供候审范围内的条目和必要依据。
