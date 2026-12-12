# 独立审查与保存

从项目根目录调用 Python 3.10+。`SCRIPTS` 为当前 Skill 的 `scripts/` 绝对路径。SQL 检查另需 `python3 -m pip install -r "$SCRIPTS/requirements-sql.txt"`。独立审查需要可用的 Codex CLI 和文件登录或已有的 `OPENAI_API_KEY`。

## 独立逻辑审查与需求覆盖

将候审 Markdown 全文、清单条目、覆盖映射和必要的项目证据组成 UTF-8 JSON。每项证据含 `source` 和 `text`。有影响的未决项标 `pending`。概念稿可用已出现在设计中的 `verification` 代替用例，并将 `tests` 留空。

```json
{
  "design": "## checkout.submit R001\n```pseudocode\n提交失败时保留表单内容。\ntest failed_submit_preserves_form:\n    when:\n        submit_invalid_form()\n    then:\n        验证用户填写的表单内容保持原值。\n```",
  "requirements": [{"id":"R001","source":"提交失败要保留输入","text":"提交失败时保留用户已填写的字段","status":"confirmed"}],
  "coverage": {"R001":{"section":"checkout.submit","tests":["failed_submit_preserves_form"]}},
  "evidence": []
}
```

详细 `no-save` 设计将该 JSON 经 stdin 交给 `python3 "$SCRIPTS/review_design_logic.py" --check-coverage --require-behavior --require-tests -`。该命令核对语法、需求和验收链接，`coverage-only` 仅供草稿反馈。原始 Markdown 可用 `check_design_syntax.py` 调试。`no-save` 只在回复展示，跳过落盘流程。

## 保存前核对回执

普通模式在项目外的临时区准备同一份候审 Markdown（`DESIGN`）、JSON（`PACKET`）和回执。以下为详细行为设计的完整检查。逐步核对退出码，两项独立审查还须各自返回 `verdict: pass`。

```sh
python3 "$SCRIPTS/review_design_syntax.py" --format markdown --require-behavior --require-tests - < "$DESIGN" > "$SYNTAX" &&
python3 "$SCRIPTS/review_design_logic.py" --require-tests - < "$PACKET" > "$LOGIC" &&
python3 "$SCRIPTS/verify_design_receipts.py" "$PACKET" "$LOGIC" "$SYNTAX" \
  --project "$PWD" --task "$TASK" --format markdown --require-behavior --require-tests - < "$DESIGN"
```

- 概念稿按实际范围省略行为和验收参数。语法审查与回执核验须使用相同格式、方言和检查选项。单独片段可指定 `--format pseudocode`、`ui`、`uml`、`python`、`sql` 或 `sql-like`。SQL 按项目加 `--dialect <方言>`。
- 完整交付核对最新任务的全部条目。提前保存独立小节时加 `--scope section`，核对该节引用的条目。回执核对候审包、设计及待写入字节的[指纹](handoff.md#开发验收与评审)。
- 只有核验退出码为 0 才能保存并回读。独立审查拒绝（退出码 1）时按诊断修稿，内容或依据改变后重审。缺解析器、未登录、超时或结果不可核验（退出码 2）时保留原版本，展示草稿、已做检查、阻塞原因、修复命令与[反馈入口](feedback.md)，继续不受影响的小节。

### 独立源码骨架

在 `PACKET.artifacts` 中按原型标识存放源码全文。已批准的可运行测试和夹具另加[路径映射](design-acceptance.md#保留已批准的可执行验收)。Python 与 SQL 使用相应格式的独立语法审查。其他语言运行 `check_native_skeleton.py <候审文件> -- <项目语法检查命令> {source}`，工具替换绝对路径并核对检查前后的指纹。

核验 Markdown 时追加 `--artifact-receipts <JSON>`，为每个原型标识提供完整回执。单独保存某个骨架时改用 `--artifact <标识>`，将该骨架的回执作为语法回执并经 stdin 传入骨架原文。按该文件的检查选项核验，原生检查使用 `--format native`。

## 会话与记忆隔离

[语法审查员](../agents/syntax-compliance-reviewer.toml)只接收候审内容、检查参数和机器结果。机器检查失败时直接返回诊断。[逻辑审查员](../agents/logic-compliance-reviewer.toml)单独核对通过覆盖检查的候审包。起草、修订和保存由主流程负责。

所有评审角色使用[同一份隔离设置](../agents/isolation.toml)，每次由运行器组装独立配置，启动全新的 `codex exec --ephemeral`。临时 `CODEX_HOME` 和空工作区不继承作者会话、项目规则、历史、记忆或评语。禁用工具、连接器、插件和子 Agent，拒绝包含工具调用的记录。只在需要时以 0600 权限临时复制登录文件，结束后清理。本地隔离不改变服务端帐号与组织设置。[非交互模式](https://developers.openai.com/codex/noninteractive) · [配置参考](https://developers.openai.com/codex/config-reference)
