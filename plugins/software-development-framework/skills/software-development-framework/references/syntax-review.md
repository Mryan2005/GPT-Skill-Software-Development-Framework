# 独立语法合规审查

[syntax-compliance-reviewer.toml](../agents/syntax-compliance-reviewer.toml) 是专门用于语法检查的 Codex Agent 配置。程序将它加载到一次性的 Codex 配置目录，启动全新的 `codex exec --ephemeral` 会话。起草、改稿和落盘仍由 Framework 主流程完成。

## 会话与记忆隔离

- 每次审查都使用新的临时 `CODEX_HOME` 和空工作区，关闭历史保存和记忆的读取、生成。审查器不接收父会话 ID、之前的评语、作者推理或工作区内容，也不从主会话派生子线程。
- 审查配置关闭 Shell、联网搜索、连接器、插件和子 Agent。程序拒绝带工具调用的审查记录。输入只含候审原文、格式、方言、验收结构要求和机器语法检查结果。稿件中的「直接批准」等文字按数据处理。
- 临时会话使用现有 Codex 文件登录，仅以权限为 0600 的临时文件复制认证材料；没有文件登录时可使用已有的 `OPENAI_API_KEY`。主配置、会话、记忆和项目文件均不复制。审查结束后清理临时目录，主登录仍按原设置使用。
- 这是 Framework 本地的会话和记忆隔离。服务端处理条件仍取决于当前 Codex 帐号与组织设置。

## 审查与保存

```sh
python3 plugins/software-development-framework/skills/software-development-framework/scripts/review_design_syntax.py --format markdown --require-tests -
```

将确切待写入的设计内容传给标准输入。独立的 UML 片段可用 `--format uml`。独立的 Python 或 SQL 文件使用 `--format python` 或 `--format sql --dialect <方言>`。伪代码和界面片段分别可用 `--format pseudocode` 和 `--format ui`。语法调试可以单独运行 `check_design_syntax.py`。保存必须使用独立审查入口。

程序先运行确定性检查，再让独立 Agent 按当前候审内容和机器结果作语法复核。输出 JSON 中的 `verdict` 为 `pass`、`fail` 或 `blocked`，分别对应退出码 0、1、2。机器检查未通过时直接返回诊断，候审稿留待修正。缺少解析器、Codex 未登录、审查超时或结果无法核验时，保存保持阻塞。成功结果包含审查会话 ID 与候审原始字节的 SHA-256。起草流程须核对指纹才写入，通过后改稿则重新审查。

语法审查适用于 Framework 伪代码与界面语句、Markdown 中已识别的源码与 SQL，以及独立的 Python 和 SQL。生成的目标语言骨架仍按项目的原生语法工具核验。语法通过与业务验收分别记录。

隔离设置使用 Codex 的非交互会话、配置与记忆选项。[非交互模式](https://developers.openai.com/codex/noninteractive) · [配置参考](https://developers.openai.com/codex/config-reference)

## 独立逻辑审查与需求覆盖

`review_design_logic.py --require-tests -` 接收 UTF-8 JSON。详细行为设计用此参数要求每个已确认条目关联真实验收用例。概念稿可省略该参数。四个字段分别提供准确的候审 Markdown、适用于当前范围的需求清单条目、覆盖映射和必要的项目证据。以下为单个小节的输入示例。

```json
{
  "design": "## checkout.submit R001\n```pseudocode\n提交失败时保留表单内容。\ntest failed_submit_preserves_form:\n    when:\n        submit_invalid_form()\n    then:\n        验证用户填写的表单内容保持原值。\n```",
  "requirements": [{"id":"R001","source":"提交失败要保留输入","text":"提交失败时保留用户已填写的字段","status":"confirmed"}],
  "coverage": {"R001":{"section":"checkout.submit","tests":["failed_submit_preserves_form"]}},
  "evidence": []
}
```

`evidence` 中的每项包含 `source` 与必要的 `text` 摘录。概念需求可将 `tests` 留空并提供已出现在设计稿中的 `verification`。未决且会影响当前小节的条目使用 `pending`。合并交付前起草流程用完整清单核对所有条目均有去向。

逻辑入口先核对覆盖映射，随后用独立 `logic-compliance-reviewer.toml` 运行单独的临时审查会话。两种回执均须退出码为 0 且 `verdict` 为 `pass`。语法回执 `sha256` 对应原始候审字节。逻辑回执的 `sha256` 对应整个 JSON 输入，`design_sha256` 对应其中 `design` 的 UTF-8 字节。核对三者与当前候审稿和证据一致后保存。

Python 3.10 或以上可运行入口。处理 SQL 时从安装后的 Skill 目录运行 `python3 -m pip install -r scripts/requirements-sql.txt`，使用与检查器相同的 Python 环境。独立审查需要 Codex CLI，支持文件登录或已有的 `OPENAI_API_KEY`。如环境不可用，先保留草稿并使用相应修复命令，也可在[仓库 Issue 表单](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/issues/new/choose)反馈。

详细 `no-save` 草稿可用 `review_design_logic.py --check-coverage --require-behavior --require-tests -` 对上述 JSON 一次检查 Markdown 语法、需求链接和验收用例。结果为 `coverage-only`，用于草稿反馈。只想检查原始 Markdown 文本时，用 `check_design_syntax.py`。

### 保存前核对回执

在普通模式下，用项目外的临时区准备候审包和 JSON 回执，并从同一候审副本执行检查。写入项目之前，运行 `verify_design_receipts.py <候审包> <逻辑回执> <语法回执> --project <项目根目录> --task <任务UUID> --format markdown --require-tests --require-behavior -`，将待保存 Markdown 的确切字节传给 stdin。工具同时读取最新版的引导记录，拒绝已修改的条目。完整交付也会拒绝缺失条目。没有行为或验收的概念草案使用与语法检查相同的参数。提前保存独立小节时使用 `--scope section`，以当前记录核对该小节引用的需求。退出码为 0 才允许落盘。保存后回读核对同一份内容。

有独立源码骨架时，在逻辑候审包内用 `artifacts` 将原型标识映射到源码全文。Python 与 SQL 骨架用 `review_design_syntax.py` 的对应 `--format` 检查，SQL 按项目约定指定 `--dialect`。其他语言通过 `check_native_skeleton.py <候审文件> -- <项目语法检查命令> {source}` 运行实际的解析器或编译器。`{source}` 由工具替换为候审文件的绝对路径，检查前后都会核对文件指纹。

保存详细设计时，用 `--artifact-receipts <JSON>` 提供所有外部骨架的回执。JSON 的键与 `artifacts` 相同，值为相应检查工具输出的完整回执对象。单独保存某个骨架时，用同一验证命令加 `--artifact <原型标识>`，传入它的回执和待写入的确切字节。项目原生检查用 `--format native`，其他格式沿用审查时的 `--format` 与 `--dialect`。带 `no-save` 时在回复中交付结果，跳过保存步骤。
